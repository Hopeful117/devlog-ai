"""Historical credential key: lossless conversion to the target's standard Base64 contract.

The historical AI Engine decodes DEVLOG_CREDENTIAL_ENCRYPTION_KEY with
urlsafe_b64decode. The standalone target contract stores the key as standard
Base64 of 32 bytes. These tests prove the conversion keeps the same decoded key,
rejects every ambiguous or unsupported representation, and that the converted key
is accepted by the real AI Engine credential store and by the runtime pattern.
"""

import base64
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import historical_migration as migration

REPOSITORY = Path(__file__).resolve().parents[2]
CREDENTIAL_STORE = REPOSITORY / "ai-engine" / "app" / "security" / "credential_store.py"
# Bytes whose standard encoding contains both '+' and '/' and whose URL-safe
# encoding contains both '-' and '_', so the translation and the mixed-alphabet
# rejection are both exercised.
RAW = bytes([0xFB, 0xEF, 0xBE] * 5 + [0xFF, 0xFF, 0xFF] * 5 + [0xFF, 0xFF])
STANDARD = base64.b64encode(RAW).decode("ascii")
URLSAFE = base64.urlsafe_b64encode(RAW).decode("ascii")
COMPOSE_SECRET_PATTERN = r"^[A-Za-z0-9+/]{43}=$"  # compose.sh read_secret rule


def _credential_store_module():
    spec = importlib.util.spec_from_file_location("historical_credential_store", CREDENTIAL_STORE)
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves the defining module through sys.modules.
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


class CanonicalConversionTest(unittest.TestCase):
    def test_fixture_exercises_both_alphabets(self):
        self.assertRegex(STANDARD, r"\+")
        self.assertRegex(STANDARD, r"/")
        self.assertRegex(URLSAFE, r"-")
        self.assertRegex(URLSAFE, r"_")
        self.assertEqual(len(STANDARD), 44)

    def test_standard_canonical_key_is_accepted_unchanged(self):
        self.assertEqual(migration.canonical_credential_key(STANDARD), STANDARD.encode("ascii"))
        self.assertTrue(migration.credential_key_representable(STANDARD))

    def test_urlsafe_key_converts_to_the_equal_standard_form(self):
        converted = migration.canonical_credential_key(URLSAFE)
        self.assertEqual(converted, STANDARD.encode("ascii"))
        self.assertEqual(base64.b64decode(converted, validate=True), RAW)
        self.assertEqual(base64.urlsafe_b64decode(URLSAFE.encode("ascii")), RAW)

    def test_converted_and_original_decode_to_identical_key_bytes(self):
        converted = migration.canonical_credential_key(URLSAFE).decode("ascii")
        self.assertEqual(
            base64.b64decode(converted, validate=True),
            base64.urlsafe_b64decode(URLSAFE.encode("ascii")),
        )

    def test_mixed_alphabets_are_rejected_as_ambiguous(self):
        mixed = STANDARD.replace("+", "-", 1)
        self.assertRegex(mixed, r"[-]")
        self.assertRegex(mixed, r"[/]")
        self.assertIsNone(migration.canonical_credential_key(mixed))
        self.assertFalse(migration.credential_key_representable(mixed))

    def test_non_canonical_trailing_bits_are_rejected(self):
        zeros = base64.b64encode(bytes(32)).decode("ascii")  # 'AAAA…A='
        ambiguous = zeros[:42] + "B" + zeros[43:]  # same decoded bytes, non-zero pad bits
        self.assertEqual(base64.b64decode(ambiguous), bytes(32))
        self.assertNotEqual(base64.b64encode(bytes(32)).decode("ascii"), ambiguous)
        self.assertIsNone(migration.canonical_credential_key(ambiguous))

    def test_invalid_encodings_and_lengths_are_rejected(self):
        cases = {
            "no padding": STANDARD[:-1],
            "double padding": STANDARD[:-1] + "==",
            "short": STANDARD[:-2] + "=",
            "long": STANDARD + "A",
            "embedded whitespace": STANDARD[:10] + " " + STANDARD[11:],
            "trailing newline": STANDARD + "\n",
            "non-ascii": STANDARD[:-2] + "é=",
            "illegal character": STANDARD[:-2] + "!=",
            "empty": "",
            "16-byte key": base64.b64encode(bytes(16)).decode("ascii"),
        }
        for name, value in cases.items():
            with self.subTest(case=name):
                self.assertIsNone(migration.canonical_credential_key(value))
                self.assertFalse(migration.credential_key_representable(value))

class TargetMappingTest(unittest.TestCase):
    """reconcile_historical_secrets writes the canonical key the target expects."""

    def _root_and_inspected(self, root, key_text):
        secrets = root / "secrets"
        secrets.mkdir(mode=0o700)
        (root / ".env").write_text(
            "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog\n"
            "KEYCLOAK_ISSUER_ORIGIN=http://devlog.localhost:18084\n"
            "AI_ENGINE_PUBLIC_BASE_URL=\n",
        )
        (root / ".env").chmod(0o600)
        for name in ("devlog-db", "devlog-service-auth", "devlog-credential-encryption"):
            path = secrets / name
            path.write_bytes(b"x" * 32 + b"\n")
            path.chmod(0o600)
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
                 "DEVLOG_CREDENTIAL_ENCRYPTION_KEY=" + key_text,
                 "DEVLOG_SERVICE_AUTH_SECRET=" + "a" * 64],
                 "Labels": {"com.docker.compose.service": "ai-engine"}}},
        ]
        return secrets, inspected

    def test_urlsafe_historical_key_is_installed_as_canonical_standard_secret(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets, inspected = self._root_and_inspected(root, URLSAFE)
            report = migration.reconcile_historical_secrets(root, inspected)
            installed = (secrets / "devlog-credential-encryption").read_bytes()
            self.assertEqual(installed, STANDARD.encode("ascii") + b"\n")
            text = installed[:-1].decode("ascii")
            self.assertRegex(text, COMPOSE_SECRET_PATTERN)
            self.assertEqual(base64.b64decode(text, validate=True), RAW)
            self.assertNotIn(URLSAFE, str(report))
            self.assertNotIn(STANDARD, str(report))

    def test_standard_historical_key_is_installed_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets, inspected = self._root_and_inspected(root, STANDARD)
            migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual(
                (secrets / "devlog-credential-encryption").read_bytes(),
                STANDARD.encode("ascii") + b"\n",
            )

    def test_unconvertible_historical_key_blocks_without_writing_or_disclosing(self):
        bad = STANDARD[:-2] + "!="
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secrets, inspected = self._root_and_inspected(root, bad)
            before = (secrets / "devlog-credential-encryption").read_bytes()
            with self.assertRaises(migration.MigrationBlocked) as context:
                migration.reconcile_historical_secrets(root, inspected)
            self.assertEqual((secrets / "devlog-credential-encryption").read_bytes(), before)
            self.assertNotIn(bad, str(context.exception))
            self.assertNotIn(STANDARD[:20], str(context.exception))


class BackupEvidenceTest(unittest.TestCase):
    def test_recovery_evidence_keeps_the_original_historical_representation(self):
        inspected = [{"Config": {"Labels": {"com.docker.compose.service": "ai-engine"},
                                 "Env": ["DEVLOG_CREDENTIAL_ENCRYPTION_KEY=" + URLSAFE]}}]
        original_text, original_bytes = migration._credential_key_from_inspect(inspected)
        self.assertEqual(original_text, URLSAFE)
        self.assertEqual(original_bytes, RAW)
        self.assertEqual(migration.canonical_credential_key(original_text), STANDARD.encode("ascii"))


@unittest.skipUnless(CREDENTIAL_STORE.exists(), "AI Engine credential store is not present")
class AiEngineCompatibilityTest(unittest.TestCase):
    def setUp(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            self.skipTest("cryptography is required by the AI Engine credential store")
        self.store_module = _credential_store_module()

    def _round_trip(self, write_key, read_key):
        with tempfile.TemporaryDirectory() as temporary:
            path = str(Path(temporary) / "ai-credentials.sqlite3")
            writer = self.store_module.EncryptedCredentialStore(path, write_key)
            writer.put(self.store_module.StoredCredential(
                handle="handle-1", provider="openai", access_token="token-value-123",
                refresh_token=None, access_token_expires_at=None, kind="API_KEY",
            ))
            reader = self.store_module.EncryptedCredentialStore(path, read_key)
            return reader.get("handle-1", "openai").access_token

    def test_historical_urlsafe_key_and_canonical_key_decrypt_each_others_store(self):
        canonical = migration.canonical_credential_key(URLSAFE).decode("ascii")
        self.assertEqual(self._round_trip(URLSAFE, canonical), "token-value-123")
        self.assertEqual(self._round_trip(canonical, URLSAFE), "token-value-123")

    def test_wrong_key_does_not_decrypt(self):
        wrong = base64.b64encode(bytes(32)).decode("ascii")
        with self.assertRaises(Exception):
            self._round_trip(URLSAFE, wrong)


if __name__ == "__main__":
    unittest.main()
