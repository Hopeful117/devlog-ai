#!/usr/bin/env python3
"""Terminal assistant for the personal operator enrollment and the additive owner grant (ADR-093).

It runs the unchanged command of the selected Operations version and answers its prompts from plain
questions to the human. It never decides: every confirmation needs an explicit "oui", and every identity
proof is a new Keycloak login with a password typed by the human at a hidden prompt.

The password and the tokens stay in memory. They are never printed, logged, or passed as arguments.
One person holds both roles; use the Operations command directly for two different people.

  owner_assistant.py enroll --root ROOT --recovery-identity KEY --backups DIRECTORY
  owner_assistant.py grant  --root ROOT --recovery-identity KEY --backups DIRECTORY
"""

import argparse
import base64
import contextlib
import datetime
import fcntl
import getpass
import hashlib
import html
import json
import os
from pathlib import Path
import pty
import re
import secrets
import select
import signal
import stat
import subprocess
import sys
import termios
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ISSUER = "http://devlog.localhost:18084/realms/devlog"
KEYCLOAK_HOST = "devlog.localhost:18084"
KEYCLOAK_ADDRESS = "http://127.0.0.1:18084"
CLIENT = "devlog-core"
ADMINISTRATOR = "devlog-technical-admin"
MIGRATED_ADMINISTRATOR = "admin"  # Default of the historical Compose file; only suggested, never tried alone.
MASTER = "/realms/master/protocol/openid-connect"
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
CONFIRM = "Type the exact confirmation: "
TOKEN = re.compile(r"[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
# Prompts that open a pair of proofs, close it, or stand alone. Anything else is refused.
FIRST_PROOFS = {
    "Fresh DevLog ID token for operator proof 1: ",
    "Fresh DevLog ID token for beneficiary plan: ",
    "Fresh DevLog ID token for beneficiary authorization: ",
    "Fresh DevLog ID token for beneficiary apply: ",
}
SECOND_PROOFS = {
    "Sign in again; fresh ID token for distinct operator proof 2: ",
    "Fresh DevLog ID token for enrolled operator plan: ",
    "Fresh DevLog ID token for enrolled operator authorization: ",
    "Fresh DevLog ID token for enrolled operator apply: ",
}
SINGLE_PROOFS = {"Fresh DevLog ID token for enrolled operator revocation: "}
PROOF = re.compile("(?:" + "|".join(map(re.escape, FIRST_PROOFS | SECOND_PROOFS | SINGLE_PROOFS)) + r")\Z")


class Stopped(Exception):
    """A plain-language reason to stop. Nothing secret may be placed in it."""


class WrongPassword(Stopped):
    pass


def say(text=""):
    print(text, flush=True)


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        say()
        raise Stopped("Arrêt demandé.") from None


def hidden(prompt):
    try:
        return getpass.getpass(prompt)
    except (EOFError, KeyboardInterrupt):
        say()
        raise Stopped("Arrêt demandé.") from None


def agreed(question):
    """Only a typed oui agrees; anything unclear is asked again, never assumed."""
    while True:
        answer = ask(question + " [oui/non] ").lower()
        if answer in {"oui", "non"}:
            return answer == "oui"
        say("Répondez par oui ou non.")


def choose(title, labels):
    say(title)
    for number, label in enumerate(labels, 1):
        say(f"  {number}. {label}")
    while True:
        answer = ask(f"Votre choix [1-{len(labels)}] : ")
        if re.fullmatch(r"[0-9]{1,4}", answer) and 1 <= int(answer) <= len(labels):
            return int(answer) - 1
        say("Ce numéro n'est pas dans la liste.")


def readable(text):
    """Text safe to show: no terminal control sequence and no token."""
    text = "".join(character for character in text if character in "\n\t" or character.isprintable())
    return TOKEN.sub("<jeton masqué>", text)


def require_private(path, info):
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise Stopped(f"Le fichier {path} doit être privé et vous appartenir.")


def private_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        require_private(path, os.fstat(stream.fileno()))
        return stream.read(65536)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Keycloak:
    """The installation's own Keycloak, reached only through its loopback address."""

    def __init__(self, callback_port, address=KEYCLOAK_ADDRESS):
        self.address = address
        self.redirect = f"http://devlog.localhost:{callback_port}/"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, path, data=None, *, method=None, headers=None):
        request = urllib.request.Request(self.address + path, data=data, method=method,
                                         headers={"Host": KEYCLOAK_HOST, **(headers or {})})
        try:
            response = self.opener.open(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        except OSError as error:
            raise Stopped("Keycloak ne répond pas sur cette machine.") from error
        with response:
            return response.status, response.headers, response.read(4 * 1024 * 1024)

    def administrator_session(self, username, password):
        status, _, body = self.request(MASTER + "/token", urllib.parse.urlencode({
            "grant_type": "password", "client_id": "admin-cli", "username": username,
            "password": password}).encode())
        if status == 401:
            raise WrongPassword("Keycloak refuse ce nom ou ce mot de passe.")
        if status != 200:
            raise Stopped(f"Keycloak n'ouvre pas de session administrateur (code {status}).")
        return json.loads(body)

    def administrator(self, installed_password):
        """The installed administrator, or the one a migrated installation kept, named by the human."""
        with contextlib.suppress(WrongPassword):
            return self.administrator_session(ADMINISTRATOR, installed_password)
        say("Le compte administrateur prévu n'est pas accepté : une installation migrée garde l'ancien.")
        for attempt in range(3):
            username = ask(f"Nom de l'administrateur Keycloak [{MIGRATED_ADMINISTRATOR}] : ") or MIGRATED_ADMINISTRATOR
            try:
                return self.administrator_session(username, hidden(
                    f"Mot de passe Keycloak de l'administrateur {readable(username)} : "))
            except WrongPassword as error:
                if attempt == 2:
                    raise
                say(str(error) + " Réessayez.")

    @contextlib.contextmanager
    def administration(self, installed_password):
        """A short administrator session, closed as soon as the account is ready."""
        session = self.administrator(installed_password)

        def call(path, value=None):
            status, _, body = self.request(
                "/admin/realms/devlog" + path, None if value is None else json.dumps(value).encode(),
                method="GET" if value is None else "PUT",
                headers={"Authorization": "Bearer " + session["access_token"], "Content-Type": "application/json"})
            if status == 409:
                raise Stopped("Cet e-mail est déjà utilisé par un autre compte.")
            if status not in {200, 204}:
                raise Stopped(f"Keycloak refuse l'opération sur le compte (code {status}).")
            return json.loads(body) if body else None

        try:
            yield call
        finally:
            with contextlib.suppress(Stopped):
                self.request(MASTER + "/logout", urllib.parse.urlencode({
                    "client_id": "admin-cli", "refresh_token": session.get("refresh_token", "")}).encode())

    def login(self, username, password, subject):
        """One complete, new login. Returns its ID token and access token."""
        endpoint = "/realms/devlog/protocol/openid-connect"
        verifier, state, nonce = (secrets.token_urlsafe(48) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        status, headers, page = self.request(endpoint + "/auth?" + urllib.parse.urlencode({
            "client_id": CLIENT, "redirect_uri": self.redirect, "response_type": "code", "scope": "openid",
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
            "prompt": "login"}))
        form = re.search(r'action="([^"]*/login-actions/authenticate\?[^"]*)"', page.decode("utf-8", "replace"))
        if status != 200 or not form:
            raise Stopped("La page de connexion de Keycloak n'a pas la forme attendue.")
        action = urllib.parse.urlsplit(html.unescape(form[1]))
        if (action.scheme, action.netloc, action.path) != (
                "http", KEYCLOAK_HOST, "/realms/devlog/login-actions/authenticate"):
            raise Stopped("La page de connexion désigne une autre adresse que Keycloak.")
        cookies = "; ".join(value.split(";", 1)[0] for value in headers.get_all("Set-Cookie") or [])
        status, headers, page = self.request(
            f"{action.path}?{action.query}",
            urllib.parse.urlencode({"username": username, "password": password, "credentialId": ""}).encode(),
            headers={"Cookie": cookies})
        location = headers.get("Location") or ""
        parameters = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
        if status == 200 and b'name="password"' in page:
            raise WrongPassword("Mot de passe refusé par Keycloak.")
        if (status not in {302, 303} or location.split("?", 1)[0] != self.redirect
                or parameters.get("state") != [state] or len(parameters.get("code", [])) != 1):
            raise Stopped("Keycloak demande une étape de plus pour ce compte (mot de passe à changer, profil à "
                          "compléter ou second facteur). Connectez-vous une fois à DevLog, puis recommencez.")
        status, _, body = self.request(endpoint + "/token", urllib.parse.urlencode({
            "grant_type": "authorization_code", "client_id": CLIENT, "redirect_uri": self.redirect,
            "code": parameters["code"][0], "code_verifier": verifier}).encode())
        if status != 200:
            raise Stopped("Keycloak n'a pas délivré de jeton.")
        tokens = json.loads(body)
        token = tokens["id_token"]
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        # Core verifies the signature and every rule. This only gives a clear reason before it is asked.
        if (claims.get("iss"), claims.get("sub"), claims.get("nonce")) != (ISSUER, subject, nonce):
            raise Stopped("La connexion ne correspond pas au compte choisi.")
        if claims.get("email_verified") is not True:
            raise Stopped("L'e-mail de ce compte n'est pas vérifié.")
        if len(token) > 4000:
            raise Stopped("Le jeton est trop long pour la saisie de l'outil.")
        return token, tokens["access_token"]


def prepare_account(keycloak, installed_password, agent):
    """Let the human name their own account, and confirm its email. Nothing else in it changes."""
    with keycloak.administration(installed_password) as call:
        people = [user for user in call("/users?max=200")
                  if user.get("enabled") and not user.get("serviceAccountClientId")
                  and not user.get("federationLink") and user["id"].lower() != agent.lower()
                  and re.fullmatch(UUID, user["id"])]
        if not people:
            raise Stopped("Aucun compte humain actif dans Keycloak.")
        labels = [f"{user['username']} ({user.get('email') or 'sans e-mail'}, "
                  f"{'vérifié' if user.get('emailVerified') else 'non vérifié'})" for user in people]
        if len(people) == 1:
            if not agreed(f"Le seul compte humain est {readable(labels[0])}. Est-ce le vôtre ?"):
                raise Stopped("Aucun autre compte n'est disponible.")
            person = people[0]
        else:
            person = people[choose("Quel est votre compte ?", list(map(readable, labels)))]
        before = call("/users/" + person["id"])
        if before.get("email") and before.get("emailVerified"):
            return before["id"], before["username"]
        email = before.get("email")
        if not email or not agreed(f"Votre e-mail est-il bien {readable(email)} ?"):
            email = ask("Votre e-mail : ")
            if not re.fullmatch(r"[^\s@<>\"]{1,64}@[^\s@<>\"]{1,190}", email):
                raise Stopped("Cet e-mail n'a pas la forme attendue.")
        if not agreed(f"Enregistrer {readable(email)} comme votre e-mail vérifié dans Keycloak ?"):
            raise Stopped("L'outil exige un e-mail vérifié. Rien n'a été modifié.")
        call("/users/" + before["id"], {**before, "email": email, "emailVerified": True})
        after = call("/users/" + before["id"])
        ignored = {"email", "emailVerified"}
        if (after.get("email", "").lower() != email.lower() or after.get("emailVerified") is not True
                or {k: v for k, v in after.items() if k not in ignored}
                != {k: v for k, v in before.items() if k not in ignored}):
            raise Stopped("Le compte enregistré n'est pas celui attendu ; vérifiez-le dans Keycloak.")
        say("E-mail enregistré et marqué comme vérifié.")
        return before["id"], before["username"]


class Human:
    """The person at the terminal. The password is kept only between the two proofs of one step."""

    def __init__(self, keycloak, subject, username):
        self.keycloak, self.subject, self.username = keycloak, subject, username
        self.password = None
        self.access = None

    def sign_in(self, reason):
        for attempt in range(3):
            say(reason)
            self.password = hidden(f"Mot de passe DevLog de {readable(self.username)} : ")
            try:
                return self.proof()
            except WrongPassword as error:
                self.password = None
                if attempt == 2:
                    raise
                say(str(error) + " Réessayez.")

    def proof(self):
        token, self.access = self.keycloak.login(self.username, self.password, self.subject)
        return token

    def answer(self, prompt):
        try:
            if prompt in SECOND_PROOFS:
                if self.password is None:
                    raise Stopped("L'outil demande une seconde preuve sans la première.")
                say("Seconde connexion, distincte, avec le même mot de passe.")
                return self.proof()
            return self.sign_in("Identifiez-vous pour cette étape.")
        finally:
            if prompt not in FIRST_PROOFS:
                self.password = None


def approval(mode, phrase, installation, operation, subject, project):
    """Describe one exact expected confirmation. Any other phrase is refused."""
    expected = {
        "enroll": [
            (f"PROTECT-PERSONAL-OPERATOR {installation} {operation} {subject}",
             "Arrêter les services le temps d'une sauvegarde chiffrée, puis les redémarrer ?"),
            (f"ENROLL PERSONAL OPERATOR {installation} {subject}",
             "Vous inscrire comme opérateur de cette installation ?"),
        ],
        "apply": [
            (f"PROTECT-ADDITIVE-OWNER {installation} {operation} {project}",
             "Arrêter les services le temps d'une sauvegarde chiffrée, puis les redémarrer ?"),
            (rf"AUTHORIZE PERSONAL PROJECT OWNER {installation} {project} {subject} [0-9a-f]{{64}}",
             "Approuver exactement le plan ci-dessus, qui vous ajoute comme propriétaire du projet ?"),
            (rf"REVOKE PERSONAL OWNER AUTHORIZATION {UUID} {subject}",
             "L'ajout n'a pas eu lieu. Annuler l'autorisation restée inutilisée ?"),
        ],
    }[mode]
    for pattern, question in expected:
        if re.fullmatch(pattern, phrase):
            return question
    raise Stopped("L'outil demande une confirmation inattendue.")


def display(text):
    """Show the command's output without the per-container progress, which stays in the log."""
    text = "\n".join(line for line in text.split("\n") if not re.fullmatch(r" Container \S+  [A-Z][a-z]+", line))
    if text.strip():
        say(readable(text))


def run_operation(command, root, log_path, confirm, human):
    """Run the genuine command on its own terminal and answer its prompts.

    Its output goes to a file and it ignores hang-ups: if this assistant disappears, a running backup still
    finishes and restarts the services, and the next prompt then fails without an answer.
    """
    master, slave = pty.openpty()
    log = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | os.O_NOFOLLOW, 0o600)

    def own_terminal():
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)

    try:
        process = subprocess.Popen(command, cwd=root, stdin=slave, stdout=log, stderr=log,
                                   start_new_session=True, preexec_fn=own_terminal)
    finally:
        os.close(slave)
        os.close(log)
    refused = None
    screen = ""

    def respond(produce):
        """Send one answer, or an end of input that makes the command stop by itself."""
        nonlocal refused
        answer = b"\x04"
        if refused is None:
            try:
                try:
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                    answer = produce().encode("ascii") + b"\n"
                finally:
                    signal.signal(signal.SIGINT, busy)
            except Stopped as error:
                refused = error
            except KeyboardInterrupt:
                refused = Stopped("Arrêt demandé.")
            except Exception as error:  # Any failure must still let the command stop by itself.
                refused = Stopped(f"Erreur inattendue ({type(error).__name__}).")
        os.write(master, answer)

    def busy(*_):
        say("\nOpération en cours : attendez la prochaine question.")

    previous = signal.signal(signal.SIGINT, busy)
    try:
        with open(log_path, encoding="utf-8", errors="replace") as output:
            shown = ""
            while True:
                finished = process.poll() is not None
                if select.select([master], [], [], 0.2)[0]:
                    with contextlib.suppress(OSError):
                        screen += os.read(master, 65536).decode("utf-8", "replace")
                shown += output.read()
                if shown.endswith(CONFIRM):
                    text, shown = shown.removesuffix(CONFIRM).rstrip("\n"), ""
                    context, _, phrase = text.rpartition("\n")
                    display(context)
                    respond(lambda: confirm(phrase))
                elif proof := PROOF.search(screen):
                    screen = ""
                    respond(lambda: human.answer(proof[0]))
                elif finished:
                    display(shown.strip("\n"))
                    return process.returncode, refused
                elif shown.count("\n") > 1:
                    # Hold the last complete line: it may be the phrase of the next question.
                    lines, last, tail = shown.rsplit("\n", 2)
                    display(lines)
                    shown = last + "\n" + tail
    finally:
        signal.signal(signal.SIGINT, previous)
        os.close(master)


def projects(installation):
    """The projects of this installation, read without any write access."""
    containers = subprocess.run(
        ["docker", "ps", "-q", "--no-trunc", "--filter", f"label=com.docker.compose.project={installation}",
         "--filter", "label=com.docker.compose.service=postgres"],
        capture_output=True, text=True, timeout=30, check=False).stdout.split()
    if len(containers) != 1:
        raise Stopped("La base de l'installation n'est pas démarrée.")
    result = subprocess.run(
        ["docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
         containers[0], "psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-U", "devlog_bootstrap", "-d", "devlog_ai",
         "-c", "SELECT id || ' ' || slug FROM projects ORDER BY slug"],
        capture_output=True, text=True, timeout=30, check=False)
    rows = [line.split(" ", 1) for line in result.stdout.splitlines()]
    if result.returncode or not rows or any(len(row) != 2 or not re.fullmatch(UUID, row[0]) for row in rows):
        raise Stopped("La liste des projets est illisible.")
    return rows


def access_report(port, access_token, rows, granted):
    """Ask Core itself: the granted project must answer, and the others must stay hidden."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    codes = {}
    for project, slug in rows:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/v1/projects/{project}/agent-sessions?page=0&size=1",
            headers={"Authorization": "Bearer " + access_token, "Host": f"devlog.localhost:{port}"})
        try:
            with opener.open(request, timeout=20) as response:
                codes[slug] = response.status
        except urllib.error.HTTPError as error:
            codes[slug] = error.code
        except OSError:
            codes[slug] = 0
    slugs = dict(rows)
    say("Accès constatés : " + ", ".join(f"{readable(slug)} {code}" for slug, code in codes.items()))
    return codes[slugs[granted]] == 200, [slug for slug, code in codes.items()
                                          if slug != slugs[granted] and code != 404]


def installation_settings(root):
    installation = (root / ".project").read_text(encoding="ascii").strip()
    selected = (root / ".active-operations").read_text(encoding="ascii").strip()
    operation = json.loads(private_file(root / ".fresh-cutover.json")).get("operationId", "")
    settings = dict(line.split("=", 1) for line in private_file(root / ".env").decode().splitlines()
                    if "=" in line and not line.startswith("#"))
    port, agent = settings.get("FRONTEND_PORT", ""), settings.get("KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", "")
    if (not re.fullmatch(r"devlog-[0-9a-f]{16}", installation) or not re.fullmatch(r"[0-9a-f]{64}", selected)
            or not re.fullmatch(UUID, operation) or not re.fullmatch(r"[1-9][0-9]{3,4}", port)):
        raise Stopped("Cette installation n'est pas dans l'état attendu.")
    return installation, root / "operations" / selected / "deploy.py", operation, port, agent


def assist(args):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Stopped("Lancez cet assistant dans un terminal.")
    root, identity, backups = (path.resolve(strict=True) for path in (args.root, args.recovery_identity, args.backups))
    require_private(identity, identity.lstat())  # Checked only; the Operations command reads the key.
    installation, manager, retained, port, agent = installation_settings(root)
    mode = {"enroll": "enroll", "grant": "apply"}[args.mode]
    say(f"Installation : {installation}")
    keycloak = Keycloak(port)
    subject, username = prepare_account(
        keycloak, private_file(root / "secrets" / "keycloak-admin").decode().strip(), agent)
    human = Human(keycloak, subject, username)
    human.sign_in("Essai de connexion, avant tout arrêt des services.")
    human.password = human.access = None
    say("Connexion réussie.")

    operation = str(uuid.uuid4())
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = backups / f"{installation}-{args.mode}-{stamp}.age"
    log = backup.with_suffix(".log")
    project, rows, approved = None, [], []
    command = [sys.executable, "-I", "-B", str(manager), "fresh-cutover", "additive-owner-recovery", mode,
               "--root", str(root), "--operation-id", retained, "--recovery-operation-id", operation,
               "--subject", subject, "--backup-output", str(backup), "--recovery-identity", str(identity)]
    if mode == "enroll":
        command += ["--enrollment-mode", "LEGACY_EXCEPTIONAL"]
    else:
        rows = projects(installation)
        project = rows[choose("De quel projet devenez-vous propriétaire ?", [slug for _, slug in rows])][0]
        command += ["--project", project, "--operator", subject]
    say(f"Identifiant de l'opération, à conserver : {operation}")
    say(f"Journal : {log}")
    say("Contrôles de l'installation en cours (une à deux minutes)…")

    def confirm(phrase):
        question = approval(mode, phrase, installation, operation, subject, project)
        if not agreed(question):
            raise Stopped("Vous avez refusé cette étape.")
        approved.append(phrase)
        say("Merci. Opération en cours, ne fermez pas le terminal…")
        return phrase

    started = time.monotonic()
    code, refused = run_operation(command, root, log, confirm, human)
    say(f"Durée : {round(time.monotonic() - started)} s")
    if refused and not approved:
        raise Stopped(f"{refused} Aucun service n'a été arrêté et il n'y a rien à reprendre.")
    if code or refused:
        raise Stopped((f"{refused} " if refused else "") + "L'opération n'est pas confirmée. Ne la relancez pas avant "
                      f"d'avoir lu le journal ; son identifiant est {operation}.")
    if mode == "enroll":
        say("Vous êtes inscrit comme opérateur.")
        return
    allowed, exposed = access_report(port, human.access, rows, project)
    if not allowed or exposed:
        raise Stopped("L'ajout est enregistré, mais les accès constatés ne sont pas ceux attendus.")
    say("Vous êtes propriétaire du projet ; les autres projets restent refusés.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=("enroll", "grant"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--recovery-identity", required=True, type=Path)
    parser.add_argument("--backups", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        assist(args)
        return 0
    except Stopped as error:
        print(f"Arrêt : {error}", file=sys.stderr)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        # The message of such an error may quote its input.
        print(f"Arrêt : erreur inattendue ({type(error).__name__}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
