"""Separate Development candidate identity, verification and durable cache policy.

This module intentionally does not import the Stable release verifier or cache.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import threading
import time


REPOSITORY = "Hopeful117/devlog-ai"
WORKFLOW = ".github/workflows/development-candidate.yml"
PREDICATE = "https://slsa.dev/provenance/v1"
COMPONENTS = ("core", "ai-engine", "frontend", "mcp", "standalone",
              "deploymentManager", "compatibilityReport", "releaseManifest")
SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_EVIDENCE_BYTES = 8 * 1024 * 1024
MAX_ARTIFACT_BYTES = 2 * 1024**3
PAYLOAD_FILES = tuple(f"{name}.artifact" for name in COMPONENTS[3:])
MANIFEST_PACKAGE = "ghcr.io/hopeful117/devlog-ai-development-manifests"
CANDIDATE_PACKAGE = "ghcr.io/hopeful117/devlog-ai-development-candidates"
PAYLOAD_TYPE = "application/vnd.devlog.development-candidate.payload.v1"
MANIFEST_TYPE = "application/vnd.devlog.development-candidate.manifest.v1+json"


class CandidateError(ValueError):
    """A fixed, safe diagnostic for an invalid Development candidate."""


# Signature checks shared by the installation tools (Story 0317). gh exits with 1 for a refusal and for a
# network failure alike, so the class comes from its message. The class decides only whether the identical
# check runs again and what the operator reads. It never accepts anything: only a successful gh check,
# followed by the caller's own checks on its result, does.
PASSING, RATE_LIMITED, SETUP, REFUSED, UNKNOWN = "passing", "rate-limited", "setup", "refused", "unknown"
SIGNATURE_CLASSES = (
    (UNKNOWN, re.compile(r"x509:|failed to verify certificate: ", re.IGNORECASE)),
    (RATE_LIMITED, re.compile(r"rate limit|HTTP 429", re.IGNORECASE)),
    (SETUP, re.compile(r"gh auth login|HTTP 401|Bad credentials", re.IGNORECASE)),
    (REFUSED, re.compile(
        r"verifying with issuer|no attestations found|no matching (?:attestations|predicate)|HTTP 404|"
        r"failed to verify (?:signature|log inclusion|timestamps|signed|leaf|certificate identity)|"
        r"expected \w+ to be|error getting bundle version|unsupported media type", re.IGNORECASE)),
    (PASSING, re.compile(
        r"no valid Sigstore verifiers could be initialized|HTTP 5\d\d|Bad Gateway|Service Unavailable|"
        r"Gateway Time-?out|timed? ?out|deadline exceeded|connection (?:reset|refused)|broken pipe|"
        r"no such host|server misbehaving|failure in name resolution|network is unreachable|"
        r"no route to host|unexpected EOF|error connecting to", re.IGNORECASE)),
)
SIGNATURE_EXPLANATIONS = {
    PASSING: "GitHub or the Sigstore trust servers could not be reached; check the network and run the command again",
    RATE_LIMITED: "the GitHub request limit is reached; wait before running the command again",
    SETUP: "GitHub CLI is missing or not signed in; repair it, then run the command again",
    REFUSED: "the signature is missing, invalid, or not from the expected build; do not use this material",
    UNKNOWN: "GitHub CLI failed for an unrecognised reason; run gh attestation verify by hand to see it",
}
# Set by an installation command for itself and the tools it starts: the seconds left for retries. Without it,
# each check runs once and nothing is reused, which is how publication workflows and their gates run.
SIGNATURE_SESSION = "DEVLOG_SIGNATURE_RETRY_SECONDS"
SIGNATURE_RETRY_SECONDS = 60.0
SIGNATURE_RETRY_DELAYS = (2.0, 5.0)
SIGNATURE_PARALLEL = 6
SIGNATURE_REPORT = "Signature check: "  # release.py reports through this line to the manager that started it


class SignatureFailure(Exception):
    """A signature check that did not succeed. Its text is fixed and never holds gh output or arguments."""

    def __init__(self, subject: str, category: str, attempts: int, *, not_found: bool = False):
        self.category = category
        self.attempts = attempts
        self.not_found = not_found  # GitHub answered that it holds nothing for this subject
        count = f"{attempts} attempt" + ("s" if attempts > 1 else "")
        self.signature_explanation = f"signature of {subject[-80:]}, {count}: {SIGNATURE_EXPLANATIONS[category]}"
        super().__init__(self.signature_explanation)


def explain_signature_failure(error: BaseException | None) -> str:
    """The explanation of the signature failure behind an error, or an empty string."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        explanation = getattr(error, "signature_explanation", None)
        if isinstance(explanation, str):
            return explanation
        error = error.__cause__ or error.__context__
    return ""


def classify_signature_failure(returncode: int, output: str) -> str:
    if returncode == 4:  # gh reserves this code for missing authentication
        return SETUP
    return next((name for name, pattern in SIGNATURE_CLASSES if pattern.search(output)), UNKNOWN)


class SignatureChecks:
    """Run gh signature checks for one installation command."""

    def __init__(self):
        self.guard = threading.Lock()
        self.entries = {}

    @staticmethod
    def begin() -> None:
        os.environ[SIGNATURE_SESSION] = str(SIGNATURE_RETRY_SECONDS)

    @staticmethod
    def active() -> bool:
        return SIGNATURE_SESSION in os.environ

    def forget(self) -> None:
        """Make every later check genuine again."""
        with self.guard:
            self.entries = {}

    def _budget(self, spent: float = 0.0) -> float:
        with self.guard:
            try:
                left = min(float(os.environ[SIGNATURE_SESSION]), SIGNATURE_RETRY_SECONDS)
            except (KeyError, ValueError):
                return 0.0
            left = max(left - spent, 0.0) if left == left else 0.0
            os.environ[SIGNATURE_SESSION] = str(left)
            return left

    @staticmethod
    def _identity(command: list) -> tuple | None:
        """The arguments, with the content of each file in place of its path. None when it cannot be pinned."""
        parts = []
        for value in command:
            if value.startswith("oci://") and "@sha256:" not in value:
                return None
            path = Path(value)
            parts.append(("content", sha256_file(path)) if path.is_file() else ("text", value))
        return tuple(parts)

    def run(self, command: list, subject: str, *, runner=None, timeout: float = 180) -> str:
        """The JSON output of a successful check. Anything else raises SignatureFailure."""
        runner = runner or subprocess.run
        key = self._identity(command) if self.active() else None
        if key is None:
            return self._attempts(command, subject, runner, timeout)
        with self.guard:
            entry = self.entries.setdefault(key, {"lock": threading.Lock()})
        with entry["lock"]:
            if "output" not in entry:
                output = self._attempts(command, subject, runner, timeout)
                if self._identity(command) != key:
                    return output  # a file changed meanwhile: the caller decides, nothing is kept
                entry["output"] = output
            return entry["output"]

    def _attempts(self, command, subject, runner, timeout) -> str:
        attempt = 1
        while True:
            started = time.monotonic()
            output = ""
            try:
                completed = runner(command, stdin=subprocess.DEVNULL, capture_output=True,
                                   text=True, timeout=timeout, check=False)
            except subprocess.TimeoutExpired as error:
                category, cause = PASSING, error
            except (OSError, subprocess.SubprocessError) as error:
                category, cause = SETUP, error
            else:
                if completed.returncode == 0:
                    if attempt > 1:
                        self._budget(time.monotonic() - started)
                    return completed.stdout
                output = getattr(completed, "stderr", "") or ""
                category, cause = classify_signature_failure(completed.returncode, output), None
            left = self._budget(time.monotonic() - started if attempt > 1 else 0.0)
            delay = SIGNATURE_RETRY_DELAYS[attempt - 1] if attempt <= len(SIGNATURE_RETRY_DELAYS) else None
            if category != PASSING or delay is None or left <= delay:
                raise SignatureFailure(subject, category, attempt, not_found="(HTTP 404)" in output) from cause
            self._budget(delay)
            time.sleep(delay)
            timeout = min(timeout, max(left - delay, 1.0))
            attempt += 1

    def each(self, check, subjects: list) -> list:
        """check(*subject) for every subject, in order. In parallel within an installation command."""
        if not self.active() or len(subjects) < 2:
            return [check(*subject) for subject in subjects]
        with ThreadPoolExecutor(max_workers=SIGNATURE_PARALLEL) as pool:
            return list(pool.map(lambda subject: check(*subject), subjects))


signature_checks = SignatureChecks()


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CandidateError("candidate manifest contains duplicate JSON keys")
        result[key] = value
    return result


def _read_json_bytes(raw: bytes, label: str) -> dict:
    try:
        value = json.loads(raw, object_pairs_hook=_unique_pairs)
    except CandidateError:
        raise
    except (UnicodeDecodeError, ValueError) as error:
        raise CandidateError(f"{label} is malformed") from error
    if type(value) is not dict:
        raise CandidateError(f"{label} has an unsupported shape")
    return value


def canonical_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=True, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def manifest_identity(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def read_manifest(path: Path) -> tuple[dict, bytes]:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
        raise CandidateError("candidate manifest is missing, unsafe or too large")
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST_BYTES + 1)
    except OSError as error:
        raise CandidateError("candidate manifest is unreadable") from error
    if len(raw) > MAX_MANIFEST_BYTES:
        raise CandidateError("candidate manifest is missing, unsafe or too large")
    value = _read_json_bytes(raw, "candidate manifest")
    return value, raw


def validate_manifest(value: dict) -> None:
    expected = {"schemaVersion", "channel", "source", "build", "validation",
                "payload", "artifacts", "compatibility"}
    if set(value) != expected or type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 1:
        raise CandidateError("candidate manifest has an unsupported schema or fields")
    if value["channel"] != "DEVELOPMENT":
        raise CandidateError("candidate is not in the Development channel")
    source = value["source"]
    if (type(source) is not dict or set(source) != {"repository", "revision", "ref"}
            or source["repository"] != REPOSITORY or source["ref"] != "refs/heads/main"
            or type(source["revision"]) is not str or not SHA.fullmatch(source["revision"])):
        raise CandidateError("candidate source identity is not authorized")
    build = value["build"]
    if (type(build) is not dict or set(build) != {"workflow", "workflowSha", "runId", "runAttempt"}
            or build["workflow"] != WORKFLOW or type(build["workflowSha"]) is not str
            or not SHA.fullmatch(build["workflowSha"]) or type(build["runId"]) is not str
            or not re.fullmatch(r"[1-9][0-9]{0,19}", build["runId"])
            or type(build["runAttempt"]) is not int or build["runAttempt"] != 1):
        raise CandidateError("candidate build identity is invalid")
    validation = value["validation"]
    if (type(validation) is not dict or set(validation) !=
            {"workflow", "runId", "runAttempt", "subjectRevision", "result"}
            or validation["workflow"] != WORKFLOW
            or validation["subjectRevision"] != source["revision"]
            or validation["result"] != "SUCCESS"
            or type(validation["runId"]) is not str
            or validation["runId"] != build["runId"]
            or type(validation["runAttempt"]) is not int
            or validation["runAttempt"] != build["runAttempt"]):
        raise CandidateError("candidate validation is not bound to this build and source")
    payload = value["payload"]
    if (type(payload) is not dict or set(payload) != {"reference", "digest"}
            or not isinstance(payload["reference"], str)
            or not re.fullmatch(re.escape(CANDIDATE_PACKAGE) + r"@sha256:[0-9a-f]{64}",
                                payload["reference"])
            or not isinstance(payload["digest"], str) or not DIGEST.fullmatch(payload["digest"])
            or payload["reference"].rsplit("@", 1)[1] != payload["digest"]):
        raise CandidateError("candidate payload identity is not immutable or approved")
    artifacts = value["artifacts"]
    if type(artifacts) is not dict or set(artifacts) != set(COMPONENTS):
        raise CandidateError("candidate artifact inventory is incomplete")
    for name in COMPONENTS:
        artifact = artifacts[name]
        expected_fields = {"sourceRevision", "digest"} | ({"reference"} if name in COMPONENTS[:3] else set())
        if (type(artifact) is not dict or set(artifact) != expected_fields
                or artifact["sourceRevision"] != source["revision"]
                or type(artifact["digest"]) is not str or not DIGEST.fullmatch(artifact["digest"])):
            raise CandidateError("candidate artifact identity is invalid")
        if name in COMPONENTS[:3]:
            expected_prefix = f"ghcr.io/hopeful117/devlog-ai-development-{name}@"
            if (type(artifact["reference"]) is not str
                    or not artifact["reference"].startswith(expected_prefix)
                    or not DIGEST.fullmatch(artifact["reference"].rsplit("@", 1)[-1])
                    or artifact["reference"].rsplit("@", 1)[-1] != artifact["digest"]):
                raise CandidateError("candidate image reference is not immutable or channel-bound")
    compatibility = value["compatibility"]
    if (type(compatibility) is not dict or set(compatibility) !=
            {"predecessorManifestSha256", "evidenceSha256"}
            or type(compatibility["predecessorManifestSha256"]) is not str
            or not DIGEST.fullmatch(compatibility["predecessorManifestSha256"])
            or type(compatibility["evidenceSha256"]) is not str
            or not DIGEST.fullmatch(compatibility["evidenceSha256"])
            or compatibility["evidenceSha256"] != artifacts["compatibilityReport"]["digest"]):
        raise CandidateError("candidate compatibility evidence is invalid")


def _verified_subject(results, digest: str, expected_name: str) -> bool:
    if type(results) is not list:
        return False
    for row in results:
        if type(row) is not dict:
            continue
        verification = row.get("verificationResult")
        if type(verification) is not dict:
            continue
        statement = verification.get("statement")
        if type(statement) is not dict or statement.get("predicateType") != PREDICATE:
            continue
        subjects = statement.get("subject")
        if type(subjects) is list and any(
                type(subject) is dict and subject.get("name") == expected_name
                and type(subject.get("digest")) is dict
                and subject["digest"].get("sha256") == digest.removeprefix("sha256:")
                for subject in subjects):
            return True
    return False


def verify_attestation(path: Path | str, manifest: dict, subject_digest: str,
                       *, runner=subprocess.run) -> dict:
    """Keep OCI URIs as strings: filesystem normalization collapses the double slash."""
    if not DIGEST.fullmatch(subject_digest):
        raise CandidateError("attestation subject digest is invalid")
    subject = str(path)
    if subject.startswith("oci://"):
        expected_name = subject.removeprefix("oci://").split("@", 1)[0]
    else:
        expected_name = Path(path).name
    command = [
        "gh", "attestation", "verify", str(path), "--repo", REPOSITORY,
        "--signer-workflow", f"{REPOSITORY}/{WORKFLOW}",
        "--signer-digest", manifest["build"]["workflowSha"],
        "--source-ref", "refs/heads/main",
        "--source-digest", manifest["source"]["revision"],
        "--predicate-type", PREDICATE, "--cert-oidc-issuer",
        "https://token.actions.githubusercontent.com",
        "--deny-self-hosted-runners", "--format", "json",
    ]
    try:
        output = signature_checks.run(command, expected_name, runner=runner)
    except SignatureFailure as error:
        raise CandidateError(f"GitHub attestation verification failed: {error}") from error
    try:
        results = json.loads(output)
    except (TypeError, ValueError) as error:
        raise CandidateError("GitHub attestation verification result is malformed") from error
    if not _verified_subject(results, subject_digest, expected_name):
        raise CandidateError("verified attestation does not bind the exact required subject")
    return results


def _verify_candidate(directory: Path, *, verifier=verify_attestation) -> tuple[dict, str, list]:
    if directory.is_symlink() or not directory.is_dir():
        raise CandidateError("candidate directory is missing or unsafe")
    manifest_path = directory / "candidate-manifest.json"
    manifest, raw = read_manifest(manifest_path)
    validate_manifest(manifest)
    if raw != canonical_bytes(manifest):
        raise CandidateError("candidate manifest serialization is not canonical")
    identity = manifest_identity(raw)
    verified = signature_checks.each(verifier, [
        (manifest_path, manifest, identity),
        ("oci://" + manifest["payload"]["reference"], manifest, manifest["payload"]["digest"]),
        *(("oci://" + manifest["artifacts"][name]["reference"], manifest, manifest["artifacts"][name]["digest"])
          for name in COMPONENTS[:3]),
    ])
    # Evidence labels follow COMPONENTS order, not canonical JSON key order.
    for name in COMPONENTS[3:]:
        artifact = manifest["artifacts"][name]
        file_name = f"{name}.artifact"
        path = directory / file_name
        if (path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ARTIFACT_BYTES
                or sha256_file(path) != artifact["digest"]):
            raise CandidateError("candidate payload artifact is missing or has changed")
    expected_names = {"candidate-manifest.json", *PAYLOAD_FILES}
    actual_names = {path.name for path in directory.iterdir()}
    if (actual_names - {"verification-evidence.json"} != expected_names
            or any(path.is_symlink() or not path.is_file() for path in directory.iterdir())):
        raise CandidateError("candidate payload inventory has missing or unexpected entries")
    _validate_embedded_release(directory, manifest)
    evidence_path = directory / "verification-evidence.json"
    if evidence_path.exists():
        if evidence_path.stat().st_size > MAX_EVIDENCE_BYTES:
            raise CandidateError("candidate verification evidence exceeds its size limit")
        evidence = _read_json_bytes(evidence_path.read_bytes(), "candidate verification evidence")
        expected_attestations = [
            {"subject": label, "verificationResult": rows}
            for label, rows in zip(["candidate-manifest", "payload", *COMPONENTS[:3]], verified)
        ]
        if (set(evidence) != {"schemaVersion", "candidateManifestSha256", "attestations"}
                or evidence["schemaVersion"] != 1
                or evidence["candidateManifestSha256"] != identity
                or type(evidence["attestations"]) is not list
                or evidence["attestations"] != expected_attestations):
            raise CandidateError("candidate verification evidence is not bound to this manifest")
    return manifest, identity, verified


def verify_candidate(directory: Path, *, verifier=verify_attestation) -> tuple[dict, str]:
    manifest, identity, _ = _verify_candidate(directory, verifier=verifier)
    return manifest, identity


def _validate_embedded_release(directory: Path, candidate: dict) -> None:
    """Bind the existing V3 release and compatibility pair to the envelope identity."""
    release_bytes = (directory / "releaseManifest.artifact").read_bytes()
    release_manifest = _read_json_bytes(release_bytes, "embedded release manifest")
    if (release_manifest.get("manifestSchemaVersion") != 3
            or release_manifest.get("source", {}).get("repository") != REPOSITORY
            or release_manifest.get("source", {}).get("sha") != candidate["source"]["revision"]):
        raise CandidateError("embedded release manifest differs from the candidate source identity")
    artifacts = release_manifest.get("artifacts")
    if type(artifacts) is not dict:
        raise CandidateError("embedded release artifact inventory is invalid")
    image_inventory = artifacts.get("images")
    if type(image_inventory) is not dict or set(image_inventory) != set(COMPONENTS[:3]):
        raise CandidateError("embedded release image inventory is incomplete")
    for name in COMPONENTS[:3]:
        if image_inventory[name].rsplit("@", 1)[-1] != candidate["artifacts"][name]["digest"]:
            raise CandidateError("embedded release image digest differs from the Development subject")
    payload_mapping = {
        "mcp": "mcp", "standalone": "standalone",
        "deploymentManager": "deploymentManager",
        "compatibilityReport": "compatibilityReport",
    }
    for candidate_name, release_name in payload_mapping.items():
        declaration = artifacts.get(release_name)
        if (type(declaration) is not dict
                or declaration.get("sha256") != candidate["artifacts"][candidate_name]["digest"][7:]):
            raise CandidateError("embedded release payload inventory differs from the candidate")
    if hashlib.sha256(release_bytes).hexdigest() != candidate["artifacts"]["releaseManifest"]["digest"][7:]:
        raise CandidateError("embedded release manifest digest differs from the candidate")
    report_bytes = (directory / "compatibilityReport.artifact").read_bytes()
    report = _read_json_bytes(report_bytes, "candidate compatibility report")
    if (report.get("targetSourceSha") != candidate["source"]["revision"]
            or report.get("targetReleaseVersion") != release_manifest.get("releaseVersion")
            or report.get("targetArtifacts") != candidate_artifact_summary(candidate, release_manifest)):
        raise CandidateError("candidate compatibility report is not bound to the exact candidate")
    pairs = report.get("pairs")
    contract = release_manifest.get("upgradeCompatibility")
    if type(contract) is not dict or contract.get("schemaVersion") != 1:
        raise CandidateError("candidate compatibility contract is invalid")
    target_pairs = contract.get("pairs")
    expected_predecessor = candidate["compatibility"]["predecessorManifestSha256"][7:]
    if (report.get("schemaVersion") != 1
            or type(pairs) is not list or len(pairs) != 1 or type(pairs[0]) is not dict
            or type(target_pairs) is not list or len(target_pairs) != 1):
        raise CandidateError("candidate requires one compatibility pair")
    # V3 reports flatten source fields; the release nests them and references the report.
    result = pairs[0]
    try:
        pair = {
            "source": {"manifestSha256": expected_predecessor,
                       "releaseVersion": result["sourceReleaseVersion"],
                       "sourceSha": result["sourceSha"], "artifacts": result["sourceArtifacts"]},
            "configuration": result["configuration"],
            "secretContractSha256": result["secretContractSha256"],
            "migration": result["migration"],
            "evidence": artifacts["compatibilityReport"],
        }
    except KeyError as error:
        raise CandidateError("candidate compatibility report is incomplete") from error
    if (target_pairs != [pair] or result.get("sourceManifestSha256") != expected_predecessor
            or result.get("result") != "PASS" or result.get("checks") != [
                "source-identity-and-health", "verified-quiescent-backup", "target-identity-and-health",
                "migration-fingerprints", "authoritative-state-preserved",
            ]):
        raise CandidateError("candidate lacks passing compatibility evidence for the declared predecessor")


def candidate_artifact_summary(candidate: dict, release_manifest: dict) -> dict:
    """Match release.py target_artifact_digests without importing Stable trust policy."""
    infrastructure = release_manifest.get("infrastructure", {}).get("images", {})
    if set(infrastructure) != {"postgres", "keycloak"}:
        raise CandidateError("embedded release infrastructure inventory is incomplete")
    return {
        **{name: candidate["artifacts"][name]["digest"].split(":", 1)[1]
           for name in COMPONENTS[:3]},
        "mcpSha256": candidate["artifacts"]["mcp"]["digest"].split(":", 1)[1],
        "standaloneSha256": candidate["artifacts"]["standalone"]["digest"].split(":", 1)[1],
        "deploymentManagerSha256": candidate["artifacts"]["deploymentManager"]["digest"].split(":", 1)[1],
        **{
            f"{name}ImageSha256": infrastructure[name]["image"].rsplit("@sha256:", 1)[-1]
            for name in ("postgres", "keycloak")
        },
    }


def store_candidate(directory: Path, store: Path, *, verifier=verify_attestation) -> str:
    """Verify first, then atomically persist under the separate Development namespace."""
    manifest, identity = verify_candidate(directory, verifier=verifier)
    digest = identity.split(":", 1)[1]
    if store.is_symlink():
        raise CandidateError("Development store must not be a symlink")
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    if store.is_symlink() or store.stat().st_mode & 0o077:
        raise CandidateError("Development store must be private and non-symlinked")
    root = store / "development"
    objects = root / "candidates"
    root.mkdir(mode=0o700, exist_ok=True)
    objects.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or objects.is_symlink() or root.stat().st_mode & 0o077 or objects.stat().st_mode & 0o077:
        raise CandidateError("Development object namespace must be private and non-symlinked")
    lock_path = root / ".store.lock"
    if lock_path.is_symlink():
        raise CandidateError("Development store lock must not be a symlink")
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        return _store_candidate_locked(directory, store, objects, identity, digest, manifest, verifier)
    finally:
        os.close(lock_fd)


def _store_candidate_locked(directory: Path, store: Path, objects: Path, identity: str,
                            digest: str, manifest: dict, verifier) -> str:
    target = objects / digest
    if target.is_symlink():
        raise CandidateError("existing Development candidate path is unsafe")
    if target.exists():
        existing, existing_identity = verify_candidate(target, verifier=verifier)
        if existing_identity != identity or existing != manifest:
            raise CandidateError("existing Development candidate identity conflicts")
        return identity
    temporary = Path(tempfile.mkdtemp(prefix=f".{digest}.staging-", dir=objects))
    try:
        for source in sorted(directory.iterdir(), key=lambda item: item.name):
            if source.is_symlink() or not source.is_file():
                raise CandidateError("candidate payload contains an unsafe entry")
            if source.stat().st_size > MAX_ARTIFACT_BYTES and source.name != "candidate-manifest.json":
                raise CandidateError("candidate payload file exceeds the configured size limit")
            shutil.copyfile(source, temporary / source.name)
        # Re-run all checks against the staged bytes before making the candidate visible.
        staged, staged_identity, verified = _verify_candidate(temporary, verifier=verifier)
        if staged != manifest or staged_identity != identity:
            raise CandidateError("candidate changed during durable storage")
        proof = {
            "schemaVersion": 1,
            "candidateManifestSha256": identity,
            "attestations": [
                {"subject": label, "verificationResult": rows}
                for label, rows in zip(["candidate-manifest", "payload", *COMPONENTS[:3]], verified)
            ],
        }
        proof_raw = canonical_bytes(proof)
        if len(proof_raw) > MAX_EVIDENCE_BYTES:
            raise CandidateError("candidate verification evidence exceeds its size limit")
        (temporary / "verification-evidence.json").write_bytes(proof_raw)
        os.chmod(temporary, 0o700)
        if target.exists() or target.is_symlink():
            raise CandidateError("Development candidate appeared during atomic storage")
        os.rename(temporary, target)
        return identity
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def create_manifest(artifact_directory: Path, *, source_sha: str, workflow_sha: str,
                    run_id: str, payload_digest: str, predecessor_digest: str) -> dict:
    """Create the deterministic envelope after image/payload push identities are known."""
    if not SHA.fullmatch(source_sha) or not SHA.fullmatch(workflow_sha):
        raise CandidateError("candidate source and workflow identities must be full Git SHAs")
    if not re.fullmatch(r"[1-9][0-9]{0,19}", run_id) or not DIGEST.fullmatch(payload_digest):
        raise CandidateError("candidate build or payload identity is invalid")
    if not DIGEST.fullmatch(predecessor_digest):
        raise CandidateError("candidate predecessor identity is invalid")
    artifacts = {}
    for name in COMPONENTS:
        if name in COMPONENTS[:3]:
            digest_path = artifact_directory / f"{name}.digest"
            if digest_path.is_symlink() or not digest_path.is_file():
                raise CandidateError("candidate image digest is missing or unsafe")
            digest = digest_path.read_text(encoding="ascii").strip()
            reference = f"ghcr.io/hopeful117/devlog-ai-development-{name}@{digest}"
        else:
            path = artifact_directory / f"{name}.artifact"
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ARTIFACT_BYTES:
                raise CandidateError("candidate payload artifact is missing or unsafe")
            digest = sha256_file(path)
            reference = None
        artifact = {"sourceRevision": source_sha, "digest": digest}
        if reference:
            artifact["reference"] = reference
        artifacts[name] = artifact
    result = {
        "schemaVersion": 1,
        "channel": "DEVELOPMENT",
        "source": {"repository": REPOSITORY, "revision": source_sha, "ref": "refs/heads/main"},
        "build": {"workflow": WORKFLOW, "workflowSha": workflow_sha,
                  "runId": run_id, "runAttempt": 1},
        "validation": {"workflow": WORKFLOW, "runId": run_id, "runAttempt": 1,
                       "subjectRevision": source_sha, "result": "SUCCESS"},
        "payload": {"reference": f"{CANDIDATE_PACKAGE}@{payload_digest}",
                    "digest": payload_digest},
        "artifacts": artifacts,
        "compatibility": {"predecessorManifestSha256": predecessor_digest,
                          "evidenceSha256": artifacts["compatibilityReport"]["digest"]},
    }
    validate_manifest(result)
    return result


def assemble_payload(build_directory: Path, inventory: dict, output: Path) -> None:
    """Create the closed, flat OCI payload inventory from the existing V3 build inventory."""
    expected = {"mcp", "standalone", "deploymentManager", "compatibilityReport"}
    if type(inventory) is not dict or not expected.issubset(inventory):
        raise CandidateError("candidate build inventory is incomplete")
    if output.exists() or output.is_symlink():
        raise CandidateError("candidate payload destination already exists")
    output.mkdir(parents=True, mode=0o700)
    mapping = {
        "mcp": "mcp",
        "standalone": "standalone",
        "deploymentManager": "deploymentManager",
        "compatibilityReport": "compatibilityReport",
    }
    for candidate_name, inventory_name in mapping.items():
        descriptor = inventory[inventory_name]
        if type(descriptor) is not dict or type(descriptor.get("asset")) is not str:
            raise CandidateError("candidate build inventory has an invalid artifact descriptor")
        filename = descriptor["asset"]
        if (PurePosixPath(filename).name != filename or filename.startswith(".")
                or "/" in filename or "\\" in filename):
            raise CandidateError("candidate build inventory contains an unsafe artifact path")
        source = build_directory / filename
        if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_ARTIFACT_BYTES:
            raise CandidateError("candidate build artifact is missing or unsafe")
        if sha256_file(source) != "sha256:" + descriptor.get("sha256", ""):
            raise CandidateError("candidate build artifact digest differs from its inventory")
        shutil.copyfile(source, output / f"{candidate_name}.artifact")
    manifest = build_directory / "release-manifest.json"
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > MAX_MANIFEST_BYTES:
        raise CandidateError("candidate release manifest is missing or unsafe")
    shutil.copyfile(manifest, output / "releaseManifest.artifact")
    if not (output / "compatibilityReport.artifact").is_file():
        raise CandidateError("candidate compatibility evidence is not assembled")


def _oras(command: list[str], *, runner=subprocess.run, cwd=None) -> str:
    try:
        completed = runner(command, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=1800, check=False, cwd=cwd)
    except (OSError, subprocess.SubprocessError) as error:
        raise CandidateError("OCI candidate acquisition is unavailable") from error
    if completed.returncode:
        raise CandidateError("OCI candidate acquisition or identity resolution failed")
    return completed.stdout.strip()


def push_payload(directory: Path, tag: str, *, oras="oras", runner=subprocess.run) -> str:
    if not re.fullmatch(r"run-[1-9][0-9]{0,19}-1", tag):
        raise CandidateError("candidate payload discovery tag is invalid")
    files = []
    for filename in PAYLOAD_FILES:
        path = directory / filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ARTIFACT_BYTES:
            raise CandidateError("candidate payload is incomplete or unsafe")
        files.append(f"{filename}:application/vnd.devlog.{filename.removesuffix('.artifact')}.v1")
    reference = f"{CANDIDATE_PACKAGE}:{tag}"
    _oras([oras, "push", "--artifact-type", PAYLOAD_TYPE, reference, *files], runner=runner, cwd=directory)
    digest = _oras([oras, "resolve", reference], runner=runner)
    if not DIGEST.fullmatch(digest):
        raise CandidateError("candidate payload did not resolve to an immutable OCI digest")
    return digest


def publish_manifest(path: Path, identity: str, tag: str, *, oras="oras",
                     runner=subprocess.run) -> str:
    if not DIGEST.fullmatch(identity) or tag != "sha-" + identity.split(":", 1)[1]:
        raise CandidateError("candidate manifest package tag does not match its content identity")
    if path.is_symlink() or not path.is_file() or manifest_identity(path.read_bytes()) != identity:
        raise CandidateError("candidate manifest changed before package publication")
    reference = f"{MANIFEST_PACKAGE}:{tag}"
    _oras([oras, "push", "--artifact-type", MANIFEST_TYPE,
           reference, f"{path}:application/vnd.devlog.candidate.manifest.v1+json"], runner=runner)
    resolved = _oras([oras, "resolve", reference], runner=runner)
    if not DIGEST.fullmatch(resolved):
        raise CandidateError("candidate manifest package did not resolve to an immutable OCI digest")
    return resolved


def check_public_destinations(tag: str, *, gh="gh", runner=subprocess.run) -> None:
    """Require pre-provisioned public Development packages and an unused run tag."""
    if not re.fullmatch(r"run-[1-9][0-9]{0,19}-1", tag):
        raise CandidateError("candidate publication tag is invalid")
    names = [
        "devlog-ai-development-core",
        "devlog-ai-development-ai-engine",
        "devlog-ai-development-frontend",
        "devlog-ai-development-candidates",
        "devlog-ai-development-manifests",
    ]
    for name in names:
        endpoint = f"users/Hopeful117/packages/container/{name}"
        try:
            result = runner(
                [gh, "api", endpoint], stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise CandidateError("Development package metadata is unavailable") from error
        if result.returncode:
            if "HTTP 404" in (result.stderr or ""):
                raise CandidateError("Development package is missing; public destinations must be provisioned first")
            raise CandidateError("Development package metadata is unavailable")
        package = _read_json_bytes(result.stdout.encode("utf-8"), "Development package metadata")
        owner = package.get("owner", {})
        repository = package.get("repository", {})
        if (package.get("package_type") != "container" or package.get("name") != name
                or package.get("visibility") != "public"
                or type(owner) is not dict or owner.get("login", "").lower() != "hopeful117"
                or type(repository) is not dict or repository.get("full_name") != REPOSITORY):
            raise CandidateError("Development package is not the expected public repository destination")
        try:
            versions = runner(
                [gh, "api", "--paginate", "--slurp", f"{endpoint}/versions?per_page=100"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise CandidateError("Development package tag metadata is unavailable") from error
        if versions.returncode:
            raise CandidateError("Development package tag metadata is unavailable")
        try:
            pages = json.loads(versions.stdout)
        except ValueError as error:
            raise CandidateError("Development package tag metadata is malformed") from error
        if type(pages) is not list or any(type(page) is not list for page in pages):
            raise CandidateError("Development package tag metadata is malformed")
        for row in (item for page in pages for item in page):
            try:
                tags = row["metadata"]["container"]["tags"]
            except (KeyError, TypeError) as error:
                raise CandidateError("Development package tag metadata is malformed") from error
            if type(tags) is not list or any(type(value) is not str for value in tags):
                raise CandidateError("Development package tag metadata is malformed")
            if tag in tags:
                raise CandidateError("Development package run tag already exists")


def verify_public_destinations(*, include_manifest=True, gh="gh", runner=subprocess.run) -> None:
    """Require every published Development package to be public and repo-linked."""
    names = [
        "devlog-ai-development-core",
        "devlog-ai-development-ai-engine",
        "devlog-ai-development-frontend",
        "devlog-ai-development-candidates",
    ]
    if include_manifest:
        names.append("devlog-ai-development-manifests")
    for name in names:
        endpoint = f"users/Hopeful117/packages/container/{name}"
        try:
            result = runner(
                [gh, "api", endpoint], stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=30, check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise CandidateError("Development package metadata is unavailable") from error
        if result.returncode:
            raise CandidateError("Development package is missing or inaccessible")
        package = _read_json_bytes(result.stdout.encode("utf-8"), "Development package metadata")
        owner = package.get("owner", {})
        repository = package.get("repository", {})
        if (package.get("package_type") != "container" or package.get("name") != name
                or package.get("visibility") != "public"
                or type(owner) is not dict or owner.get("login", "").lower() != "hopeful117"
                or type(repository) is not dict or repository.get("full_name") != REPOSITORY):
            raise CandidateError("Development package is not the expected public repository destination")


def check_manifest_tag_unused(identity: str, *, gh="gh", runner=subprocess.run) -> None:
    if not DIGEST.fullmatch(identity):
        raise CandidateError("candidate manifest identity is invalid")
    name = "devlog-ai-development-manifests"
    endpoint = f"users/Hopeful117/packages/container/{name}/versions?per_page=100"
    try:
        result = runner(
            [gh, "api", "--paginate", "--slurp", endpoint], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise CandidateError("Development manifest package metadata is unavailable") from error
    if result.returncode:
        if "HTTP 404" in (result.stderr or ""):
            return
        raise CandidateError("Development manifest package metadata is unavailable")
    try:
        pages = json.loads(result.stdout)
    except ValueError as error:
        raise CandidateError("Development manifest package metadata is malformed") from error
    if type(pages) is not list or any(type(page) is not list for page in pages):
        raise CandidateError("Development manifest package metadata is malformed")
    tag = "sha-" + identity.split(":", 1)[1]
    for row in (item for page in pages for item in page):
        try:
            tags = row["metadata"]["container"]["tags"]
        except (KeyError, TypeError) as error:
            raise CandidateError("Development manifest package metadata is malformed") from error
        if type(tags) is not list or any(type(value) is not str for value in tags):
            raise CandidateError("Development manifest package metadata is malformed")
        if tag in tags:
            raise CandidateError("Development candidate manifest tag already exists")


def acquire_candidate(identity: str, destination: Path, *, oras="oras", runner=subprocess.run,
                      verifier=verify_attestation) -> str:
    """Fetch by candidate-manifest digest, resolve OCI tags, verify, then atomically store."""
    if not DIGEST.fullmatch(identity):
        raise CandidateError("candidate selection must be a full manifest digest")
    hex_digest = identity.split(":", 1)[1]
    reference = f"{MANIFEST_PACKAGE}:sha-{hex_digest}"
    with tempfile.TemporaryDirectory(prefix="devlog-development-acquire-") as temporary:
        work = Path(temporary)
        metadata = work / "metadata"
        payload = work / "payload"
        metadata.mkdir(mode=0o700)
        payload.mkdir(mode=0o700)
        resolved = _oras([oras, "resolve", reference], runner=runner)
        if not DIGEST.fullmatch(resolved):
            raise CandidateError("candidate manifest package did not resolve to an immutable digest")
        _oras([oras, "pull", "--output", str(metadata), f"{MANIFEST_PACKAGE}@{resolved}"], runner=runner)
        if [path.name for path in metadata.iterdir()] != ["candidate-manifest.json"]:
            raise CandidateError("candidate manifest package has an unexpected payload inventory")
        manifest_path = metadata / "candidate-manifest.json"
        manifest, raw = read_manifest(manifest_path)
        validate_manifest(manifest)
        if manifest_identity(raw) != identity or raw != canonical_bytes(manifest):
            raise CandidateError("candidate manifest identity differs from the requested digest")
        payload_ref = manifest["payload"]["reference"]
        _oras([oras, "pull", "--output", str(payload), payload_ref], runner=runner)
        if any(path.is_symlink() or not path.is_file() for path in payload.iterdir()):
            raise CandidateError("OCI candidate payload contains unsafe entries")
        assembled = work / "assembled"
        assembled.mkdir(mode=0o700)
        shutil.copyfile(manifest_path, assembled / "candidate-manifest.json")
        for path in payload.iterdir():
            if path.name not in PAYLOAD_FILES:
                raise CandidateError("OCI candidate payload contains an unexpected file")
            shutil.copyfile(path, assembled / path.name)
        verified, verified_identity = verify_candidate(assembled, verifier=verifier)
        if verified != manifest or verified_identity != identity:
            raise CandidateError("acquired candidate differs from its verified identity")
        return store_candidate(assembled, destination, verifier=verifier)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    verify = subparsers.add_parser("verify")
    verify.add_argument("directory", type=Path)
    store = subparsers.add_parser("store")
    store.add_argument("directory", type=Path)
    store.add_argument("store", type=Path)
    create = subparsers.add_parser("create")
    create.add_argument("artifact_directory", type=Path)
    create.add_argument("--source-sha", required=True)
    create.add_argument("--workflow-sha", required=True)
    create.add_argument("--run-id", required=True)
    create.add_argument("--payload-digest", required=True)
    create.add_argument("--predecessor-digest", required=True)
    create.add_argument("--output", type=Path, required=True)
    assemble = subparsers.add_parser("assemble-payload")
    assemble.add_argument("build_directory", type=Path)
    assemble.add_argument("inventory", type=Path)
    assemble.add_argument("output", type=Path)
    push = subparsers.add_parser("push-payload")
    push.add_argument("directory", type=Path)
    push.add_argument("tag")
    publish = subparsers.add_parser("publish-manifest")
    publish.add_argument("manifest", type=Path)
    publish.add_argument("identity")
    publish.add_argument("tag")
    check_destinations = subparsers.add_parser("check-destinations")
    check_destinations.add_argument("tag")
    check_manifest = subparsers.add_parser("check-manifest-tag")
    check_manifest.add_argument("identity")
    subparsers.add_parser("verify-artifact-destinations")
    subparsers.add_parser("verify-public-destinations")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            _, identity = verify_candidate(args.directory)
        elif args.command == "store":
            identity = store_candidate(args.directory, args.store)
        elif args.command == "create":
            value = create_manifest(
                args.artifact_directory, source_sha=args.source_sha, workflow_sha=args.workflow_sha,
                run_id=args.run_id, payload_digest=args.payload_digest,
                predecessor_digest=args.predecessor_digest,
            )
            args.output.write_bytes(canonical_bytes(value))
            identity = manifest_identity(args.output.read_bytes())
        elif args.command == "assemble-payload":
            inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
            assemble_payload(args.build_directory, inventory, args.output)
            identity = "ASSEMBLED"
        elif args.command == "push-payload":
            identity = push_payload(args.directory, args.tag)
        elif args.command == "check-destinations":
            check_public_destinations(args.tag)
            identity = "DESTINATIONS_READY"
        elif args.command == "check-manifest-tag":
            check_manifest_tag_unused(args.identity)
            identity = "MANIFEST_TAG_AVAILABLE"
        elif args.command == "verify-artifact-destinations":
            verify_public_destinations(include_manifest=False)
            identity = "PUBLIC_ARTIFACT_DESTINATIONS_VERIFIED"
        elif args.command == "verify-public-destinations":
            verify_public_destinations()
            identity = "PUBLIC_DESTINATIONS_VERIFIED"
        else:
            identity = publish_manifest(args.manifest, args.identity, args.tag)
        print(identity)
    except CandidateError as error:
        parser.exit(1, f"Development candidate refused: {error}\n")


if __name__ == "__main__":
    main()
