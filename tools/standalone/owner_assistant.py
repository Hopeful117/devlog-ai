#!/usr/bin/env python3
"""Terminal assistant for the ownership, cutover, Claude Desktop and prospective baseline steps (ADR-093).

It runs the unchanged command of the selected Operations version and answers its prompts from plain
questions to the human. It never decides: every confirmation needs an explicit "oui", and every identity
proof is a new Keycloak login with a password typed by the human at a hidden prompt.

The password and the tokens stay in memory. They are never printed, logged, or passed as arguments.
One person holds both roles; use the Operations command directly for two different people.

  owner_assistant.py enroll --root ROOT --recovery-identity KEY --backups DIRECTORY
  owner_assistant.py grant  --root ROOT --recovery-identity KEY --backups DIRECTORY

The cutover takes two separate runs. Before the opening, "return" always leads back to the original installation.

  owner_assistant.py prepare  --root ROOT --recovery-identity KEY --backups DIRECTORY --destination NEW
  owner_assistant.py activate --root ROOT --backups DIRECTORY
  owner_assistant.py return   --root ROOT --backups DIRECTORY

On the installation in use, "desktop" creates the dedicated identity of Claude Desktop and proves its access.

  owner_assistant.py desktop --root NEW --secret-file FILE

With --check, it changes nothing: it reviews an identity that already exists, using the file that holds its secret.
With --replace-secret, it keeps a conforming identity and gives it a new secret, kept in a new file.

"baseline" records the single, permanent starting point of the installation in use. Run again, it only reads it.

  owner_assistant.py baseline --root ROOT --recovery-identity KEY --backups DIRECTORY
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
import socket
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
DESKTOP = "devlog-mcp-claude-desktop"
# A service identity only: no browser, no password login, no inherited role, and tokens for Core alone.
DESKTOP_SETTINGS = {
    "clientId": DESKTOP, "name": "DevLog MCP Claude Desktop", "enabled": True, "protocol": "openid-connect",
    "publicClient": False, "serviceAccountsEnabled": True, "standardFlowEnabled": False,
    "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "fullScopeAllowed": False,
}
DESKTOP_AUDIENCE = {
    "name": "devlog-core-audience", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
    "config": {"included.client.audience": CLIENT, "access.token.claim": "true", "id.token.claim": "false"},
}
# Keycloak adds these three to every service identity. They only describe the caller.
SERVICE_NOTES = {"client_id", "clientHost", "clientAddress"}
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
    "Fresh DevLog browser ID token for exact final baseline authorization: ",
}
SECOND_PROOFS = {
    "Sign in again; fresh ID token for distinct operator proof 2: ",
    "Fresh DevLog ID token for enrolled operator plan: ",
    "Fresh DevLog ID token for enrolled operator authorization: ",
    "Fresh DevLog ID token for enrolled operator apply: ",
    # Its first login is the trial made just before the command starts.
    "Fresh DevLog browser ID token for prospective baseline assessment: ",
    "Fresh DevLog browser ID token for baseline consumption: ",
}
SINGLE_PROOFS = {
    "Fresh DevLog ID token for enrolled operator revocation: ",
    "Fresh DevLog browser ID token for lost-response authorization revocation: ",
    "Fresh DevLog browser ID token for unused baseline authorization revocation: ",
}
CHALLENGE = "\n> "
VALIDATION = "/fresh-cluster-validation"
BINDING = ".fresh-cutover-target.json"  # In the new installation: its pending source, then the final receipt.
VALIDATION_LINK = re.compile(r"^http://devlog\.localhost:18084/\S+\n", re.M)
SHA = r"[0-9a-f]{64}"
PROGRESS = {
    "SOURCE_FENCED": "Services arrêtés. Sauvegarde chiffrée en cours…",
    "SOURCE_BACKUP_VERIFIED": "Sauvegarde vérifiée. Reconstruction de la nouvelle installation…",
    "TARGET_RECONSTRUCTED": "Nouvelle installation reconstruite. Vérifications…",
    "TARGET_VALIDATED": "Nouvelle installation vérifiée, puis refermée.",
}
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


def claims_of(token):
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Keycloak:
    """The installation's own Keycloak, reached only through its loopback address."""

    def __init__(self, callback_port, address=KEYCLOAK_ADDRESS):
        self.address = address
        self.callback = f"devlog.localhost:{callback_port}"
        self.callback_address = f"http://127.0.0.1:{callback_port}"
        self.redirect = f"http://{self.callback}/"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, path, data=None, *, method=None, headers=None, address=None):
        request = urllib.request.Request((address or self.address) + path, data=data, method=method,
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
        """A short administrator session, closed as soon as the work is done."""
        session = self.administrator(installed_password)

        def call(path, value=None, method="PUT"):
            status, _, body = self.request(
                "/admin/realms/devlog" + path, None if value is None else json.dumps(value).encode(),
                method="GET" if value is None else method,
                headers={"Authorization": "Bearer " + session["access_token"], "Content-Type": "application/json"})
            if status == 409:
                raise Stopped("Cet e-mail est déjà utilisé par un autre compte." if path.startswith("/users")
                              else "Cette identité vient d'être créée par ailleurs.")
            if status not in {200, 201, 204}:
                raise Stopped(f"Keycloak refuse l'opération (code {status}).")
            return json.loads(body) if body else None

        try:
            yield call
        finally:
            with contextlib.suppress(Stopped):
                self.request(MASTER + "/logout", urllib.parse.urlencode({
                    "client_id": "admin-cli", "refresh_token": session.get("refresh_token", "")}).encode())

    def authorization_code(self, query, username, password):
        """Submit the login form of one authorization request. Returns the callback's query string."""
        status, headers, page = self.request("/realms/devlog/protocol/openid-connect/auth?"
                                             + urllib.parse.urlencode(query))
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
        if (status not in {302, 303} or location.split("?", 1)[0] != query["redirect_uri"]
                or parameters.get("state") != [query["state"]] or len(parameters.get("code", [])) != 1):
            raise Stopped("Keycloak demande une étape de plus pour ce compte (mot de passe à changer, profil à "
                          "compléter ou second facteur). Connectez-vous une fois à DevLog, puis recommencez.")
        return urllib.parse.urlsplit(location).query

    def login(self, username, password, subject=None):
        """One complete, new login. Returns its ID token and access token."""
        verifier, state, nonce = (secrets.token_urlsafe(48) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        answer = self.authorization_code({
            "client_id": CLIENT, "redirect_uri": self.redirect, "response_type": "code", "scope": "openid",
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
            "prompt": "login"}, username, password)
        status, _, body = self.request("/realms/devlog/protocol/openid-connect/token", urllib.parse.urlencode({
            "grant_type": "authorization_code", "client_id": CLIENT, "redirect_uri": self.redirect,
            "code": urllib.parse.parse_qs(answer)["code"][0], "code_verifier": verifier}).encode())
        if status != 200:
            raise Stopped("Keycloak n'a pas délivré de jeton.")
        tokens = json.loads(body)
        token = tokens["id_token"]
        claims = claims_of(token)
        # Core verifies the signature and every rule. This only gives a clear reason before it is asked.
        if ((claims.get("iss"), claims.get("nonce")) != (ISSUER, nonce)
                or not re.fullmatch(UUID, claims.get("sub", "")) or subject not in {None, claims["sub"]}):
            raise Stopped("La connexion ne correspond pas au compte choisi.")
        if claims.get("email_verified") is not True:
            raise Stopped("L'e-mail de ce compte n'est pas vérifié.")
        if len(token) > 4000:
            raise Stopped("Le jeton est trop long pour la saisie de l'outil.")
        return token, tokens["access_token"]

    def service_token(self, client, secret):
        """A token of a service identity, and whether it is limited to Core and carries no role."""
        status, _, body = self.request("/realms/devlog/protocol/openid-connect/token", urllib.parse.urlencode({
            "grant_type": "client_credentials", "client_id": client, "client_secret": secret}).encode())
        if status != 200:
            raise Stopped(f"Keycloak refuse l'identité avec le secret de ce fichier (code {status}).")
        token = json.loads(body)["access_token"]
        claims = claims_of(token)
        limited = ((claims.get("iss"), claims.get("azp")) == (ISSUER, client)
                   and claims.get("aud") in (CLIENT, [CLIENT])
                   and not claims.get("realm_access") and not claims.get("resource_access"))
        return token, limited

    def answer_link(self, link, username, password):
        """Sign in through the exact link that the cutover command prints, instead of a browser."""
        parts = urllib.parse.urlsplit(link)
        values = urllib.parse.parse_qs(parts.query)
        query = {name: value[0] for name, value in values.items()}
        expected = {"client_id": CLIENT, "response_type": "code", "scope": "openid", "prompt": "login",
                    "redirect_uri": f"http://{self.callback}{VALIDATION}", "code_challenge_method": "S256"}
        if (f"{parts.scheme}://{parts.netloc}{parts.path}" != ISSUER + "/protocol/openid-connect/auth"
                or any(len(value) != 1 for value in values.values())
                or set(query) != {*expected, "state", "code_challenge"}
                or any(query[name] != value for name, value in expected.items())):
            raise Stopped("L'outil propose un lien de connexion inattendu.")
        answer = self.authorization_code(query, username, password)
        if self.request(f"{VALIDATION}?{answer}", headers={"Host": self.callback},
                        address=self.callback_address)[0] != 200:
            raise Stopped("L'outil n'a pas accepté la connexion.")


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
        "baseline": [
            (rf"PROTECT-PROSPECTIVE-BASELINE {installation} {operation} {SHA}",
             "Arrêter les services le temps d'une sauvegarde chiffrée, puis les redémarrer ?"),
            (rf"AUTHORIZE PERSONAL PROSPECTIVE BASELINE {installation} {operation} {SHA}",
             "Enregistrer cet état comme point de départ ? C'est définitif : ni modification, ni suppression."),
            (rf"REVOKE PERSONAL BASELINE AUTHORIZATION {UUID} {installation} {subject}",
             "L'enregistrement n'a pas eu lieu. Annuler l'autorisation restée inutilisée ?"),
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


def run_operation(command, root, log_path, confirm, human, cutover=None, error_terminal=False):
    """Run the genuine command on its own terminal and answer its prompts.

    A cutover brings its own prompts, login link and progress; its raw output stays in the log.

    Its output goes to a file and it ignores hang-ups: if this assistant disappears, a running backup still
    finishes and restarts the services, and the next prompt then fails without an answer.

    A command that insists on a terminal for its errors gets one, copied to the same file by a separate process
    that also outlives this assistant.
    """
    master, slave = pty.openpty()
    log = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | os.O_NOFOLLOW, 0o600)

    errors, relay, settings = log, None, None
    if error_terminal:
        source, errors = pty.openpty()
        attributes = termios.tcgetattr(errors)
        attributes[1] &= ~termios.OPOST  # The file keeps the text as it was written.
        termios.tcsetattr(errors, termios.TCSANOW, attributes)
        relay = subprocess.Popen(["cat"], stdin=source, stdout=log, stderr=subprocess.DEVNULL, start_new_session=True)
        os.close(source)
        settings = {**os.environ, "COMPOSE_PROGRESS": "plain", "COMPOSE_ANSI": "never"}

    def own_terminal():
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)

    try:
        process = subprocess.Popen(command, cwd=root, stdin=slave, stdout=log, stderr=errors, env=settings,
                                   start_new_session=True, preexec_fn=own_terminal)
    finally:
        if relay:
            os.close(errors)
        os.close(slave)
        os.close(log)
    refused = None
    screen = ""
    prompts = cutover.prompts if cutover else {CONFIRM: confirm}
    show = cutover.show if cutover else display

    def respond(produce, refusal=b"\x04"):
        """Send one answer, or an end of input that makes the command stop by itself."""
        nonlocal refused
        answer = refusal
        if refused is None:
            try:
                try:
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                    text = produce()
                    answer = b"" if text is None else text.encode("ascii") + b"\n"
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
                if finished and relay:
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        relay.wait(timeout=10)
                if select.select([master], [], [], 0.2)[0]:
                    with contextlib.suppress(OSError):
                        screen += os.read(master, 65536).decode("utf-8", "replace")
                shown += output.read()
                if cutover:
                    cutover.progress()
                if prompt := next((prompt for prompt in prompts if shown.endswith(prompt)), None):
                    text, shown = shown.removesuffix(prompt).rstrip("\n"), ""
                    context, _, phrase = text.rpartition("\n")
                    show(context)
                    respond(lambda: prompts[prompt](phrase))
                elif cutover and (link := VALIDATION_LINK.search(shown)):
                    shown = shown[link.end():]
                    # The command is not reading its input here: only an interruption makes it stop.
                    respond(lambda: cutover.visit(link[0].strip()), b"\x03")
                elif proof := PROOF.search(screen):
                    screen = ""
                    respond(lambda: human.answer(proof[0]))
                elif finished:
                    show(shown.strip("\n"))
                    return process.returncode, refused
                elif shown.count("\n") > 1:
                    # Hold the last complete line: it may be the phrase of the next question.
                    lines, last, tail = shown.rsplit("\n", 2)
                    show(lines)
                    shown = last + "\n" + tail
    finally:
        signal.signal(signal.SIGINT, previous)
        os.close(master)


def read_database(installation, query):
    """Rows of one query on this installation, read without any write access."""
    containers = subprocess.run(
        ["docker", "ps", "-q", "--no-trunc", "--filter", f"label=com.docker.compose.project={installation}",
         "--filter", "label=com.docker.compose.service=postgres"],
        capture_output=True, text=True, timeout=30, check=False).stdout.split()
    if len(containers) != 1:
        raise Stopped("La base de l'installation n'est pas démarrée.")
    result = subprocess.run(
        ["docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
         containers[0], "psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-U", "devlog_bootstrap", "-d", "devlog_ai",
         "-c", query],
        capture_output=True, text=True, timeout=30, check=False)
    if result.returncode:
        raise Stopped("La base de l'installation est illisible.")
    return result.stdout.splitlines()


def projects(installation):
    rows = [line.split(" ", 1) for line in
            read_database(installation, "SELECT id || ' ' || slug FROM projects ORDER BY slug")]
    if not rows or any(len(row) != 2 or not re.fullmatch(UUID, row[0]) for row in rows):
        raise Stopped("La liste des projets est illisible.")
    return rows


def access_codes(port, access_token, rows):
    """Ask Core itself which projects answer this person."""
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
    say("Accès constatés : " + ", ".join(f"{readable(slug)} {code}" for slug, code in codes.items()))
    return codes


def desktop_secret(path):
    """The secret kept in this file, or None while the file does not exist."""
    try:
        secret = private_file(path).decode("ascii", "replace")
    except FileNotFoundError:
        return None
    if not re.fullmatch(SHA + "\n", secret):
        raise Stopped(f"Le fichier {path} n'a pas été écrit par cet assistant, ou il est incomplet. Rien n'a changé.")
    return secret.strip()


def keep_secret(path):
    """Write a new secret once, durably, before Keycloak knows it: a stopped run can always continue."""
    secret = secrets.token_hex(32)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as stream:
        stream.write(secret + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return secret


def desktop_review(call, client):
    """What goes beyond the expected limits of this identity, then what is unusual but has no effect."""
    gaps = [f"{key} = {readable(json.dumps(client.get(key)))}" for key, value in DESKTOP_SETTINGS.items()
            if key != "name" and client.get(key) != value]
    audiences = 0
    for mapper in client.get("protocolMappers") or []:
        config = mapper.get("config", {})
        if (mapper.get("protocolMapper") == "oidc-usersessionmodel-note-mapper"
                and config.get("user.session.note") in SERVICE_NOTES
                and config.get("claim.name") == config["user.session.note"]):
            continue
        kept = {key: config.get(key) for key in DESKTOP_AUDIENCE["config"]}
        # Keycloak completes the configuration with options that are off, or that only concern introspection.
        extra = {value for key, value in config.items() if key not in {*kept, "introspection.token.claim"}}
        if (any(mapper.get(key) != DESKTOP_AUDIENCE[key] for key in ("protocol", "protocolMapper"))
                or kept != DESKTOP_AUDIENCE["config"] or extra - {"false"}):
            gaps.append(f"contenu de jeton « {readable(str(mapper.get('name')))} »")
        else:
            audiences += 1
    if audiences != 1:
        gaps.append(f"destinataires {CLIENT} déclarés : {audiences} au lieu de 1")
    if client.get("serviceAccountsEnabled"):
        account = call(f"/clients/{client['id']}/service-account-user")
        roles = call(f"/users/{account['id']}/role-mappings")
        names = [role["name"] for role in roles.get("realmMappings") or [] if role["name"] != "default-roles-devlog"]
        names += [f"{owner}/{role['name']}" for owner, value in (roles.get("clientMappings") or {}).items()
                  for role in value["mappings"]]
        if names:
            gaps.append("rôles attribués : " + readable(", ".join(names)))
    # Without a browser login, a return address is never used.
    browser = client.get("standardFlowEnabled") or client.get("implicitFlowEnabled")
    unused = client.get("redirectUris") and not browser
    return gaps, ["adresses de retour enregistrées"] if unused else []


def find_desktop(call):
    found = [client for client in call("/clients?clientId=" + DESKTOP) if client["clientId"] == DESKTOP]
    if len(found) > 1:
        raise Stopped("Keycloak annonce plusieurs identités du même nom.")
    return found[0] if found else None


def prepare_desktop(keycloak, installed_password, path):
    """Create the identity once. An existing one is accepted only with these exact limits and this secret file."""
    with keycloak.administration(installed_password) as call:
        secret, client, created = desktop_secret(path), find_desktop(call), False
        if client is None:
            secret = secret or keep_secret(path)
            call("/clients", {**DESKTOP_SETTINGS, "protocolMappers": [DESKTOP_AUDIENCE], "secret": secret}, "POST")
            client, created = find_desktop(call), True
        elif secret is None:
            raise Stopped("Cette identité existe déjà et son secret n'est pas dans ce fichier. Rien n'a changé. "
                          "Vérifiez-la avec « --check » et le fichier qui contient son secret.")
        if client is None or desktop_review(call, client)[0]:
            raise Stopped("L'identité créée n'a pas les réglages attendus." if created else
                          "Cette identité existe déjà avec d'autres réglages. Rien n'a changé.")
    return secret, created


def replace_secret(keycloak, installed_password, path):
    """Give a conforming identity a new secret, and nothing else. The file comes first, as for a creation."""
    with keycloak.administration(installed_password) as call:
        before = find_desktop(call)
        if before is None:
            raise Stopped("Cette identité n'existe pas encore. Rien n'a changé.")
        if desktop_review(call, before)[0]:
            raise Stopped("Cette identité n'a pas les réglages attendus : vérifiez-la avec « --check ». "
                          "Rien n'a changé.")
        secret = desktop_secret(path) or keep_secret(path)
        call("/clients/" + before["id"], {**before, "secret": secret})
        after = find_desktop(call)

        def settings(client):
            attributes = {key: value for key, value in (client.get("attributes") or {}).items()
                          if not key.startswith("client.secret.")}
            return {**client, "secret": None, "attributes": attributes}

        if after is None or settings(after) != settings(before):
            raise Stopped("Le secret est remplacé, mais un autre réglage de l'identité a changé. Ne l'utilisez pas.")
    return secret


def check_desktop(keycloak, installed_password, path, port, rows, expected):
    """Review an existing identity completely before concluding. Nothing is written."""
    try:
        secret = private_file(path).decode("ascii", "replace").strip()
    except FileNotFoundError:
        raise Stopped(f"Le fichier {path} n'existe pas. Rien n'a changé.") from None
    if not re.fullmatch(r"[!-~]{16,256}", secret):
        raise Stopped(f"Le fichier {path} ne contient pas de secret utilisable. Rien n'a changé.")
    with keycloak.administration(installed_password) as call:
        client = find_desktop(call)
        if client is None:
            raise Stopped("Cette identité n'existe pas encore. Rien n'a changé.")
        gaps, notes = desktop_review(call, client)
    say("Réglages : " + ("conformes." if not gaps else "écarts constatés."))
    for gap in gaps:
        say(f"  Écart : {gap}")
    for note in notes:
        say(f"  Sans effet : {note}")
    try:
        token, limited = keycloak.service_token(DESKTOP, secret)
    except Stopped as error:
        say(f"Secret : {error}")
        raise Stopped("L'identité existante n'est pas utilisable telle quelle. Rien n'a changé.") from None
    say("Secret : accepté.")
    say("Jeton : " + ("limité à DevLog, sans rôle." if limited else "limites dépassées."))
    allowed = access_codes(port, token, rows) == expected
    if gaps or not limited or not allowed:
        raise Stopped("L'identité existante n'est pas conforme. Rien n'a changé.")
    say("Accès conformes. L'identité existante et son secret peuvent être gardés. Rien n'a changé.")


def runtime_project(root):
    """The Compose project that serves this installation, which a reconstructed one keeps under another name."""
    result = subprocess.run([sys.executable, "-I", "-B", str(root / "maintenance.py"), "runtime-project", str(root)],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    if result.returncode:
        raise Stopped("L'installation en service n'est pas reconnue.")
    return result.stdout.strip()


def desktop(root, port, path, check=False, replace=False):
    """The dedicated identity of Claude Desktop, then what Core really lets it read."""
    path = path.parent.resolve(strict=True) / path.name
    folder = path.parent.stat()
    if folder.st_uid != os.geteuid() or folder.st_mode & 0o022 or path.is_relative_to(root):
        raise Stopped("Choisissez pour le secret un dossier à vous, hors de l'installation.")
    settings = environment(root)
    listed = {name: {item.strip() for item in settings.get(name, "").split(",") if item.strip()}
              for name in ("KEYCLOAK_MCP_ACTOR_CLIENT_ID", "KEYCLOAK_MCP_AGENT_PROJECTS")}
    if DESKTOP not in listed["KEYCLOAK_MCP_ACTOR_CLIENT_ID"]:
        raise Stopped("Cette installation n'est pas configurée pour accepter Claude Desktop.")
    rows = projects(runtime_project(root))
    expected = {slug: 200 if slug in listed["KEYCLOAK_MCP_AGENT_PROJECTS"] else 404 for _, slug in rows}
    if set(expected.values()) != {200, 404}:
        raise Stopped("La vérification exige un projet autorisé et un projet refusé.")
    if not check:
        desktop_secret(path)  # An unusable file stops here, before any question.
    say(f"Identité de Claude Desktop à {'vérifier' if check else 'préparer'} : {DESKTOP}")
    if replace:
        say("  Son secret actuel sera définitivement refusé : tout programme qui l'utilise devra recevoir le nouveau.")
    say("  Projets autorisés : " + ", ".join(readable(slug) for slug, code in expected.items() if code == 200))
    say("  Projets refusés : " + ", ".join(readable(slug) for slug, code in expected.items() if code == 404))
    say(f"  Secret, jamais affiché : {path}")
    if not agreed("Vérifier cette identité existante, sans rien modifier ?" if check else
                  "Remplacer le secret de cette identité dans Keycloak, puis vérifier ses accès ?" if replace else
                  "Créer cette identité dans Keycloak si elle n'existe pas encore, puis vérifier ses accès ?"):
        raise Stopped("Vous avez refusé cette étape. Rien n'a changé.")
    keycloak = Keycloak(port)
    administrator = private_file(root / "secrets" / "keycloak-admin").decode().strip()
    if check:
        return check_desktop(keycloak, administrator, path, port, rows, expected)
    if replace:
        secret = replace_secret(keycloak, administrator, path)
        say("Secret remplacé. Les réglages de l'identité sont inchangés.")
    else:
        secret, created = prepare_desktop(keycloak, administrator, path)
        say("Identité créée." if created else "Identité déjà présente, avec les réglages attendus.")
    token, limited = keycloak.service_token(DESKTOP, secret)
    if not limited:
        raise Stopped("Le jeton de cette identité n'a pas les limites attendues.")
    if access_codes(port, token, rows) != expected:
        raise Stopped("L'identité existe, mais les accès constatés ne sont pas ceux attendus. "
                      "Ne l'utilisez pas dans Claude Desktop.")
    say("Accès conformes. La configuration de Claude Desktop n'a pas été modifiée.")


def access_report(port, access_token, rows, granted):
    """The granted project must answer, and the others must stay hidden."""
    codes, slugs = access_codes(port, access_token, rows), dict(rows)
    return codes[slugs[granted]] == 200, [slug for slug, code in codes.items()
                                          if slug != slugs[granted] and code != 404]


def environment(root):
    return dict(line.split("=", 1) for line in private_file(root / ".env").decode().splitlines()
                if "=" in line and not line.startswith("#"))


def installation_settings(root):
    installation = (root / ".project").read_text(encoding="ascii").strip()
    selected = (root / ".active-operations").read_text(encoding="ascii").strip()
    settings = environment(root)
    port, agent = settings.get("FRONTEND_PORT", ""), settings.get("KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", "")
    if (not re.fullmatch(r"devlog-[0-9a-f]{16}", installation) or not re.fullmatch(r"[0-9a-f]{64}", selected)
            or not re.fullmatch(r"[1-9][0-9]{3,4}", port)):
        raise Stopped("Cette installation n'est pas dans l'état attendu.")
    return installation, root / "operations" / selected / "deploy.py", port, agent


def identify(keycloak):
    """A trial login of the account that the human names. Returns the name, password, subject and access token."""
    for attempt in range(3):
        username = ask("Votre nom d'utilisateur DevLog : ")
        password = hidden(f"Mot de passe DevLog de {readable(username)} : ")
        try:
            token, access = keycloak.login(username, password)
            return username, password, claims_of(token)["sub"], access
        except WrongPassword as error:
            if attempt == 2:
                raise
            say(str(error) + " Réessayez.")


def journal(root):
    return json.loads(private_file(root / ".fresh-cutover.json"))


class Cutover:
    """The preparation, the opening and the return, each through the installed command."""

    def __init__(self, root, manager, backups, installation, port):
        self.root, self.manager, self.backups = root, manager, backups
        self.installation, self.port = installation, port
        self.keycloak = Keycloak(port)
        self.operation = self.note = self.username = self.password = None
        self.prompts, self.approved, self.stages = {}, False, 0

    def status(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(self.manager), "fresh-cutover", "reconcile", str(self.root)],
            cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
        if result.returncode:
            raise Stopped("L'état de la bascule est illisible.")
        return json.loads(result.stdout)

    def show(self, text):
        for line in text.split("\n"):
            # EOFError only repeats the human's own refusal.
            if re.match(r"[A-Z][a-z ]+ blocked: ", line) and "EOFError" not in line:
                say(readable(line))

    def progress(self):
        """Tell each stage that the command has durably recorded for this operation."""
        with contextlib.suppress(OSError, ValueError, KeyError):
            record = journal(self.root)
            if record["operationId"] == self.operation:
                for entry in record["stages"][self.stages:]:
                    self.stages += 1
                    if entry["stage"] in PROGRESS and self.approved:
                        say(PROGRESS[entry["stage"]])

    def visit(self, link):
        say("Connexion à la nouvelle installation, avec le mot de passe déjà saisi…")
        try:
            self.keycloak.answer_link(link, self.username, self.password)
        finally:
            self.password = None

    def log(self, name):
        stamp = f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        return self.backups / f"{self.installation}-{name}-{stamp}.log"

    def run(self, name, command):
        log = self.log(name)
        say(f"Journal : {log}")
        started = time.monotonic()
        command = [sys.executable, "-I", "-B", *map(str, command)]
        code, refused = run_operation(command, self.root, log, None, None, self)
        say(f"Durée : {round(time.monotonic() - started)} s")
        return code, refused

    def note_path(self):
        return self.backups / f"{self.installation}-cutover-{self.operation}.json"

    def paths(self):
        return ["--root", self.root, "--backup-output", self.note["backup"],
                "--target-destination", self.note["destination"], "--operation-id", self.operation]

    def prepare(self, identity, destination):
        if self.status().get("blocksNewOperation"):
            raise Stopped("Une bascule est déjà ouverte : continuez avec « activate » ou « return ».")
        destination = destination.parent.resolve(strict=True) / destination.name
        if os.path.lexists(destination):
            raise Stopped("Le dossier de la nouvelle installation existe déjà.")
        say("Votre mot de passe est essayé maintenant, avant tout arrêt. Il servira une seconde fois, "
            "pour vérifier la nouvelle installation, puis sera oublié.")
        self.username, self.password, subject, access = identify(self.keycloak)
        codes = access_codes(self.port, access, projects(self.installation))
        allowed, denied = ([slug for slug, code in codes.items() if code == wanted] for wanted in (200, 404))
        if not allowed or not denied or set(codes.values()) != {200, 404}:
            raise Stopped("La vérification exige un projet que vous pouvez lire et un autre qui vous est refusé.")
        if read_database(self.installation, "SELECT EXISTS (SELECT FROM project_commits)") != ["t"]:
            raise Stopped("La vérification exige un historique de projet déjà importé.")
        self.operation = str(uuid.uuid4())
        backup = self.log("cutover").with_suffix(".age")
        self.note = {"operationId": self.operation, "backup": str(backup), "destination": str(destination),
                     "username": self.username, "subject": subject, "access": codes}
        exact = (rf"PREPARE FRESH CLUSTER {self.operation} {self.installation} {SHA} "
                 rf"{hashlib.sha256(os.fsencode(destination)).hexdigest()} {SHA} {SHA} {SHA}")

        def confirm(phrase):
            if not re.fullmatch(exact, phrase):
                raise Stopped("L'outil demande une confirmation inattendue.")
            say("Les contrôles sont bons. Voici ce qui va se passer :")
            say(f"  Installation d'origine : {self.root}")
            say(f"  Sauvegarde chiffrée : {backup}")
            say(f"  Nouvelle installation : {destination}")
            say("DevLog s'arrête et reste arrêté jusqu'à l'ouverture de la nouvelle installation, ou jusqu'au "
                "retour à celle d'origine. Rien n'est supprimé.")
            if not agreed("Arrêter DevLog et préparer la nouvelle installation ?"):
                raise Stopped("Vous avez refusé cette étape.")
            # Kept first: without these paths, neither the opening nor the return could be resumed.
            fd = os.open(self.note_path(), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(self.note, stream, indent=1)
                stream.flush()
                os.fsync(stream.fileno())
            self.approved = True
            say("Merci. Plusieurs minutes d'attente, ne fermez pas le terminal…")
            return phrase

        self.prompts = {
            CHALLENGE: confirm,
            "Confirmed Keycloak user subject (UUID): ": lambda _: subject,
            "Existing project slug this user can read: ": lambda _: allowed[0],
            "Existing project slug this user cannot read: ": lambda _: denied[0],
        }
        say(f"Identifiant de l'opération, à conserver : {self.operation}")
        say("Contrôles de l'installation en cours (une à deux minutes)…")
        try:
            code, refused = self.run("prepare", [
                self.manager, "fresh-cutover", "run", *self.paths(), "--recovery-identity", identity,
                "--confirm-production-run"])
        finally:
            self.password = None
        if not self.approved:
            raise Stopped(f"{refused or 'Les contrôles ont échoué.'} Aucun service n'a été arrêté et il n'y a "
                          "rien à reprendre.")
        status = self.status()
        if code == 0 and not refused and (status["operationId"], status["state"]) == (
                self.operation, "READY_FOR_SEPARATE_CUTOVER"):
            say("La nouvelle installation est prête et refermée. DevLog est arrêté.")
            say("Pour l'ouvrir, lancez « activate » ; pour revenir à l'installation d'origine, « return ».")
            return
        if refused:
            say(str(refused))
        if status.get("operationId") != self.operation or not status["blocksNewOperation"]:
            raise Stopped("La préparation a échoué avant tout arrêt ; il n'y a rien à reprendre.")
        say("La préparation a échoué. L'installation d'origine est intacte.")
        self.go_back()
        raise Stopped("La préparation a échoué ; DevLog fonctionne à nouveau sur l'installation d'origine.")

    def resume(self, status):
        """Find the paths of the recorded operation, and check them against its journal."""
        self.operation = status["operationId"]
        try:
            self.note = json.loads(private_file(self.note_path()))
        except FileNotFoundError:
            raise Stopped(f"Cette bascule n'a pas été préparée ici : {self.note_path()} est introuvable.") from None
        record = journal(self.root)
        digest = lambda path: hashlib.sha256(os.fsencode(path)).hexdigest()
        if (record["operationId"], self.note["operationId"], record["binding"]["targetDestinationSha256"],
                record["binding"]["preparation"]["backupPathSha256"]) != (
                self.operation, self.operation, digest(self.note["destination"]), digest(self.note["backup"])):
            raise Stopped("La fiche de cette bascule ne correspond pas à son journal.")
        self.stages = len(record["stages"])
        return record

    def go_back(self):
        status = self.status()
        if not status.get("blocksNewOperation"):
            raise Stopped("Aucune bascule n'est ouverte ; il n'y a rien à reprendre.")
        if status["boundaryCrossed"]:
            raise Stopped("La nouvelle installation a déjà été ouverte : le retour n'est plus possible.")
        record = self.resume(status)
        self.approved = False

        def confirm(phrase):
            if not re.fullmatch(rf"RECOVER SOURCE {self.operation} {SHA}", phrase):
                raise Stopped("L'outil demande une confirmation inattendue.")
            say("Le retour redémarre l'installation d'origine et abandonne définitivement la nouvelle.")
            if not agreed("Revenir à l'installation d'origine ?"):
                raise Stopped("Vous avez refusé le retour.")
            self.approved = True
            say("Merci. Redémarrage en cours, ne fermez pas le terminal…")
            return phrase

        self.prompts = {CHALLENGE: confirm}
        say("Contrôles avant le retour…")
        code, refused = self.run("return", [
            self.manager, "fresh-cutover", "recover-source", *self.paths(),
            "--expected-release-manifest", (self.root / ".active-release").read_text(encoding="ascii").strip(),
            "--source-volume-identities", json.dumps(record["binding"]["preparation"]["volumeIdentities"]),
            "--confirm-source-recovery"])
        if refused and not self.approved:
            raise Stopped(f"{refused} Rien n'a changé ; DevLog reste arrêté. Vous pouvez relancer « return ».")
        if not self.approved:
            raise Stopped("Les contrôles du retour ont échoué ; rien n'a changé. Si une préparation est encore en "
                          "cours, attendez sa fin, puis relancez « return ».")
        if code or refused or self.status()["state"] != "SOURCE_RECOVERED":
            raise Stopped("Le retour n'est pas confirmé. Lisez le journal avant de relancer « return ».")
        say("DevLog fonctionne à nouveau sur l'installation d'origine.")
        say("La sauvegarde et le dossier de la nouvelle installation, s'ils existent, sont conservés.")

    def transition(self, name, prefix, record, question):
        """Read the exact statement that the command requires, then give it only after a oui."""
        binding = record["binding"]
        command = [self.manager.parent / "historical_migration.py", name, "--target", self.note["destination"],
                   "--operation-id", self.operation, "--fresh-backup", self.note["backup"], "--confirm"]
        asked = subprocess.run([sys.executable, "-I", "-B", *map(str, command), ""], cwd=self.root,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, check=False)
        exact = re.fullmatch(
            "Historical migration blocked: fresh cutover requires exact confirmation: "
            rf"({prefix} operation={self.operation} target={re.escape(binding['targetProject'])} "
            rf"backup={re.escape(binding['backupSetId'])} handoff={SHA})\n", asked.stderr)
        if asked.returncode == 0 or not exact:
            self.show(asked.stderr)
            raise Stopped("L'outil refuse cette étape. Rien n'a changé.")
        if not agreed(question):
            raise Stopped("Vous avez refusé cette étape. Rien n'a changé.")
        self.prompts = {}
        code, _ = self.run(name, [*command, exact[1]])
        return code == 0

    def wait_for_ports(self):
        """The validation login keeps these two ports busy for about a minute after it closes."""
        deadline = time.monotonic() + 150
        for port in (int(urllib.parse.urlsplit(KEYCLOAK_ADDRESS).port), int(self.port)):
            told = False
            while True:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                    with contextlib.suppress(OSError):
                        probe.bind(("127.0.0.1", port))
                        break
                if time.monotonic() > deadline:
                    raise Stopped(f"Le port {port} est occupé par un autre programme. Rien n'a changé.")
                if not told:
                    say(f"Attente de la libération du port {port} (une à deux minutes au plus)…")
                    told = True
                time.sleep(1)

    def activate(self):
        status = self.status()
        if status["state"] not in {"READY_FOR_SEPARATE_CUTOVER", "CUTOVER_AUTHORIZED", "SUCCEEDED"}:
            raise Stopped("Aucune nouvelle installation n'est prête à être ouverte."
                          if not status.get("boundaryCrossed") else
                          "L'ouverture a été interrompue. Ne redémarrez pas l'installation d'origine ; "
                          "lisez le journal.")
        record = self.resume(status)
        recorded = False
        if status["state"] == "SUCCEEDED":
            say("La nouvelle installation est déjà ouverte.")
            binding = json.loads(private_file(Path(self.note["destination"]) / BINDING))
            recorded = binding["operationId"] == self.operation and "source" not in binding
            question = "Compléter l'enregistrement de son ouverture, resté inachevé ?"
        else:
            checked = next(entry["evidence"] for entry in record["stages"] if entry["stage"] == "TARGET_VALIDATED")
            say("Nouvelle installation prête :")
            say(f"  Dossier : {self.note['destination']}")
            say(f"  Sauvegarde : {self.note['backup']}")
            say(f"  Projets : {checked['projectRows']} ; commits importés : {checked['historyRows']}")
            say("  Votre connexion, l'accès autorisé et l'accès refusé y ont été vérifiés.")
            if status["state"] == "READY_FOR_SEPARATE_CUTOVER":
                if not self.transition("authorize-cutover", "CUTOVER-HISTORICAL", record,
                                       "Autoriser la bascule ? Rien ne démarre encore et le retour reste possible."):
                    raise Stopped("L'autorisation n'est pas enregistrée. Lisez le journal.")
                say("Bascule autorisée.")
            self.wait_for_ports()
            question = ("Ouvrir la nouvelle installation ? C'est définitif : ensuite, aucun retour à "
                        "l'installation d'origine n'est possible.")
        released = recorded or self.transition("release-target", "RELEASE-HISTORICAL-TARGET", record, question)
        status = self.status()
        if not released or status["state"] != "SUCCEEDED":
            raise Stopped("L'ouverture n'est pas confirmée. Lisez le journal ; " + (
                "ne redémarrez pas l'installation d'origine." if status["boundaryCrossed"] else
                "l'installation d'origine reste disponible avec « return »."))
        say("Vérification de vos accès à la nouvelle installation.")
        human = Human(self.keycloak, self.note["subject"], self.note["username"])
        human.sign_in("Identifiez-vous sur la nouvelle installation.")
        human.password = None
        if access_codes(self.port, human.access, projects(record["binding"]["targetProject"])) != self.note["access"]:
            raise Stopped("La bascule est faite, mais les accès constatés diffèrent de ceux d'avant.")
        say("Vos accès sont les mêmes qu'avant. La bascule est terminée.")


def baseline_state(root, manager, installation, operation):
    """What Core has really recorded for this operation. Reading it changes nothing."""
    unknown = "L'état enregistré est illisible. Ne relancez rien avant d'avoir compris pourquoi."
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(manager), "fresh-cutover", "prospective-baseline", "reconcile",
         "--root", str(root), "--operation-id", operation],
        cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180, check=False)
    lines = [line for line in result.stdout.splitlines() if re.match(r"Baseline state: |[a-z]+=", line)]
    if result.returncode or not lines or not lines[0].startswith("Baseline state: "):
        raise Stopped(unknown)
    values = dict(line.split("=", 1) for line in lines[1:])
    if (values.get("operation"), values.get("installation")) != (operation, installation):
        raise Stopped(unknown)
    return {**values, "state": lines[0].removeprefix("Baseline state: ")}


def show_baseline(value):
    say(f"  Baseline : {readable(value['baseline'])}")
    say(f"  Enregistrée le : {readable(value['established'])}")
    say(f"  Par le compte : {readable(value['subject'])}")
    say(f"  Opération : {readable(value['operation'])}")
    say(f"  Plan : {readable(value['plan'])}")


def baseline(root, manager, backups, identity, installation, port):
    """Record the permanent starting point of this installation once, then report only what Core confirms."""
    database = runtime_project(root)
    if recorded := read_database(database, "SELECT operation_id FROM prospective_installation_baselines"):
        value = baseline_state(root, manager, installation, recorded[0])
        if len(recorded) != 1 or value["state"] != "ESTABLISHED":
            raise Stopped("La baseline enregistrée n'est pas celle attendue. Rien n'a changé.")
        say("La baseline de cette installation est déjà enregistrée. Rien n'a changé.")
        return show_baseline(value)
    if read_database(database, "SELECT EXISTS (SELECT FROM exceptional_installation_recovery_authorizations "
                               "WHERE state = 'ISSUED' AND expires_at > now())") != ["f"]:
        raise Stopped("Une autorisation précédente est encore valable. Attendez dix minutes, puis recommencez.")
    say("Cette étape enregistre l'état vérifié de l'installation comme point de départ de son historique.")
    say("Elle ne donne aucun droit, ne modifie aucun projet et ne peut être faite qu'une seule fois.")
    say("Votre mot de passe est essayé maintenant, avant tout arrêt ; il sera redemandé une fois, à la fin.")
    keycloak = Keycloak(port)
    username, password, subject, _ = identify(keycloak)
    human = Human(keycloak, subject, username)
    human.password = password
    say("Connexion réussie.")

    operation = str(uuid.uuid4())
    backup = backups / f"{installation}-baseline-{datetime.datetime.now():%Y%m%d-%H%M%S}.age"
    log, approved, plan = backup.with_suffix(".log"), [], None
    say(f"Identifiant de l'opération, à conserver : {operation}")
    say(f"Journal : {log}")
    say("Contrôles de l'installation en cours (une à deux minutes)…")

    def confirm(phrase):
        nonlocal plan
        question = approval("baseline", phrase, installation, operation, subject, None)
        if phrase.startswith("AUTHORIZE "):
            # The command shows this plan just before its question, sometimes on the line of the previous one.
            shown = re.findall(r"Final prospective-baseline plan \(secret-free\):\n(\{\n.*?^\})$",
                               log.read_text(encoding="utf-8"), re.M | re.S)
            value = json.loads(shown[0]) if len(shown) == 1 else {}
            expected = {"installationId": installation, "scope": "PERSONAL", "humanSubject": subject,
                        "operationId": operation, "operationsManifestSha256": manager.parent.name,
                        "releaseManifestSha256": (root / ".active-release").read_text(encoding="ascii").strip(),
                        "finalPlanSha256": phrase.rsplit(" ", 1)[1]}
            if any(value.get(key) != wanted for key, wanted in expected.items()):
                raise Stopped("Le plan affiché ne correspond pas à cette installation.")
            plan = value["finalPlanSha256"]
            say("Les services ont redémarré et la sauvegarde est vérifiée. Le plan désigne bien votre compte, "
                "cette installation et ses versions en service.")
        if not agreed(question):
            raise Stopped("Vous avez refusé cette étape.")
        approved.append(phrase)
        say("Merci. Opération en cours, ne fermez pas le terminal…")
        return phrase

    started = time.monotonic()
    code, refused = run_operation(
        [sys.executable, "-I", "-B", str(manager), "fresh-cutover", "prospective-baseline", "establish",
         "--root", str(root), "--operation-id", operation, "--subject", subject,
         "--backup-output", str(backup), "--recovery-identity", str(identity)], root, log, confirm, human,
        error_terminal=True)
    say(f"Durée : {round(time.monotonic() - started)} s")
    if not approved:
        raise Stopped(f"{refused or 'Les contrôles ont échoué.'} Aucun service n'a été arrêté, rien n'est "
                      "enregistré et il n'y a rien à reprendre.")
    if refused:
        say(str(refused))
    value = baseline_state(root, manager, installation, operation)
    if value["state"] == "ESTABLISHED":
        if (value.get("plan"), value.get("subject")) != (plan, subject):
            raise Stopped("La baseline enregistrée n'est pas celle que vous avez approuvée. Ne relancez rien.")
        say("La baseline est enregistrée.")
        show_baseline(value)
        if code or refused:
            raise Stopped("L'enregistrement est fait, mais la commande ne s'est pas terminée normalement. "
                          "Lisez le journal.")
        return
    if value["state"] == "ISSUED":
        raise Stopped("Rien n'est enregistré. L'autorisation restée inutilisée expire seule en dix minutes. "
                      "Lisez le journal avant de recommencer.")
    if value["state"] in {"NOT_STARTED", "REVOKED"}:
        raise Stopped("Rien n'est enregistré et aucune autorisation ne reste ouverte. "
                      "Lisez le journal avant de recommencer.")
    raise Stopped(f"L'état enregistré est inattendu ({readable(value['state'])}). Ne relancez rien.")


def assist(args):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise Stopped("Lancez cet assistant dans un terminal.")
    root = args.root.resolve(strict=True)
    if args.mode == "desktop":
        installation, _, port, _ = installation_settings(root)
        say(f"Installation : {installation} ({root})")
        return desktop(root, port, args.secret_file, args.check, args.replace_secret)
    backups = args.backups.resolve(strict=True)
    identity = args.recovery_identity
    if identity is not None:
        identity = identity.resolve(strict=True)
        require_private(identity, identity.lstat())  # Checked only; the Operations command reads the key.
    installation, manager, port, agent = installation_settings(root)
    say(f"Installation : {installation}")
    if args.mode in {"prepare", "activate", "return"}:
        cutover = Cutover(root, manager, backups, installation, port)
        return {"prepare": lambda: cutover.prepare(identity, args.destination),
                "activate": cutover.activate, "return": cutover.go_back}[args.mode]()
    if args.mode == "baseline":
        return baseline(root, manager, backups, identity, installation, port)
    mode = {"enroll": "enroll", "grant": "apply"}[args.mode]
    retained = journal(root)["operationId"]
    if not re.fullmatch(UUID, retained):
        raise Stopped("Cette installation n'est pas dans l'état attendu.")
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
    parser.add_argument("mode", choices=("enroll", "grant", "prepare", "activate", "return", "desktop",
                                         "baseline"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--recovery-identity", type=Path)
    parser.add_argument("--backups", type=Path)
    parser.add_argument("--destination", type=Path, help="prepare only: the new installation's unused directory")
    parser.add_argument("--secret-file", type=Path, help="desktop only: the private file of the identity's secret")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true",
                        help="desktop only: review an existing identity, change nothing")
    action.add_argument("--replace-secret", action="store_true",
                        help="desktop only: keep an existing identity and give it a new secret")
    args = parser.parse_args(argv)
    if (args.check or args.replace_secret) and args.mode != "desktop":
        parser.error("--check and --replace-secret are for desktop only")
    if (args.secret_file is None) == (args.mode == "desktop"):
        parser.error("--secret-file is for desktop only")
    if (args.backups is None) != (args.mode == "desktop"):
        parser.error("--backups is for every mode except desktop")
    if (args.recovery_identity is None) != (args.mode in {"activate", "return", "desktop"}):
        parser.error("--recovery-identity is for enroll, grant, prepare and baseline")
    if (args.destination is None) == (args.mode == "prepare"):
        parser.error("--destination is for prepare only")
    try:
        assist(args)
        return 0
    except Stopped as error:
        print(f"Arrêt : {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nArrêt demandé.", file=sys.stderr)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        # The message of such an error may quote its input.
        print(f"Arrêt : erreur inattendue ({type(error).__name__}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
