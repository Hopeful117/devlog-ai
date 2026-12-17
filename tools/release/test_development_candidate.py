import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development_candidate as candidate  # noqa: E402


SHA = "1" * 40
WORKFLOW_SHA = "2" * 40
PAYLOAD = "3" * 64


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def manifest():
    return {
        "schemaVersion": 1,
        "channel": "DEVELOPMENT",
        "source": {"repository": candidate.REPOSITORY, "revision": SHA, "ref": "refs/heads/main"},
        "build": {"workflow": candidate.WORKFLOW, "workflowSha": WORKFLOW_SHA,
                  "runId": "123", "runAttempt": 1},
        "validation": {"workflow": candidate.WORKFLOW, "runId": "123", "runAttempt": 1,
                       "subjectRevision": SHA, "result": "SUCCESS"},
        "payload": {"reference": f"ghcr.io/hopeful117/devlog-ai-development-candidates@sha256:{PAYLOAD}",
                    "digest": f"sha256:{PAYLOAD}"},
        "artifacts": {
            name: {
                "sourceRevision": SHA,
                "digest": f"sha256:{PAYLOAD}",
                **({"reference": f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{PAYLOAD}"}
                   if name in candidate.COMPONENTS[:3] else {}),
            }
            for name in candidate.COMPONENTS
        },
        "compatibility": {"predecessorManifestSha256": f"sha256:{'4' * 64}",
                          "evidenceSha256": f"sha256:{PAYLOAD}"},
    }


class CandidateManifestTest(unittest.TestCase):
    def test_accepts_canonical_complete_manifest_and_content_identity(self):
        value = manifest()
        raw = candidate.canonical_bytes(value)
        candidate.validate_manifest(value)
        self.assertEqual(candidate.manifest_identity(raw), digest(raw))

    def test_refuses_wrong_channel(self):
        value = manifest()
        value["channel"] = "STABLE"
        with self.assertRaisesRegex(candidate.CandidateError, "Development"):
            candidate.validate_manifest(value)

    def test_refuses_source_or_validation_revision_mismatch(self):
        value = manifest()
        value["validation"]["subjectRevision"] = "9" * 40
        with self.assertRaisesRegex(candidate.CandidateError, "validation"):
            candidate.validate_manifest(value)

    def test_refuses_missing_or_duplicate_components(self):
        value = manifest()
        value["artifacts"].pop("frontend")
        with self.assertRaisesRegex(candidate.CandidateError, "inventory"):
            candidate.validate_manifest(value)

    def test_refuses_mutable_or_unapproved_payload_reference(self):
        value = manifest()
        value["payload"]["reference"] = "ghcr.io/hopeful117/devlog-ai-development-candidates:latest"
        with self.assertRaisesRegex(candidate.CandidateError, "immutable"):
            candidate.validate_manifest(value)

    def test_refuses_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate-manifest.json"
            path.write_text('{"schemaVersion":1,"schemaVersion":1}')
            with self.assertRaisesRegex(candidate.CandidateError, "duplicate"):
                candidate.read_manifest(path)

    def test_builds_candidate_envelope_from_immutable_subject_digests(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in candidate.COMPONENTS[:3]:
                (directory / f"{name}.digest").write_text(f"sha256:{PAYLOAD}\n")
            for name in candidate.COMPONENTS[3:]:
                (directory / f"{name}.artifact").write_bytes(name.encode())
            value = candidate.create_manifest(
                directory, source_sha=SHA, workflow_sha=WORKFLOW_SHA, run_id="123",
                payload_digest=f"sha256:{'6' * 64}",
                predecessor_digest=f"sha256:{'4' * 64}",
            )
            self.assertEqual(value["channel"], "DEVELOPMENT")
            self.assertEqual(value["source"]["revision"], SHA)
            self.assertEqual(value["artifacts"]["core"]["reference"].split("@")[1],
                             value["artifacts"]["core"]["digest"])

    def test_refuses_missing_subjects_when_creating_candidate_envelope(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(candidate.CandidateError, "image digest"):
                candidate.create_manifest(
                    Path(temporary), source_sha=SHA, workflow_sha=WORKFLOW_SHA, run_id="123",
                    payload_digest=f"sha256:{'6' * 64}",
                    predecessor_digest=f"sha256:{'4' * 64}",
                )

    def test_refuses_noncanonical_manifest_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate-manifest.json"
            path.write_text(json.dumps(manifest()))
            with self.assertRaisesRegex(candidate.CandidateError, "canonical"):
                candidate.verify_candidate(Path(temporary), verifier=lambda *_: [])


class AttestationPolicyTest(unittest.TestCase):
    def test_requires_exact_subject_after_successful_gh_verification(self):
        value = manifest()
        identity = candidate.manifest_identity(candidate.canonical_bytes(value))
        good = [{"verificationResult": {"statement": {
            "predicateType": candidate.PREDICATE,
            "subject": [{"name": "candidate-manifest.json",
                         "digest": {"sha256": identity.split(":", 1)[1]}}],
        }}}]

        def runner(command, **_kwargs):
            self.assertIn("--repo", command)
            self.assertIn(candidate.REPOSITORY, command)
            self.assertIn("--source-ref", command)
            self.assertIn("refs/heads/main", command)
            self.assertIn("--source-digest", command)
            self.assertIn(SHA, command)
            self.assertIn("--signer-workflow", command)
            self.assertIn(f"{candidate.REPOSITORY}/{candidate.WORKFLOW}", command)
            return type("Result", (), {"returncode": 0, "stdout": json.dumps(good)})()

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate-manifest.json"
            path.write_bytes(candidate.canonical_bytes(value))
            self.assertTrue(candidate.verify_attestation(path, value, identity, runner=runner))

    def test_successful_cli_exit_without_required_subject_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate-manifest.json"
            path.write_text("{}")
            runner = lambda *_args, **_kwargs: type(
                "Result", (), {"returncode": 0, "stdout": "[]"},
            )()
            with self.assertRaisesRegex(candidate.CandidateError, "exact required subject"):
                candidate.verify_attestation(path, manifest(), f"sha256:{'6' * 64}", runner=runner)

    def test_failed_or_malformed_cli_result_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate-manifest.json"
            path.write_text("{}")
            for result in (
                type("Result", (), {"returncode": 1, "stdout": ""})(),
                type("Result", (), {"returncode": 0, "stdout": "not-json"})(),
            ):
                with self.subTest(result=result.returncode):
                    with self.assertRaises(candidate.CandidateError):
                        candidate.verify_attestation(
                            path, manifest(), f"sha256:{'6' * 64}",
                            runner=lambda *_args, _result=result, **_kwargs: _result,
                        )


class CandidatePublicationPreflightTest(unittest.TestCase):
    def test_requires_preprovisioned_public_repository_packages_and_unused_run_tags(self):
        seen = []

        def runner(command, **_kwargs):
            seen.append(command)
            if "versions?" in command[-1]:
                body = "[[]]"
            else:
                name = command[-1].rsplit("/", 1)[-1]
                body = json.dumps({
                    "package_type": "container", "name": name, "visibility": "public",
                    "owner": {"login": "Hopeful117"},
                    "repository": {"full_name": candidate.REPOSITORY},
                })
            return type("Result", (), {"returncode": 0, "stdout": body})()

        candidate.check_public_destinations("run-123-1", runner=runner)
        self.assertEqual(len(seen), 10)

    def test_refuses_missing_package_instead_of_creating_private_destination(self):
        def runner(command, **_kwargs):
            return type("Result", (), {
                "returncode": 1, "stdout": "",
                "stderr": "gh: Package not found. (HTTP 404)",
            })()

        with self.assertRaisesRegex(candidate.CandidateError, "must be provisioned first"):
            candidate.check_public_destinations("run-123-1", runner=runner)

    def test_refuses_a_private_or_unlinked_candidate_package(self):
        def runner(command, **_kwargs):
            if "versions?" in command[-1]:
                return type("Result", (), {"returncode": 0, "stdout": "[[]]"})()
            name = command[-1].rsplit("/", 1)[-1]
            body = json.dumps({
                "package_type": "container", "name": name, "visibility": "private",
                "owner": {"login": "Hopeful117"},
                "repository": {"full_name": candidate.REPOSITORY},
            })
            return type("Result", (), {"returncode": 0, "stdout": body})()

        with self.assertRaisesRegex(candidate.CandidateError, "public repository destination"):
            candidate.check_public_destinations("run-123-1", runner=runner)

    def test_refuses_existing_candidate_run_tag(self):
        def runner(command, **_kwargs):
            if "versions?" in command[-1]:
                body = json.dumps([[{"metadata": {"container": {"tags": ["run-123-1"]}}}]])
            else:
                name = command[-1].rsplit("/", 1)[-1]
                body = json.dumps({
                    "package_type": "container", "name": name, "visibility": "public",
                    "owner": {"login": "Hopeful117"},
                    "repository": {"full_name": candidate.REPOSITORY},
                })
            return type("Result", (), {"returncode": 0, "stdout": body})()

        with self.assertRaisesRegex(candidate.CandidateError, "run tag already exists"):
            candidate.check_public_destinations("run-123-1", runner=runner)


class DevelopmentStoreTest(unittest.TestCase):
    def test_push_uses_flat_payload_names_for_acquisition(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = Path(directory)
            for name in candidate.PAYLOAD_FILES:
                (payload / name).touch()

            def runner(command, **kwargs):
                if command[1] == "push":
                    self.assertEqual(kwargs["cwd"], payload)
                    self.assertEqual(tuple(arg.split(":")[0] for arg in command[5:]), candidate.PAYLOAD_FILES)
                return type("Result", (), {"returncode": 0, "stdout": "sha256:" + PAYLOAD})()

            candidate.push_payload(payload, "run-123-1", runner=runner)

    def test_stores_verified_candidate_in_separate_namespace_atomically(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate_dir = Path(temporary) / "incoming"
            candidate_dir.mkdir()
            artifacts = {name: b"artifact-" + name.encode() for name in candidate.COMPONENTS}
            value = manifest()
            for name, raw in artifacts.items():
                value["artifacts"][name]["digest"] = digest(raw)
                if name in candidate.COMPONENTS[:3]:
                    value["artifacts"][name]["reference"] = (
                        f"ghcr.io/hopeful117/devlog-ai-development-{name}@{digest(raw)}"
                    )
                else:
                    (candidate_dir / f"{name}.artifact").write_bytes(raw)
            value["compatibility"]["evidenceSha256"] = value["artifacts"]["compatibilityReport"]["digest"]
            (candidate_dir / "candidate-manifest.json").write_bytes(candidate.canonical_bytes(value))
            store = Path(temporary) / "cache"
            def verify(path, _manifest, _digest):
                return [str(path)] if isinstance(path, str) else [path.name]

            with patch.object(candidate, "_validate_embedded_release"):
                identity = candidate.store_candidate(candidate_dir, store, verifier=verify)
            self.assertTrue((store / "development" / "candidates" / identity.split(":")[1]).is_dir())
            proof = store / "development" / "candidates" / identity[7:] / "verification-evidence.json"
            rows = json.loads(proof.read_bytes())["attestations"]
            for row in rows[1:]:
                subject = row["subject"]
                item = value["payload"] if subject == "payload" else value["artifacts"][subject]
                self.assertEqual(row["verificationResult"], ["oci://" + item["reference"]])
            self.assertFalse((store / "official-artifacts").exists())

    def test_rejects_symlink_before_persistence(self):
        with tempfile.TemporaryDirectory() as temporary:
            incoming = Path(temporary) / "incoming"
            incoming.mkdir()
            (incoming / "candidate-manifest.json").write_bytes(candidate.canonical_bytes(manifest()))
            (incoming / "core.artifact").symlink_to("/etc/passwd")
            with self.assertRaises(candidate.CandidateError):
                candidate.store_candidate(incoming, Path(temporary) / "cache",
                                          verifier=lambda *_args: [])

    def test_acquires_only_from_the_digest_derived_tag_and_stores_verified_bytes(self):
        payload_files = {
            filename: b"synthetic " + filename.encode()
            for filename in candidate.PAYLOAD_FILES
        }
        value = manifest()
        for name, filename in zip(candidate.COMPONENTS[3:], candidate.PAYLOAD_FILES):
            value["artifacts"][name]["digest"] = digest(payload_files[filename])
        value["compatibility"]["evidenceSha256"] = value["artifacts"]["compatibilityReport"]["digest"]
        payload_ref_digest = f"sha256:{'6' * 64}"
        value["payload"] = {
            "reference": f"{candidate.CANDIDATE_PACKAGE}@{payload_ref_digest}",
            "digest": payload_ref_digest,
        }
        raw = candidate.canonical_bytes(value)
        identity = candidate.manifest_identity(raw)

        def runner(command, **_kwargs):
            if command[1] == "resolve":
                self.assertEqual(
                    command[2],
                    f"{candidate.MANIFEST_PACKAGE}:sha-{identity.split(':', 1)[1]}",
                )
                return type("Result", (), {"returncode": 0, "stdout": f"sha256:{'7' * 64}\n"})()
            output = Path(command[command.index("--output") + 1])
            if command[-1].startswith(candidate.MANIFEST_PACKAGE + "@"):
                (output / "candidate-manifest.json").write_bytes(raw)
            else:
                for filename, contents in payload_files.items():
                    (output / filename).write_bytes(contents)
            return type("Result", (), {"returncode": 0, "stdout": ""})()

        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(candidate, "_validate_embedded_release"):
            result = candidate.acquire_candidate(
                identity, Path(temporary) / "store", runner=runner,
                verifier=lambda *_args: [],
            )
            self.assertEqual(result, identity)
            stored = Path(temporary) / "store" / "development" / "candidates" / identity.split(":")[1]
            self.assertTrue((stored / "verification-evidence.json").is_file())
            self.assertEqual((stored / "candidate-manifest.json").read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
