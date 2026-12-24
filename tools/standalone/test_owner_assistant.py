import base64
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

import owner_assistant as assistant

HERE = Path(__file__).resolve().parent
SUBJECT = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
PROJECT = "33333333-3333-4333-8333-333333333333"
OPERATION = "44444444-4444-4444-8444-444444444444"
INSTALLATION = "devlog-aaaaaaaaaaaaaaaa"
PASSWORD = "correct horse"

# The prompts are produced by the genuine functions, on the terminal the assistant provides.
ENROLL = f"""
import sys, time
sys.path.insert(0, {str(HERE)!r})
import fresh_cutover as f
f._challenge("A fresh backup is required.\\nPROTECT-PERSONAL-OPERATOR {INSTALLATION} {OPERATION} {SUBJECT}",
             "PROTECT-PERSONAL-OPERATOR {INSTALLATION} {OPERATION} {SUBJECT}")
print("backup done", flush=True)
f._challenge("Confirm:\\nENROLL PERSONAL OPERATOR {INSTALLATION} {SUBJECT}",
             "ENROLL PERSONAL OPERATOR {INSTALLATION} {SUBJECT}")
one = f._personal_owner_proof("Fresh DevLog ID token for operator proof 1: ")
two = f._personal_owner_proof("Sign in again; fresh ID token for distinct operator proof 2: ")
assert one != two
print("Recorded with", one)
"""


# Stands for the installed command. The prompts, the login link and its callback are the genuine ones.
MANAGER = f"""
import hashlib, json, os, sys
from pathlib import Path
sys.path.insert(0, {str(HERE)!r})
import fresh_cutover as f
root = Path(__file__).resolve().parents[2]
plan = json.loads((root / "plan.json").read_text())
journal = root / ".fresh-cutover.json"
def write(value):
    journal.write_text(json.dumps(value)); journal.chmod(0o600)
def option(name):
    return sys.argv[sys.argv.index(name) + 1]
def stage(record, name, **evidence):
    record["stages"].append(dict(stage=name, evidence=evidence)); write(record)
if sys.argv[2] == "reconcile":
    record = json.loads(journal.read_text())
    names = [entry["stage"] for entry in record["stages"]]
    crossed = "WRITE_BOUNDARY_INTENT" in names
    state = record.get("state") or dict(TARGET_VALIDATED="READY_FOR_SEPARATE_CUTOVER").get(names[-1], names[-1])
    print(json.dumps(dict(state=state, operationId=record["operationId"], boundaryCrossed=crossed,
                          blocksNewOperation=state != "SOURCE_RECOVERED")))
elif sys.argv[2] == "run":
    if plan.get("preflight"):
        sys.exit("Deployment blocked: " + plan["preflight"])
    actions = f.OperatorActions(root, backup_output=Path(option("--backup-output")), identity=None,
                                target_destination=Path(option("--target-destination")))
    one = "1" * 64
    volumes = dict.fromkeys(("postgres-data", "ai-data"), one)
    actions.bound = dict(
        operationId=option("--operation-id"), installationId="{INSTALLATION}", sourceVolumeIdentity=one,
        sourceContainersSha256=one, sourceConfigurationSha256=one, preparation=dict(volumeIdentities=volumes,
        backupPathSha256=f.destination_digest(Path(option("--backup-output")))))
    if plan.get("other"):
        actions.bound["installationId"] = "devlog-bbbbbbbbbbbbbbbb"
    binding = actions.authorization()
    record = dict(operationId=option("--operation-id"), outcome="IN_PROGRESS", stages=[], binding=dict(
        binding, targetProject="dlrestore-1", backupSetId="set"))
    for name in ("SOURCE_FENCED", "SOURCE_BACKUP_VERIFIED", "TARGET_RECONSTRUCTED"):
        stage(record, name)
    try:
        if plan.get("fail"):
            raise f.CutoverBlocked(plan["fail"])
        build = f.build_opener
        def rewritten(*handlers):
            opener = build(*handlers); send = opener.open
            def open_(request, timeout):
                request.full_url = request.full_url.replace("http://127.0.0.1:18084", plan["keycloak"])
                return send(request, timeout=timeout)
            opener.open = open_
            return opener
        f.build_opener = rewritten
        one_, two = "{PROJECT}", "{OPERATION}"
        probe = lambda *a, **k: f.subprocess.CompletedProcess(a, 0, b"200\\n404\\n")
        f.subprocess.run = probe
        f.verify_browser_access(lambda _: ["mine|" + one_ + "|t", "other|" + two + "|f"], "x", plan["port"])
    except BaseException as error:
        record["outcome"] = record["state"] = "FAILED_PRE_BOUNDARY"; write(record)
        sys.exit("Deployment blocked: " + (str(error) or type(error).__name__))
    stage(record, "TARGET_VALIDATED", projectRows=2, historyRows=7)
else:
    record = json.loads(journal.read_text())
    assert json.loads(option("--source-volume-identities")) == record["binding"]["preparation"]["volumeIdentities"]
    if plan.get("busy"):
        sys.exit("Deployment blocked: MaintenanceError")
    phrase = "RECOVER SOURCE " + option("--operation-id") + " " + "2" * 64
    print("Source: x\\nType exactly:\\n" + phrase)
    if input("> ") != phrase:
        sys.exit("Deployment blocked: refused")
    record["state"] = "SOURCE_RECOVERED"; write(record)
"""
TRANSITION = f"""
import json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
journal = root / ".fresh-cutover.json"
plan = json.loads((root / "plan.json").read_text())
record = json.loads(journal.read_text())
release = sys.argv[1] == "release-target"
expected = (("RELEASE-HISTORICAL-TARGET" if release else "CUTOVER-HISTORICAL") + " operation=" + record["operationId"]
            + " target=" + plan.get("target", "dlrestore-1") + " backup=set handoff=" + "3" * 64)
if sys.argv[-1] != expected:
    sys.exit("Historical migration blocked: fresh cutover requires exact confirmation: " + expected)
names = ["WRITE_BOUNDARY_INTENT", "CUTOVER_COMPLETE"] if release else ["CUTOVER_AUTHORIZED"]
record["stages"] += [dict(stage=name, evidence=dict()) for name in names]
if release:
    record["state"] = "FORWARD_RECOVERY_REQUIRED" if plan.get("fail_release") else "SUCCEEDED"
    receipt = dict(operationId=record["operationId"], **(dict(source="x") if plan.get("unfinished") else dict()))
    path = Path(sys.argv[sys.argv.index("--target") + 1]) / ".fresh-cutover-target.json"
    path.parent.mkdir(exist_ok=True); path.write_text(json.dumps(receipt)); path.chmod(0o600)
journal.write_text(json.dumps(record))
if release and (plan.get("fail_release") or plan.get("unfinished")):
    sys.exit("Historical migration blocked: not healthy")
"""

# Stands for the installed baseline command. The questions and the proofs are the genuine ones.
BASELINE = f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(HERE)!r})
import fresh_cutover as f
root = Path(__file__).resolve().parents[2]
plan = json.loads((root / "plan.json").read_text())
option = lambda name: sys.argv[sys.argv.index(name) + 1]
operation, record, digest = option("--operation-id"), root / "core.json", "b" * 64
def core(state, **values):
    record.write_text(json.dumps(dict(state=state, **values)))
if sys.argv[1:4] == ["fresh-cutover", "prospective-baseline", "reconcile"]:
    if plan.get("silent"):
        sys.exit("Deployment blocked: CutoverBlocked")
    value = json.loads(record.read_text()) if record.exists() else dict(state="NOT_STARTED")
    print("Baseline state: " + value.pop("state"))
    print("operation=" + operation + "\\ninstallation=" + plan.get("installation", "{INSTALLATION}"))
    for item in value.items():
        print("=".join(item))
    sys.exit()
assert sys.argv[1:4] == ["fresh-cutover", "prospective-baseline", "establish"]
assert not Path(option("--backup-output")).exists() and Path(option("--recovery-identity")).name == "key"
if not sys.stdin.isatty() or not sys.stderr.isatty():
    sys.exit("Deployment blocked: an interactive terminal is required")
if plan.get("blocked"):
    sys.exit("Deployment blocked: not healthy")
try:
    subject = option("--subject")
    proofs = [f._personal_owner_proof("Fresh DevLog browser ID token for prospective baseline assessment: ")]
    phrase = "PROTECT-PROSPECTIVE-BASELINE {INSTALLATION} " + operation + " " + "a" * 64
    f._challenge("Review:\\n" + phrase, phrase)
    (root / "stopped").touch()
    if plan.get("backup"):
        raise f.CutoverBlocked("backup failed")
    print("Final prospective-baseline plan (secret-free):", flush=True)
    print(json.dumps(dict(dict(installationId="{INSTALLATION}", scope="PERSONAL", humanSubject=subject,
        operationId=operation, operationsManifestSha256="x", releaseManifestSha256="a" * 64,
        finalPlanSha256=digest, historicalLimitations=["one"]), **plan.get("shown", dict())),
        sort_keys=True, indent=2), flush=True)
    phrase = "AUTHORIZE PERSONAL PROSPECTIVE BASELINE {INSTALLATION} " + operation + " " + digest
    f._challenge("Confirm only this exact final baseline plan:\\n" + phrase, phrase)
    proofs.append(f._personal_owner_proof("Fresh DevLog browser ID token for exact final baseline authorization: "))
    core("ISSUED", authorization="{OTHER}", plan=digest)
    proofs.append(f._personal_owner_proof("Fresh DevLog browser ID token for baseline consumption: "))
    assert len(set(proofs)) == 3
    if plan.get("lost"):
        phrase = "REVOKE PERSONAL BASELINE AUTHORIZATION {OTHER} {INSTALLATION} " + subject
        f._challenge("Not committed:\\n" + phrase, phrase)
        f._personal_owner_proof("Fresh DevLog browser ID token for unused baseline authorization revocation: ")
        core("REVOKED", authorization="{OTHER}", plan=digest)
        raise f.CutoverBlocked("revoked")
    core("ESTABLISHED", authorization="{OTHER}", plan=plan.get("recorded", digest), baseline="{PROJECT}",
         subject=subject, established="2026-12-24T00:00:00Z")
    if plan.get("late"):
        raise f.CutoverBlocked("evidence")
    print("Established prospective baseline {PROJECT}")
except f.CutoverBlocked as error:
    sys.exit("Deployment blocked: " + str(error))
"""


def token(**claims):
    encode = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    return f"{encode({'alg': 'none'})}.{encode(claims)}.c2lnbmF0dXJl"


class FakeKeycloak:
    """The few Keycloak answers the assistant relies on."""

    def __init__(self):
        fake = self
        self.logins, self.puts, self.closed, self.nonce = [], [], 0, {}
        self.administrator, self.tried = assistant.ADMINISTRATOR, []
        self.subject, self.verified, self.extra_step = SUBJECT, True, False
        self.users = [self.user(SUBJECT, "human")]
        self.clients, self.lost, self.claims = [], False, {}
        self.roles, self.writes = {"realmMappings": [{"name": "default-roles-devlog"}]}, 0
        self.drift = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def reply(self, status, value=b"", **headers):
                body = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                for name, content in headers.items():
                    self.send_header(name.replace("_", "-"), content)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_all(self):
                url = urlsplit(self.path)
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.headers["Host"] != "devlog.localhost:18084":
                    return self.reply(400)
                fake.writes += self.command != "GET" and url.path.startswith("/admin/")
                if url.path.startswith("/admin/realms/devlog/users"):
                    if self.headers["Authorization"] != "Bearer admin":
                        return self.reply(401)
                    if self.command == "PUT":
                        fake.puts.append(json.loads(body))
                        fake.users = [json.loads(body) if u["id"] == url.path.rsplit("/", 1)[1] else u
                                      for u in fake.users]
                        return self.reply(204)
                    if url.path.endswith("/role-mappings"):
                        return self.reply(200, fake.roles)
                    if url.path.endswith("/users"):
                        return self.reply(200, fake.users)
                    return self.reply(200, next(u for u in fake.users if u["id"] == url.path.rsplit("/", 1)[1]))
                if url.path == f"/admin/realms/devlog/clients/{OTHER}/service-account-user":
                    return self.reply(200, {"id": OTHER})
                if self.command == "PUT" and url.path == f"/admin/realms/devlog/clients/{OTHER}":
                    if fake.lost:
                        return self.reply(500)
                    fake.clients = [{**json.loads(body), **fake.drift}]
                    return self.reply(204)
                if url.path == "/admin/realms/devlog/clients":
                    if self.headers["Authorization"] != "Bearer admin":
                        return self.reply(401)
                    if self.command == "POST":
                        if fake.lost:
                            return self.reply(500)
                        # As observed on Keycloak 26.0.8.
                        client = {"id": OTHER, "redirectUris": [], **json.loads(body)}
                        for mapper in client["protocolMappers"]:
                            mapper["config"]["userinfo.token.claim"] = "false"
                        client["protocolMappers"] += [
                            {"id": note, "name": note, "protocol": "openid-connect",
                             "protocolMapper": "oidc-usersessionmodel-note-mapper",
                             "config": {"user.session.note": note, "claim.name": note, "access.token.claim": "true"}}
                            for note in ("client_id", "clientHost", "clientAddress")]
                        fake.clients.append(client)
                        return self.reply(201)
                    return self.reply(200, fake.clients)
                form = {key: value[0] for key, value in parse_qs(body.decode()).items()}
                if form.get("grant_type") == "client_credentials":
                    if not any((form["client_id"], form["client_secret"]) == (c["clientId"], c["secret"])
                               for c in fake.clients):
                        return self.reply(401)
                    return self.reply(200, {"access_token": token(**{
                        "iss": assistant.ISSUER, "azp": form["client_id"], "aud": "devlog-core", **fake.claims})})
                if url.path == "/realms/master/protocol/openid-connect/token":
                    fake.tried.append(form["username"])
                    good = (form["username"], form["password"]) == (fake.administrator, "administrator")
                    return self.reply(200 if good else 401, {"access_token": "admin", "refresh_token": "r"})
                if url.path == "/realms/master/protocol/openid-connect/logout":
                    fake.closed += 1
                    return self.reply(204)
                if url.path.endswith("/openid-configuration"):
                    return self.reply(200, {"issuer": assistant.ISSUER})
                if url.path.endswith("/openid-connect/auth"):
                    query = {key: value[0] for key, value in parse_qs(url.query).items()}
                    fake.query = query
                    page = ('<form action="http://devlog.localhost:18084/realms/devlog/login-actions/'
                            'authenticate?session=1&amp;tab=2"><input name="password"></form>')
                    return self.reply(200, page.encode(), Set_Cookie="AUTH=1; Path=/; Secure")
                if url.path.endswith("/login-actions/authenticate"):
                    if self.headers["Cookie"] != "AUTH=1" or url.query != "session=1&tab=2":
                        return self.reply(400)
                    if form["password"] != PASSWORD:
                        return self.reply(200, b'<input name="password">')
                    if fake.extra_step:
                        return self.reply(302, Location="http://devlog.localhost:18084/realms/devlog/required")
                    code = f"code{len(fake.logins)}"
                    fake.nonce[code] = fake.query.get("nonce")
                    fake.logins.append(form["username"])
                    return self.reply(302, Location=f"{fake.query['redirect_uri']}?state={fake.query['state']}"
                                                    f"&code={code}")
                if url.path == "/realms/devlog/protocol/openid-connect/token":
                    nonce = fake.nonce[form["code"]]
                    signed = token(iss=assistant.ISSUER, sub=fake.subject, nonce=nonce,
                                   email_verified=fake.verified, jti=form["code"])
                    return self.reply(200, {"access_token": "access" if nonce else signed, "id_token": signed})
                return self.reply(404)

            do_GET = do_POST = do_PUT = handle_all

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    @staticmethod
    def user(identifier, name, **values):
        return {"id": identifier, "username": name, "enabled": True, "email": f"{name}@example.test",
                "emailVerified": False, "firstName": "Kept", "attributes": {"kept": ["yes"]}, **values}


class Case(unittest.TestCase):
    def setUp(self):
        self.fake = FakeKeycloak()
        self.addCleanup(self.fake.server.server_close)
        self.addCleanup(self.fake.server.shutdown)
        self.keycloak = assistant.Keycloak("18092", self.fake.address)
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))

    def answers(self, *values):
        return self.enterContext(mock.patch("builtins.input", side_effect=values))

    def passwords(self, *values):
        return self.enterContext(mock.patch.object(assistant.getpass, "getpass", side_effect=values))


class LoginTest(Case):
    def test_each_login_is_new_and_bound_to_the_chosen_account(self):
        first, access = self.keycloak.login("human", PASSWORD, SUBJECT)
        second, _ = self.keycloak.login("human", PASSWORD, SUBJECT)
        self.assertNotEqual(first, second)
        self.assertEqual((access, self.fake.logins), ("access", ["human", "human"]))
        self.assertEqual((self.fake.query["prompt"], self.fake.query["code_challenge_method"]), ("login", "S256"))

    def test_unusable_logins_are_refused_with_a_reason(self):
        with self.assertRaises(assistant.WrongPassword):
            self.keycloak.login("human", "wrong", SUBJECT)
        with self.assertRaisesRegex(assistant.Stopped, "compte choisi"):
            self.keycloak.login("human", PASSWORD, OTHER)
        self.fake.verified = False
        with self.assertRaisesRegex(assistant.Stopped, "pas vérifié"):
            self.keycloak.login("human", PASSWORD, SUBJECT)
        self.fake.extra_step = True
        with self.assertRaisesRegex(assistant.Stopped, "étape de plus"):
            self.keycloak.login("human", PASSWORD, SUBJECT)


class AccountTest(Case):
    def prepare(self, agent=OTHER):
        return assistant.prepare_account(self.keycloak, "administrator", agent)

    def test_only_the_email_is_changed_and_the_session_is_closed(self):
        self.answers("oui", "oui", "oui")
        self.assertEqual(self.prepare(), (SUBJECT, "human"))
        self.assertEqual(self.fake.puts, [{**FakeKeycloak.user(SUBJECT, "human"), "emailVerified": True}])
        self.assertEqual(self.fake.closed, 1)

    def test_a_missing_email_is_asked(self):
        self.fake.users[0].pop("email")
        self.answers("oui", "me@example.test", "oui")
        self.prepare()
        self.assertEqual(self.fake.puts[0]["email"], "me@example.test")

    def test_a_ready_account_is_left_alone(self):
        self.fake.users[0]["emailVerified"] = True
        self.answers("oui")
        self.prepare()
        self.assertEqual(self.fake.puts, [])

    def test_refusals_change_nothing(self):
        for given in (("non",), ("oui", "oui", "non"), ("oui", "non", "not-an-email")):
            with self.subTest(given=given), mock.patch("builtins.input", side_effect=given), \
                    self.assertRaises(assistant.Stopped):
                self.prepare()
        self.assertEqual((self.fake.puts, self.fake.closed), ([], 3))

    def test_a_migrated_installation_asks_for_its_own_administrator(self):
        self.fake.administrator = "admin"
        self.answers("", "", "oui", "oui", "oui")
        entries = self.passwords("mistyped", "administrator")
        self.assertEqual(self.prepare(), (SUBJECT, "human"))
        self.assertEqual(self.fake.tried, [assistant.ADMINISTRATOR, "admin", "admin"])
        self.assertIn("Keycloak de l'administrateur admin", entries.call_args[0][0])
        self.assertEqual((len(self.fake.puts), self.fake.closed), (1, 1))
        self.assertNotIn("mistyped", self.output.getvalue())

    def test_an_unknown_administrator_stops_after_three_attempts(self):
        self.fake.administrator = "someone"
        self.answers("admin", "admin", "admin")
        self.passwords("administrator", "administrator", "administrator")
        with self.assertRaises(assistant.Stopped):
            self.prepare()
        self.assertEqual((len(self.fake.tried), self.fake.puts), (4, []))

    def test_agents_services_and_disabled_accounts_are_never_offered(self):
        self.fake.users += [FakeKeycloak.user(OTHER, "agent"),
                            FakeKeycloak.user(PROJECT, "service", serviceAccountClientId="x"),
                            FakeKeycloak.user(OPERATION, "old", enabled=False)]
        self.answers("oui", "oui", "oui")
        self.prepare()
        self.assertNotRegex(self.output.getvalue(), "agent|service|old")


class OperationTest(Case):
    def run_enroll(self, source=ENROLL, confirm=None, human=None):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        log = directory / "run.log"
        human = human or assistant.Human(self.keycloak, SUBJECT, "human")

        def approve(phrase):
            question = assistant.approval("enroll", phrase, INSTALLATION, OPERATION, SUBJECT, None)
            if not assistant.agreed(question):
                raise assistant.Stopped("refused")
            return phrase

        result = assistant.run_operation([sys.executable, "-B", "-c", source], directory, log,
                                         confirm or approve, human)
        self.human = human
        return (*result, log)

    def test_the_genuine_prompts_are_answered_without_showing_a_secret(self):
        self.answers("oui", "oui")
        self.passwords(PASSWORD)
        code, refused, log = self.run_enroll()
        self.assertEqual((code, refused), (0, None), log.read_text())
        self.assertEqual(len(self.fake.logins), 2)
        self.assertIsNone(self.human.password)
        shown = self.output.getvalue()
        self.assertIn("backup done", shown)
        self.assertIn("Recorded with <jeton masqué>", shown)
        self.assertNotIn(PASSWORD, shown + log.read_text())
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_a_wrong_password_can_be_corrected(self):
        self.answers("oui", "oui")
        self.passwords("wrong", PASSWORD)
        self.assertEqual(self.run_enroll()[:2], (0, None))

    def test_every_way_to_stop_makes_the_command_stop_by_itself(self):
        cases = {
            "first question": (("non",), ()),
            "second question": (("oui", "non"), ()),
            "interruption": (("oui", KeyboardInterrupt), ()),
            "interrupted password": (("oui", "oui"), (KeyboardInterrupt,)),
            "three wrong passwords": (("oui", "oui"), ("a", "b", "c")),
        }
        for name, (given, passwords) in cases.items():
            with self.subTest(name), mock.patch("builtins.input", side_effect=given), \
                    mock.patch.object(assistant.getpass, "getpass", side_effect=passwords):
                code, refused, log = self.run_enroll()
                self.assertNotEqual(code, 0)
                self.assertIsInstance(refused, assistant.Stopped)
                self.assertIn("was not supplied", log.read_text())
        self.assertEqual(self.fake.logins, [])

    def test_an_unexpected_failure_while_answering_also_stops_the_command(self):
        code, refused, log = self.run_enroll(confirm=mock.Mock(side_effect=ValueError("private detail")))
        self.assertNotEqual(code, 0)
        self.assertNotIn("private detail", str(refused))

    def test_an_unexpected_confirmation_is_never_approved(self):
        self.answers()
        source = ENROLL.replace("PROTECT-PERSONAL-OPERATOR " + INSTALLATION, "DELETE EVERYTHING")
        code, refused, _ = self.run_enroll(source)
        self.assertNotEqual(code, 0)
        self.assertIn("inattendue", str(refused))

    def test_a_running_command_survives_the_loss_of_the_assistant(self):
        for terminal in (False, True):
            with self.subTest(error_terminal=terminal):
                self.lose_the_assistant(terminal)

    def lose_the_assistant(self, terminal):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        child = ("import sys,time; print('started', flush=True); time.sleep(1.5); print('restarted', file=sys.stderr, flush=True);"
                 "open('finished','w').write('yes')")
        helper = subprocess.Popen([sys.executable, "-B", "-c", (
            f"import sys; sys.path.insert(0, {str(HERE)!r}); import owner_assistant as a; from pathlib import Path;"
            f"d = Path({str(directory)!r}); a.run_operation([sys.executable, '-c', {child!r}], d, d / 'log', None, None,"
            f"error_terminal={terminal})")],
            stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while not ((directory / "log").exists() and "started" in (directory / "log").read_text()):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        helper.kill()
        helper.wait()
        while not (directory / "finished").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        while "restarted\n" not in (directory / "log").read_text():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)


class CutoverTest(Case):
    CODES = {"mine": 200, "other": 404}

    def setUp(self):
        super().setUp()
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.backups, self.destination = base / "root", base / "backups", base / "new"
        directory = self.root / "operations" / "x"
        directory.mkdir(parents=True)
        self.backups.mkdir()
        (directory / "deploy.py").write_text(MANAGER)
        (directory / "historical_migration.py").write_text(TRANSITION)
        (self.root / ".active-release").write_text("a" * 64 + "\n")
        self.journal = self.root / ".fresh-cutover.json"
        self.journal.write_text(json.dumps({"operationId": OTHER, "stages": [{"stage": "x"}],
                                            "state": "SOURCE_RECOVERED"}))
        self.journal.chmod(0o600)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.plan()
        self.codes = self.enterContext(mock.patch.object(assistant, "access_codes", return_value=self.CODES))
        rows = [[PROJECT, "mine"], [OPERATION, "other"]]
        self.enterContext(mock.patch.object(assistant, "projects", return_value=rows))
        self.history = self.enterContext(mock.patch.object(assistant, "read_database", return_value=["t"]))
        self.ports = self.enterContext(mock.patch.object(assistant.Cutover, "wait_for_ports"))

    def plan(self, **values):
        (self.root / "plan.json").write_text(json.dumps({"keycloak": self.fake.address, "port": self.port, **values}))

    def cutover(self):
        manager = self.root / "operations/x/deploy.py"
        value = assistant.Cutover(self.root, manager, self.backups, INSTALLATION, self.port)
        value.keycloak.address = self.fake.address
        return value

    def person(self, answers, passwords=()):
        self.asked = mock.Mock(side_effect=answers)
        return mock.patch.multiple(assistant, ask=self.asked, hidden=mock.Mock(side_effect=passwords))

    def prepare(self, *answers, passwords=(PASSWORD,)):
        with self.person(("human", *answers), passwords):
            self.cutover().prepare(self.root / "key", self.destination)

    def state(self):
        value = json.loads(self.journal.read_text())
        return value.get("state") or value["stages"][-1]["stage"]

    def test_preparation_then_opening(self):
        self.prepare("oui")
        shown = self.output.getvalue()
        self.assertEqual(self.state(), "TARGET_VALIDATED")
        for text in ("Services arrêtés", "Sauvegarde vérifiée", "« activate »", str(self.destination)):
            self.assertIn(text, shown)
        self.assertNotRegex(shown, "Type exactly|PREPARE FRESH|openid-connect|state=")
        notes = list(self.backups.glob("*-cutover-*.json"))
        self.assertEqual([path.stat().st_mode & 0o777 for path in notes], [0o600])
        written = "".join(path.read_text() for path in self.backups.iterdir())
        self.assertNotIn(PASSWORD, shown + written)
        self.assertNotRegex(written, assistant.TOKEN)
        self.assertEqual(self.fake.logins, ["human", "human"])

        with self.person(("oui", "oui"), (PASSWORD,)):
            self.cutover().activate()
        self.assertEqual(self.state(), "SUCCEEDED")
        self.assertIn("Projets : 2 ; commits importés : 7", self.output.getvalue())
        self.assertIn("définitif", self.asked.call_args_list[1][0][0])
        self.assertIn("La bascule est terminée", self.output.getvalue())
        with self.person((), (PASSWORD,)):
            self.cutover().activate()  # Asking again only verifies the access.
        for again in (self.cutover().go_back, lambda: self.cutover().prepare(self.root / "key", self.destination)):
            with self.assertRaisesRegex(assistant.Stopped, "n'est plus possible|déjà ouverte"):
                again()

    def test_nothing_stops_without_consent_or_a_provable_check(self):
        before = self.journal.read_bytes()
        cases = {
            "refusal": (("non",), {}, "Aucun service"),
            "failed checks": ((), {"preflight": "insufficient memory"}, "Aucun service"),
            "another installation": ((), {"other": True}, "inattendue"),
        }
        for name, (answers, plan, reason) in cases.items():
            self.plan(**plan)
            with self.subTest(name), self.assertRaisesRegex(assistant.Stopped, reason):
                self.prepare(*answers)
        self.assertIn("insufficient memory", self.output.getvalue())
        for codes in ({"mine": 200}, {"other": 404}, {**self.CODES, "broken": 500}):
            self.codes.return_value = codes
            with self.subTest(codes), self.assertRaisesRegex(assistant.Stopped, "exige un projet"):
                self.prepare()
        self.codes.return_value, self.history.return_value = self.CODES, ["f"]
        with self.assertRaisesRegex(assistant.Stopped, "historique"):
            self.prepare()
        with self.assertRaises(assistant.WrongPassword), \
                self.person(["human"] * 3, ["a", "b", "c"]):
            self.cutover().prepare(self.root / "key", self.destination)
        self.destination.mkdir()
        with self.assertRaisesRegex(assistant.Stopped, "existe déjà"):
            self.cutover().prepare(self.root / "key", self.destination)
        self.assertEqual((self.journal.read_bytes(), list(self.backups.glob("*-cutover-*"))), (before, []))

    def test_a_failure_offers_the_return_at_once(self):
        self.plan(fail="restored role model differs")
        with self.assertRaisesRegex(assistant.Stopped, "fonctionne à nouveau"):
            self.prepare("oui", "oui")
        self.assertEqual(self.state(), "SOURCE_RECOVERED")
        self.assertIn("restored role model differs", self.output.getvalue())

    def test_a_failed_validation_login_stops_the_command_at_once(self):
        started = time.monotonic()
        with mock.patch.object(assistant.Keycloak, "answer_link", side_effect=assistant.Stopped("refusé")), \
                self.assertRaisesRegex(assistant.Stopped, "fonctionne à nouveau"):
            self.prepare("oui", "oui")
        self.assertLess(time.monotonic() - started, 30)
        self.assertIn("KeyboardInterrupt", self.output.getvalue())

    def test_the_return_can_be_declined_then_resumed(self):
        self.prepare("oui")
        self.plan(busy=True)
        with self.assertRaisesRegex(assistant.Stopped, "encore en cours"):
            self.cutover().go_back()
        self.plan()
        with self.person(("non",)), self.assertRaisesRegex(assistant.Stopped, "DevLog reste arrêté"):
            self.cutover().go_back()
        self.assertEqual(self.state(), "TARGET_VALIDATED")
        with self.person(("oui",)):
            self.cutover().go_back()
        self.assertEqual(self.state(), "SOURCE_RECOVERED")
        self.assertEqual(self.output.getvalue().count("Services arrêtés"), 1)
        with self.assertRaisesRegex(assistant.Stopped, "rien à reprendre"):
            self.cutover().go_back()
        with self.assertRaisesRegex(assistant.Stopped, "Aucune nouvelle installation"):
            self.cutover().activate()

    def test_each_opening_step_needs_its_own_consent(self):
        self.prepare("oui")
        with self.person(("non",)), self.assertRaisesRegex(assistant.Stopped, "Rien n'a changé"):
            self.cutover().activate()
        self.assertEqual(self.state(), "TARGET_VALIDATED")
        with self.person(("oui", "non")), self.assertRaisesRegex(assistant.Stopped, "Rien n'a changé"):
            self.cutover().activate()
        self.assertEqual(self.state(), "CUTOVER_AUTHORIZED")
        self.plan(target="dlrestore-2")
        with self.person(()), self.assertRaisesRegex(assistant.Stopped, "refuse cette étape"):
            self.cutover().activate()
        self.plan(fail_release=True)
        with self.person(("oui",)), self.assertRaisesRegex(assistant.Stopped, "ne redémarrez pas"):
            self.cutover().activate()
        with self.assertRaisesRegex(assistant.Stopped, "interrompue"):
            self.cutover().activate()

    def test_an_unfinished_record_of_the_opening_can_be_completed(self):
        self.prepare("oui")
        self.plan(unfinished=True)
        with self.person(("oui", "oui")), self.assertRaisesRegex(assistant.Stopped, "pas confirmée"):
            self.cutover().activate()
        self.plan()
        with self.person(("oui",), (PASSWORD,)):
            self.cutover().activate()
        self.assertIn("resté inachevé", self.asked.call_args[0][0])

    def test_changed_access_is_reported_after_the_opening(self):
        self.prepare("oui")
        self.codes.return_value = {"mine": 200, "other": 200}
        with self.person(("oui", "oui"), (PASSWORD,)), self.assertRaisesRegex(assistant.Stopped, "diffèrent"):
            self.cutover().activate()

    def test_paths_that_do_not_match_the_journal_are_refused(self):
        self.prepare("oui")
        note = next(self.backups.glob("*-cutover-*.json"))
        note.write_text(note.read_text().replace(str(self.destination), str(self.destination) + "2"))
        for step in (self.cutover().activate, self.cutover().go_back):
            with self.assertRaisesRegex(assistant.Stopped, "ne correspond pas"):
                step()
        note.unlink()
        with self.assertRaisesRegex(assistant.Stopped, "introuvable"):
            self.cutover().go_back()

    def test_only_the_expected_login_link_is_followed(self):
        good = {"client_id": "devlog-core", "response_type": "code", "scope": "openid", "prompt": "login",
                "redirect_uri": "http://devlog.localhost:18092/fresh-cluster-validation",
                "code_challenge_method": "S256", "state": "s", "code_challenge": "c"}
        link = assistant.ISSUER + "/protocol/openid-connect/auth?"
        bad = [link.replace("devlog.localhost", "other.localhost") + urlencode(good),
               link + urlencode({**good, "redirect_uri": "http://devlog.localhost:18092/"}),
               link + urlencode({**good, "extra": "1"}), link + urlencode(good) + "&state=t"]
        for value in bad:
            with self.subTest(value), self.assertRaisesRegex(assistant.Stopped, "inattendu"):
                self.keycloak.answer_link(value, "human", PASSWORD)
        self.assertEqual(self.fake.logins, [])


class DesktopTest(Case):
    CODES = {"mine": 200, "other": 404}

    def setUp(self):
        super().setUp()
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.secret = base / "root", base / "private" / "secret"
        (self.root / "secrets").mkdir(parents=True)
        self.secret.parent.mkdir(mode=0o700)
        self.private(self.root / "secrets/keycloak-admin", "administrator\n")
        self.configure("another, " + assistant.DESKTOP)
        (self.root / "maintenance.py").write_text("import sys\nassert sys.argv[1] == 'runtime-project'\nprint('p')\n")
        genuine = assistant.Keycloak
        self.enterContext(mock.patch.object(
            assistant, "Keycloak", side_effect=lambda port: genuine(port, self.fake.address)))
        self.enterContext(mock.patch.object(
            assistant, "projects", side_effect=lambda name: {"p": [[PROJECT, "mine"], [OTHER, "other"]]}[name]))
        self.codes = self.enterContext(mock.patch.object(assistant, "access_codes", return_value=self.CODES))

    @staticmethod
    def private(path, text):
        path.write_text(text)
        path.chmod(0o600)

    def configure(self, actors, allowed="mine"):
        self.private(self.root / ".env", f"KEYCLOAK_MCP_ACTOR_CLIENT_ID={actors}\n"
                                         f"KEYCLOAK_MCP_AGENT_PROJECTS={allowed}\n")

    def run_desktop(self, answer="oui", check=False, replace=False):
        with mock.patch("builtins.input", side_effect=[answer]):
            assistant.desktop(self.root, "18092", self.secret, check, replace)

    def refused(self, reason, answer="oui", check=False, replace=False):
        with self.assertRaisesRegex(assistant.Stopped, reason):
            self.run_desktop(answer, check, replace)

    def test_the_identity_is_created_once_then_only_verified(self):
        self.run_desktop()
        [client] = self.fake.clients
        kept = self.secret.read_text()
        self.assertEqual(client["secret"] + "\n", kept)
        self.assertEqual(self.secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual({key: client[key] for key in assistant.DESKTOP_SETTINGS}, assistant.DESKTOP_SETTINGS)
        self.run_desktop()
        self.assertEqual((self.fake.clients, self.secret.read_text()), ([client], kept))
        self.assertEqual(self.fake.closed, 2)
        self.assertNotIn(kept.strip(), self.output.getvalue())
        self.assertNotIn("eyJ", self.output.getvalue())

    def test_a_run_stopped_before_the_creation_continues_with_the_same_secret(self):
        self.fake.lost = True
        self.refused("code 500")
        kept = self.secret.read_text()
        self.fake.lost = False
        self.run_desktop()
        self.assertEqual(self.fake.clients[0]["secret"] + "\n", kept)

    def test_refusals_change_nothing(self):
        self.refused("refusé", "non")
        self.configure("another")
        self.refused("pas configurée")
        self.configure(assistant.DESKTOP, "mine,other")
        self.refused("un projet refusé")
        self.configure(assistant.DESKTOP)
        self.secret.parent.chmod(0o777)
        self.refused("dossier à vous")
        self.assertEqual((self.fake.clients, self.fake.tried, self.secret.exists()), ([], [], False))

    def test_a_foreign_secret_file_is_never_used_or_replaced(self):
        self.secret.parent.chmod(0o700)
        for text in ("an older secret\n", "", "a" * 64):
            self.private(self.secret, text)
            self.refused("pas été écrit par cet assistant")
            self.assertEqual(self.secret.read_text(), text)
        self.assertEqual((self.fake.clients, self.fake.tried), ([], []))

    def test_an_existing_identity_is_never_changed(self):
        self.run_desktop()
        [client] = self.fake.clients
        kept = self.secret.read_text()
        self.secret.unlink()
        self.refused("son secret n'est pas dans ce fichier")
        self.assertFalse(self.secret.exists())
        self.private(self.secret, "a" * 64 + "\n")
        self.refused("refuse l'identité")
        self.private(self.secret, kept)
        audience, *notes = client["protocolMappers"]
        renamed = {**notes[0], "config": {**notes[0]["config"], "claim.name": "azp"}}
        wider = {**audience, "config": {**audience["config"], "included.custom.audience": "account"}}
        for change in ({"fullScopeAllowed": True}, {"publicClient": True}, {"protocolMappers": notes},
                       {"protocolMappers": [audience, audience]},
                       {"protocolMappers": [audience, renamed]}, {"protocolMappers": [wider, *notes]},
                       {"protocolMappers": [audience, {"protocolMapper": "oidc-hardcoded-claim-mapper"}]}):
            self.fake.clients = [{**client, **change}]
            self.refused("autres réglages")
            self.assertEqual(self.fake.clients, [{**client, **change}])

    def test_unexpected_limits_or_access_are_reported(self):
        for claims in ({"aud": ["devlog-core", "account"]}, {"azp": "another"}, {"iss": "x"},
                       {"realm_access": {"roles": ["admin"]}}):
            self.fake.claims = claims
            self.refused("limites attendues")
        self.fake.claims = {}
        for codes in ({"mine": 200, "other": 200}, {"mine": 404, "other": 404}, {"mine": 0, "other": 0}):
            self.codes.return_value = codes
            self.refused("Ne l'utilisez pas")


    def existing(self, **changes):
        """An identity created by hand in the console, with the secret that Keycloak generated."""
        self.run_desktop()
        [client] = self.fake.clients
        audience, *notes = client["protocolMappers"]
        audience = {**audience, "name": "by hand",
                    "config": {**audience["config"], "introspection.token.claim": "true"}}
        self.fake.clients = [{**client, "name": "", "secret": "A1b2" * 8, "protocolMappers": [audience, *notes],
                              **changes}]
        self.private(self.secret, "A1b2" * 8)
        self.fake.writes = 0
        self.output.truncate(0)

    def test_an_identity_made_by_hand_is_reviewed_without_any_change(self):
        self.existing(redirectUris=["/*"])
        before = json.dumps(self.fake.clients)
        self.run_desktop(check=True)
        shown = self.output.getvalue()
        self.assertIn("peuvent être gardés", shown)
        self.assertIn("Sans effet : adresses de retour", shown)
        self.assertNotIn("A1b2", shown)
        self.assertEqual((json.dumps(self.fake.clients), self.fake.writes, self.secret.read_text()),
                         (before, 0, "A1b2" * 8))

    def test_a_review_names_every_gap_at_once(self):
        self.existing(fullScopeAllowed=True, standardFlowEnabled=True, redirectUris=["/*"])
        self.fake.roles = {"realmMappings": [{"name": "default-roles-devlog"}, {"name": "boss"}],
                           "clientMappings": {"realm-management": {"mappings": [{"name": "manage-users"}]}}}
        self.fake.claims = {"realm_access": {"roles": ["boss"]}}
        self.codes.return_value = {"mine": 200, "other": 200}
        self.refused("pas conforme", check=True)
        shown = self.output.getvalue()
        for text in ("fullScopeAllowed = true", "standardFlowEnabled = true", "boss, realm-management/manage-users",
                     "limites dépassées", "Secret : accepté"):
            self.assertIn(text, shown)
        self.assertNotIn("Sans effet", shown)
        self.assertEqual(self.fake.writes, 0)

    def test_a_review_needs_an_identity_and_a_valid_secret(self):
        self.refused("n'existe pas. Rien", check=True)
        self.private(self.secret, "short")
        self.refused("pas de secret utilisable", check=True)
        self.private(self.secret, "A1b2" * 8)
        self.refused("n'existe pas encore", check=True)
        self.refused("refusé", "non", check=True)
        self.assertEqual((self.fake.clients, self.fake.writes), ([], 0))
        self.secret.unlink()
        self.existing()
        self.private(self.secret, "B1b2" * 8)
        self.refused("pas utilisable telle quelle", check=True)
        self.assertEqual(self.fake.writes, 0)


    def test_only_the_secret_of_a_conforming_identity_is_replaced(self):
        self.existing()
        [before] = self.fake.clients
        self.refused("pas été écrit par cet assistant", replace=True)
        self.secret = self.secret.with_name("new")
        self.refused("refusé", "non", replace=True)
        self.assertEqual((self.fake.clients, self.fake.writes, self.secret.exists()), ([before], 0, False))
        self.fake.lost = True
        self.refused("code 500", replace=True)
        kept = self.secret.read_text()
        self.assertEqual(self.fake.clients, [before])
        self.fake.lost = False
        self.run_desktop(replace=True)
        self.assertEqual(self.fake.clients, [{**before, "secret": kept.strip()}])
        self.assertEqual(self.secret.read_text(), kept)
        self.run_desktop(replace=True)
        self.assertEqual(self.fake.clients, [{**before, "secret": kept.strip()}])
        self.assertNotIn(kept.strip(), self.output.getvalue())

    def test_a_replacement_refuses_other_identities_and_reports_a_drift(self):
        self.refused("n'existe pas encore", replace=True)
        self.assertFalse(self.secret.exists())
        self.existing(fullScopeAllowed=True)
        self.secret = self.secret.with_name("new")
        self.refused("--check", replace=True)
        self.assertEqual((self.fake.writes, self.secret.exists()), (0, False))
        self.fake.clients[0]["fullScopeAllowed"] = False
        self.fake.drift = {"webOrigins": ["*"]}
        self.refused("un autre réglage", replace=True)


class BaselineTest(Case):
    def setUp(self):
        super().setUp()
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.backups = base / "root", base / "backups"
        directory = self.root / "operations" / "x"
        directory.mkdir(parents=True)
        self.backups.mkdir()
        (directory / "deploy.py").write_text(BASELINE)
        (self.root / ".active-release").write_text("a" * 64 + "\n")
        (self.root / "maintenance.py").write_text("import sys\nassert sys.argv[1] == 'runtime-project'\nprint('p')\n")
        self.recorded, self.live = [], "f"
        self.enterContext(mock.patch.object(assistant, "read_database", side_effect=self.rows))
        genuine = assistant.Keycloak
        self.enterContext(mock.patch.object(
            assistant, "Keycloak", side_effect=lambda port: genuine(port, self.fake.address)))
        self.plan()

    def rows(self, project, query):
        self.assertEqual(project, "p")
        return self.recorded if "prospective_installation_baselines" in query else [self.live]

    def plan(self, **values):
        (self.root / "plan.json").write_text(json.dumps(values))
        for name in ("core.json", "stopped"):
            (self.root / name).unlink(missing_ok=True)

    def record(self, *answers, passwords=(PASSWORD, PASSWORD)):
        self.asked, self.typed = mock.Mock(side_effect=("human", *answers)), mock.Mock(side_effect=passwords)
        with mock.patch.multiple(assistant, ask=self.asked, hidden=self.typed), \
                mock.patch.object(assistant.datetime, "datetime", wraps=assistant.datetime.datetime) as clock:
            clock.now.return_value = assistant.datetime.datetime.fromtimestamp(self.next_second())
            assistant.baseline(self.root, self.root / "operations/x/deploy.py", self.backups,
                               self.root / "key", INSTALLATION, "18092")

    def next_second(self):
        """Every run writes to its own file, named after the second."""
        self.second = getattr(self, "second", 1_800_000_000) + 1
        return self.second

    def refused(self, reason, *answers, **values):
        with self.assertRaisesRegex(assistant.Stopped, reason):
            self.record(*answers, **values)

    def stopped(self):
        return (self.root / "stopped").exists()

    def test_the_baseline_is_recorded_with_two_typed_passwords_then_only_read(self):
        self.record("oui", "oui")
        self.assertEqual((self.typed.call_count, len(self.fake.logins)), (2, 4))
        shown = self.output.getvalue()
        self.assertIn("La baseline est enregistrée.", shown)
        self.assertIn(PROJECT, shown)
        [log] = self.backups.glob("*.log")
        self.assertNotIn(PASSWORD, shown + log.read_text())
        self.assertNotIn("eyJ", shown + log.read_text())
        self.recorded = [OPERATION]
        self.record()
        self.assertEqual((self.asked.call_count, self.typed.call_count, len(self.fake.logins)), (0, 0, 4))
        self.assertIn("déjà enregistrée", self.output.getvalue())

    def test_nothing_stops_before_the_first_consent(self):
        self.refused("Aucun service n'a été arrêté", "non")
        self.plan(blocked=True)
        self.refused("Aucun service n'a été arrêté")
        self.live = "t"
        self.refused("dix minutes")
        self.assertEqual(self.asked.call_count, 0)
        self.assertFalse(self.stopped())

    def test_a_refusal_after_the_backup_records_nothing(self):
        for answers, passwords in ((("oui", "non"), (PASSWORD,)),
                                   (("oui", "oui"), (PASSWORD, "a", "b", "c"))):
            with self.subTest(answers):
                self.plan()
                self.refused("Rien n'est enregistré et aucune", *answers, passwords=passwords)
                self.assertTrue(self.stopped())
                self.assertFalse((self.root / "core.json").exists())
        self.plan(backup=True)
        self.refused("Rien n'est enregistré et aucune", "oui")

    def test_a_plan_for_another_state_is_never_offered(self):
        for shown in ({"installationId": "devlog-bbbbbbbbbbbbbbbb"}, {"humanSubject": OTHER}, {"operationId": OTHER},
                      {"operationsManifestSha256": "y"}, {"releaseManifestSha256": "c" * 64},
                      {"finalPlanSha256": "c" * 64}, {"scope": "ORGANIZATION"}):
            with self.subTest(shown):
                self.plan(shown=shown)
                self.refused("Rien n'est enregistré", "oui")
                self.assertEqual(self.asked.call_count, 2)
        self.assertIn("ne correspond pas à cette installation", self.output.getvalue())

    def test_an_unused_authorization_is_explained(self):
        self.plan(lost=True)
        self.refused("aucune autorisation ne reste", "oui", "oui", "oui", passwords=(PASSWORD,) * 3)
        self.plan(lost=True)
        self.refused("expire seule en dix minutes", "oui", "oui", "non")

    def test_only_the_recorded_state_is_reported(self):
        self.plan(late=True)
        self.refused("ne s'est pas terminée normalement", "oui", "oui")
        self.assertIn("La baseline est enregistrée.", self.output.getvalue())
        self.plan(recorded="c" * 64)
        self.refused("pas celle que vous avez approuvée", "oui", "oui")
        self.plan(silent=True)
        self.refused("illisible", "oui", "oui")
        self.plan(installation="devlog-bbbbbbbbbbbbbbbb")
        self.refused("illisible", "oui", "oui")
        self.plan()
        self.recorded = [OPERATION]
        self.refused("pas celle attendue")


class PortTest(Case):
    def test_the_opening_waits_for_a_busy_port(self):
        with socket.socket() as busy, socket.socket() as probe:
            busy.bind(("127.0.0.1", 0))
            probe.bind(("127.0.0.1", 0))
            free = probe.getsockname()[1]
            probe.close()
            cutover = assistant.Cutover(Path("/"), Path("/x"), Path("/"), INSTALLATION, str(free))
            address = f"http://127.0.0.1:{busy.getsockname()[1]}"
            with mock.patch.object(assistant, "KEYCLOAK_ADDRESS", address), \
                    mock.patch.object(assistant.time, "sleep", side_effect=lambda _: busy.close()):
                cutover.wait_for_ports()
        self.assertEqual(self.output.getvalue().count("Attente"), 1)


class ContractTest(unittest.TestCase):
    def test_every_prompt_of_the_cutover_is_known(self):
        source = (HERE / "fresh_cutover.py").read_text()
        access = source[source.index("def verify_browser_access("):source.index("def _validate_record(")]
        test = (HERE / "owner_assistant.py").read_text()
        for prompt in re.findall(r'input\("([^"]+)"\)', access):
            self.assertIn(f'"{prompt}": lambda', test)
        for name in ("def run_source_recovery(", "class OperatorActions:"):
            section = source[source.index(name):]
            self.assertIn('input("> ")', section[:4000])

    def test_every_prompt_of_the_two_operations_is_known(self):
        source = (HERE / "fresh_cutover.py").read_text()
        section = source[source.index('if args.mode == "enroll":'):source.index("\ndef main(")]
        prompts = set(re.findall(r'_personal_owner_proof\(\s*"([^"]+)"', section))
        baseline = source[source.index("def establish_prospective_baseline("):
                          source.index("def _personal_owner_protection_mac(")]
        prompts |= set(re.findall(r'_personal_owner_proof\(\s*"([^"]+)"', baseline))
        prompts.remove("Fresh DevLog browser ID token for baseline revocation: ")  # The revoke mode is not offered.
        plan_only = {"Fresh DevLog ID token for beneficiary: ", "Fresh DevLog ID token for enrolled operator: "}
        self.assertEqual(prompts - plan_only,
                         assistant.FIRST_PROOFS | assistant.SECOND_PROOFS | assistant.SINGLE_PROOFS)
        self.assertIn(f'input("{assistant.CONFIRM}")', source)
        self.assertEqual((section.count("_challenge("), baseline.count("_challenge(")), (5, 5))
        self.assertIn("not sys.stdin.isatty() or not sys.stderr.isatty()", baseline)  # As the stand-in requires.
        self.assertIn('print("Final prospective-baseline plan (secret-free):", flush=True)', baseline)

    def test_grant_confirmations_are_bound_to_the_exact_choice(self):
        def ask(phrase):
            return assistant.approval("apply", phrase, INSTALLATION, OPERATION, SUBJECT, PROJECT)
        ask(f"PROTECT-ADDITIVE-OWNER {INSTALLATION} {OPERATION} {PROJECT}")
        ask(f"AUTHORIZE PERSONAL PROJECT OWNER {INSTALLATION} {PROJECT} {SUBJECT} {'a' * 64}")
        ask(f"REVOKE PERSONAL OWNER AUTHORIZATION {OTHER} {SUBJECT}")
        for phrase in (f"AUTHORIZE PERSONAL PROJECT OWNER {INSTALLATION} {OTHER} {SUBJECT} {'a' * 64}",
                       f"AUTHORIZE PERSONAL PROJECT OWNER {INSTALLATION} {PROJECT} {OTHER} {'a' * 64}",
                       f"ENROLL PERSONAL OPERATOR {INSTALLATION} {SUBJECT}"):
            with self.subTest(phrase), self.assertRaises(assistant.Stopped):
                ask(phrase)

    def test_container_progress_is_left_to_the_log(self):
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            assistant.display(" Container devlog-0-core-1  Stopped\nPlan: Container owner\n Container x  Healthy")
            assistant.display(" Container devlog-0-core-1  Started")
        self.assertEqual(shown.getvalue(), "Plan: Container owner\n")

    def test_displayed_text_cannot_carry_a_token_or_a_terminal_sequence(self):
        self.assertEqual(assistant.readable("a\x1b[2J " + token(sub="x") + "\n"), "a[2J <jeton masqué>\n")

    def test_private_files_must_be_private(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secret"
            path.write_text("x")
            path.chmod(0o644)
            with self.assertRaises(assistant.Stopped):
                assistant.private_file(path)


if __name__ == "__main__":
    unittest.main()
