"""Executable producer-consumer contract for installation secrets and ports.

The producer is the generation loop in bootstrap.sh, executed verbatim. The
consumers are compose.sh (read_secret, extracted verbatim), deploy.py and the
historical migration reader. A password-authenticated PostgreSQL check is run
against fake hostname/psql binaries, and port classification is pure.
"""

import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import unittest

import deploy
import historical_migration as migration

HERE = Path(__file__).resolve().parent
HEX_NAMES = ("postgres-bootstrap", "devlog-db", "keycloak-db",
             "keycloak-admin", "devlog-service-auth")
ALL_NAMES = HEX_NAMES + ("devlog-credential-encryption",)


def generate_with_bootstrap(root: Path) -> None:
    source = (HERE / "bootstrap.sh").read_text(encoding="utf-8")
    match = re.search(r"^    for name in postgres-bootstrap .*?^    done$", source,
                      re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError("bootstrap.sh no longer contains the secret generation loop")
    script = 'set -euo pipefail\nroot="$1"\n' + match.group(0) + "\n"
    subprocess.run(["bash", "-c", script, "bootstrap-secrets", str(root)], check=True)


def compose_read_secret() -> str:
    """The read_secret function from compose.sh, extracted verbatim."""
    source = (HERE / "compose.sh").read_text(encoding="utf-8")
    match = re.search(r"^read_secret\(\) \{\n.*?^\}\n", source, re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError("compose.sh no longer defines read_secret")
    return match.group(0)


def compose_consumer(root: Path, name: str, pattern: str) -> bool:
    script = compose_read_secret() + f'\nread_secret "$1" "$2" >/dev/null 2>&1\n'
    result = subprocess.run(["bash", "-c", script, "compose", name, pattern],
                            cwd=root, stdin=subprocess.DEVNULL, check=False)
    return result.returncode == 0


def make_root(temporary: str) -> Path:
    root = Path(temporary) / "install"
    (root / "secrets").mkdir(parents=True, mode=0o700)
    return root


def write_secret(root: Path, name: str, content: bytes) -> None:
    path = root / "secrets" / name
    path.write_bytes(content)
    path.chmod(0o600)


class SecretFileContractTest(unittest.TestCase):
    """Every consumer must agree with bootstrap.sh's representation."""

    def assert_consumers(self, root: Path, name: str, accepted: bool) -> None:
        value_pattern = (r"^[0-9a-f]{64}$" if name in HEX_NAMES
                         else r"^[A-Za-z0-9+/]{43}=$")
        compose_ok = compose_consumer(root, name, value_pattern)
        try:
            migration._read_installation_secret(root, name)
            historical_ok = True
        except migration.MigrationBlocked:
            historical_ok = False
        self.assertEqual(compose_ok, accepted, f"compose.sh on {name}")
        self.assertEqual(historical_ok, accepted, f"historical reader on {name}")

    def test_bootstrap_generated_files_are_accepted_by_every_consumer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = make_root(temporary)
            generate_with_bootstrap(root)
            for name in ALL_NAMES:
                raw = (root / "secrets" / name).read_bytes()
                self.assertEqual(raw[-1:], b"\n", name)
                self.assertEqual(stat.S_IMODE((root / "secrets" / name).stat().st_mode), 0o600)
            deploy.validate_secret_files(root / "secrets")
            for name in ALL_NAMES:
                self.assert_consumers(root, name, accepted=True)

    def test_unterminated_form_is_accepted_by_every_consumer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = make_root(temporary)
            generate_with_bootstrap(root)
            value = (root / "secrets" / "devlog-db").read_bytes().rstrip(b"\n")
            write_secret(root, "devlog-db", value)
            deploy.validate_secret_files(root / "secrets")
            self.assert_consumers(root, "devlog-db", accepted=True)

    def test_extra_terminators_and_carriage_returns_are_rejected_by_every_consumer(self):
        for label, mutate in (
            ("double LF", lambda value: value + b"\n\n"),
            ("CRLF", lambda value: value + b"\r\n"),
        ):
            with self.subTest(label), tempfile.TemporaryDirectory() as temporary:
                root = make_root(temporary)
                generate_with_bootstrap(root)
                value = (root / "secrets" / "devlog-db").read_bytes().rstrip(b"\n")
                write_secret(root, "devlog-db", mutate(value))
                with self.assertRaises(deploy.DeploymentBlocked):
                    deploy.validate_secret_files(root / "secrets")
                self.assert_consumers(root, "devlog-db", accepted=False)


class PasswordAuthenticatedPsqlTest(unittest.TestCase):
    """The superuser path must use a non-loopback, password-authenticated address."""

    def run_script(self, hostname_output: str):
        with tempfile.TemporaryDirectory() as temporary:
            bin_dir = Path(temporary) / "bin"
            bin_dir.mkdir()
            record = Path(temporary) / "psql-args"
            (bin_dir / "hostname").write_text(f"#!/bin/sh\nprintf '%s\\n' '{hostname_output}'\n")
            (bin_dir / "psql").write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + str(record) + "\ncat >/dev/null\n")
            for name in ("hostname", "psql"):
                (bin_dir / name).chmod(0o755)
            env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
            result = subprocess.run(
                ["bash", "-ec", migration._password_psql_script("devlog")],
                input=b"secret-pass\nSELECT 1;\n", env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            )
            args = record.read_text().split() if record.exists() else None
            return result.returncode, args

    def test_loopback_only_address_fails_closed_without_contacting_postgres(self):
        returncode, args = self.run_script("127.0.0.1 ::1")
        self.assertEqual(returncode, 3)
        self.assertIsNone(args)

    def test_non_loopback_address_is_used_with_the_named_role(self):
        returncode, args = self.run_script("172.18.0.2 127.0.0.1")
        self.assertEqual(returncode, 0)
        self.assertEqual(args[args.index("-h") + 1], "172.18.0.2")
        self.assertEqual(args[args.index("-U") + 1], "devlog")
        self.assertNotIn("127.0.0.1", args)


class HostPortClassificationTest(unittest.TestCase):
    def test_source_held_port_is_sequential_reuse_not_a_failure(self):
        result = migration.classify_host_port_overlap(
            {"FRONTEND_PORT": 18083}, source_ports={18083}, listening={18083},
        )
        self.assertEqual(result["result"], "HOST_PORTS_AVAILABLE")
        self.assertEqual(result["entries"][0]["state"], "SEQUENTIAL_SOURCE_REUSE")

    def test_foreign_listener_blocks(self):
        result = migration.classify_host_port_overlap(
            {"FRONTEND_PORT": 18083}, source_ports={18080}, listening={18083},
        )
        self.assertEqual(result["result"], "HOST_PORTS_BLOCKED")
        self.assertEqual(result["entries"][0]["state"], "BLOCKED_LISTENER")

    def test_free_port_is_available(self):
        result = migration.classify_host_port_overlap({"FRONTEND_PORT": 19999}, set(), set())
        self.assertEqual(result["entries"][0]["state"], "FREE")
        self.assertEqual(result["result"], "HOST_PORTS_AVAILABLE")

    def test_listener_inventory_reads_listen_state_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            proc_net = Path(temporary)
            header = "  sl  local_address rem_address   st\n"
            (proc_net / "tcp").write_text(
                header
                + "   0: 0100007F:4800 00000000:0000 0A 0 0\n"  # 127.0.0.1:18432 LISTEN
                + "   1: 00000000:4AFA 00000000:0000 01 0 0\n",  # established/other state
            )
            (proc_net / "tcp6").write_text(header)
            ports = migration.listening_tcp_ports(proc_net)
            self.assertIn(0x4800, ports)
            self.assertNotIn(0x4AFA, ports)

    def test_target_ports_come_from_compose_and_env(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "compose.yaml").write_text(
                'ports:\n      - "127.0.0.1:${FRONTEND_PORT}:8080"\n')
            self.assertEqual(
                migration.target_published_ports(root, {"FRONTEND_PORT": "18083"}),
                {"FRONTEND_PORT": 18083},
            )
            with self.assertRaises(migration.MigrationBlocked):
                migration.target_published_ports(root, {})


class HistoricalPasswordCompatibilityTest(unittest.TestCase):
    """A short historical password is a supported input: it is rotated, not installed."""

    def test_short_historical_database_password_is_not_rejected_by_reconcile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets = root / "secrets"
            secrets.mkdir(mode=0o700)
            (root / ".env").write_text(
                "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog\n"
                "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084\n"
                "AI_ENGINE_PUBLIC_BASE_URL=\n",
            )
            (root / ".env").chmod(0o600)
            for name in ("devlog-db", "devlog-service-auth", "devlog-credential-encryption"):
                write_secret(root, name, b"x" * 32)
            inspected = [
                {"Id": "a" * 64, "Name": "/devlog-backend", "Image": "sha256:" + "1" * 64,
                 "Config": {"Image": "example/backend:local", "Env": [
                     "DB_USERNAME=devlog", "DB_PASSWORD=abc123",
                     "DEVLOG_SERVICE_AUTH_SECRET=" + "a" * 64,
                     "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog",
                     "AI_ENGINE_PUBLIC_BASE_URL="],
                     "Labels": {"com.docker.compose.service": "backend"}}},
                {"Id": "b" * 64, "Name": "/devlog-ai-engine", "Image": "sha256:" + "2" * 64,
                 "Config": {"Image": "example/ai:local", "Env": [
                     "DEVLOG_CREDENTIAL_ENCRYPTION_KEY=" + "A" * 43 + "=",
                     "DEVLOG_SERVICE_AUTH_SECRET=" + "a" * 64],
                     "Labels": {"com.docker.compose.service": "ai-engine"}}},
            ]
            report = migration.reconcile_historical_secrets(root, inspected)
            self.assertIsInstance(report, dict)
            self.assertNotIn("abc123", str(report))
            self.assertRegex((secrets / "devlog-db").read_bytes().decode("ascii"),
                             r"^[0-9a-f]{64}\n$")
