import base64
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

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
                if url.path.startswith("/admin/realms/devlog/users"):
                    if self.headers["Authorization"] != "Bearer admin":
                        return self.reply(401)
                    if self.command == "PUT":
                        fake.puts.append(json.loads(body))
                        fake.users = [json.loads(body) if u["id"] == url.path.rsplit("/", 1)[1] else u
                                      for u in fake.users]
                        return self.reply(204)
                    if url.path.endswith("/users"):
                        return self.reply(200, fake.users)
                    return self.reply(200, next(u for u in fake.users if u["id"] == url.path.rsplit("/", 1)[1]))
                form = {key: value[0] for key, value in parse_qs(body.decode()).items()}
                if url.path == "/realms/master/protocol/openid-connect/token":
                    fake.tried.append(form["username"])
                    good = (form["username"], form["password"]) == (fake.administrator, "administrator")
                    return self.reply(200 if good else 401, {"access_token": "admin", "refresh_token": "r"})
                if url.path == "/realms/master/protocol/openid-connect/logout":
                    fake.closed += 1
                    return self.reply(204)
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
                    fake.nonce[code] = fake.query["nonce"]
                    fake.logins.append(form["username"])
                    return self.reply(302, Location=f"{fake.query['redirect_uri']}?state={fake.query['state']}"
                                                    f"&code={code}")
                if url.path == "/realms/devlog/protocol/openid-connect/token":
                    return self.reply(200, {"access_token": "access", "id_token": token(
                        iss=assistant.ISSUER, sub=fake.subject, nonce=fake.nonce[form["code"]],
                        email_verified=fake.verified, jti=form["code"])})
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
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        child = ("import sys,time; print('started', flush=True); time.sleep(1.5); print('restarted', flush=True);"
                 "open('finished','w').write('yes')")
        helper = subprocess.Popen([sys.executable, "-B", "-c", (
            f"import sys; sys.path.insert(0, {str(HERE)!r}); import owner_assistant as a; from pathlib import Path;"
            f"d = Path({str(directory)!r}); a.run_operation([sys.executable, '-c', {child!r}], d, d / 'log', None, None)")],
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
        self.assertIn("restarted", (directory / "log").read_text())


class ContractTest(unittest.TestCase):
    def test_every_prompt_of_the_two_operations_is_known(self):
        source = (HERE / "fresh_cutover.py").read_text()
        section = source[source.index('if args.mode == "enroll":'):source.index("\ndef main(")]
        prompts = set(re.findall(r'_personal_owner_proof\(\s*"([^"]+)"', section))
        plan_only = {"Fresh DevLog ID token for beneficiary: ", "Fresh DevLog ID token for enrolled operator: "}
        self.assertEqual(prompts - plan_only,
                         assistant.FIRST_PROOFS | assistant.SECOND_PROOFS | assistant.SINGLE_PROOFS)
        self.assertIn(f'input("{assistant.CONFIRM}")', source)
        self.assertEqual(section.count("_challenge("), 5)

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
