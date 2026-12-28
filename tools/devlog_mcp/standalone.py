"""Claude Desktop STDIO entry point for a verified permanent Development installation.

Install beside a trusted copy of operations.py from the verified Operations archive.
Run with python3 -I -B standalone.py ROOT OPERATIONS_MANIFEST_SHA256.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError("installed module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class SignatureChecks:
    """Stand in for subprocess.run during one startup so that no signature is verified twice.

    A signature verification that succeeded is reused only for the same command on byte-identical files.
    Failures are never kept, nothing is written to disk, and every other command passes straight through.
    """

    def __init__(self, run):
        self.run = run
        self.active = True
        self.guard = threading.Lock()
        self.entries = {}

    @staticmethod
    def identity(command, options):
        parts = []
        for value in map(str, command):
            path = Path(value)
            if path.is_file():
                with path.open("rb") as source:
                    parts.append(("content", hashlib.file_digest(source, "sha256").hexdigest()))
            else:
                parts.append(("text", value))
        return tuple(parts), repr(sorted(options.items()))

    def __call__(self, *args, **options):
        command = args[0] if len(args) == 1 else None
        if (not self.active or type(command) is not list
                or command[:3] != ["gh", "attestation", "verify"]):
            return self.run(*args, **options)
        key = self.identity(command, options)
        with self.guard:
            entry = self.entries.setdefault(key, {"lock": threading.Lock()})
        with entry["lock"]:
            if "result" in entry:
                return entry["result"]
            result = self.run(command, **options)
            if result.returncode == 0 and self.identity(command, options) == key:
                entry["result"] = result
            return result

    def close(self):
        self.active = False
        self.entries.clear()


def verify_signatures_ahead(root, manager, candidate):
    """Run the manager's own signature verifications in parallel, before its sequential checks need them.

    This decides nothing. Whatever is missed or fails here is verified again by the check that requires it.
    """
    jobs = []
    operations = manager.operations

    def archive(digest, path, bundle):
        with suppress(Exception):
            _, manifest = operations.verify_directory(root / operations.VERSIONS_DIR / digest, digest)
            jobs.append((manager.verify_operations_provenance, path, manifest, bundle))

    with suppress(Exception):
        for item in sorted((root / manager.OPERATIONS_TRANSITION_HISTORY).iterdir()):
            archive(item.name, item / "operations.tar.gz", item / "attestation.sigstore.jsonl")
    with suppress(Exception):
        edge = manager.FIRST_OPERATIONS_TRANSITION
        evidence = (root / manager.OPERATIONS_RETROSPECTIVE_HISTORY
                    / edge["successor"]["manifestSha256"] / "evidence")
        if evidence.is_dir():
            for name, side in (("ops15", "predecessor"), ("ops16", "successor")):
                archive(edge[side]["manifestSha256"], evidence / f"{name}-archive.tar.gz",
                        evidence / f"{name}-attestation.sigstore.jsonl")
    candidates = {candidate}
    with suppress(Exception):
        receipt = json.loads((root / ".source-update-receipt.json").read_bytes())
        candidates.add(receipt["target"]["distribution"]["candidateManifestSha256"])
    development = manager.development_candidate
    for identity in sorted(candidates):
        # Collecting returns no evidence, so this enumeration can never pass for a verification.
        with suppress(Exception):
            development.verify_candidate(
                root / "development-candidates" / identity,
                verifier=lambda *subject: jobs.append((development.verify_attestation, *subject)),
            )

    def verify(job):
        with suppress(Exception):
            job[0](*job[1:])

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(verify, jobs))


def select(root, manager, digest, *, verify_ahead=None):
    manager.maintenance.assert_available(root)
    fd = manager.maintenance.acquire_observation_lock(root)
    try:
        record = manager.maintenance.read_record(root)
        reconstructed = record is None
        if reconstructed:
            record = manager.released_transition(root)
        if (not record or record["outcome"] != "SUCCEEDED"
                or record["lastProvenStage"] != "VERIFIED"
                or record["installationId"] != manager.maintenance.installation_identity(root)):
            raise RuntimeError("no verified operation")
        target = record["target"]
        distribution = target.get("distribution", {})
        if (distribution.get("channel") != "DEVELOPMENT"
                or distribution.get("installationScope") != (
                    "ONE_TIME_SOURCE_UPDATE" if reconstructed else "PERMANENT_PERSONAL")):
            raise RuntimeError("permanent Development operation required")
        candidate = distribution["candidateManifestSha256"]
        selected = manager.require_selected_operations(
            root, target["manifestSha256"], channel="DEVELOPMENT", candidate_sha256=candidate,
        )
        if selected["operationsManifestSha256"] != digest:
            raise RuntimeError("Operations manager is not the exact authenticated selected inventory")
        if verify_ahead:
            verify_ahead(root, manager, candidate)
        activation = manager.historical_v109_activation(root)
        manager.verify_operations_successor_continuity(root, activation, selected)
        runtime, verified = manager.target_from_operation_record(root, target)
        manager.observe_target(root, runtime, target["manifestSha256"],
                               candidate_manifest_sha256=candidate, distribution=distribution)
        values = manager.env_values(root / ".env")
        issuer = values["KEYCLOAK_ISSUER_URI"]
        port = values["FRONTEND_PORT"]
        if (issuer != manager.installation_identity.ISSUER
                or not re.fullmatch(r"[1-9][0-9]{3,4}", port)
                or not 1024 <= int(port) <= 65535 or port == "18084"):
            raise RuntimeError("unexpected installation endpoints")
        actor = os.environ["KEYCLOAK_MCP_ACTOR_CLIENT_ID"]
        if not actor or actor not in {x.strip() for x in values["KEYCLOAK_MCP_ACTOR_CLIENT_ID"].split(",")}:
            raise RuntimeError("client is not configured for this installation")
        secret = Path(os.environ["DEVLOG_MCP_CLIENT_SECRET_FILE"])
        if (not secret.is_absolute() or secret.is_symlink() or not secret.is_file()
                or secret.stat().st_uid != os.geteuid() or secret.stat().st_mode & 0o077):
            raise RuntimeError("private client credential file required")
        return {
            "DEVLOG_MCP_MODE": "production",
            "DEVLOG_MCP_JAR": str(verified.candidate_directory / "mcp.artifact"),
            "DEVLOG_BACKEND_BASE_URL": "http://127.0.0.1:" + port,
            "KEYCLOAK_ISSUER_URI": issuer,
            "KEYCLOAK_TOKEN_ENDPOINT": issuer + "/protocol/openid-connect/token",
            "KEYCLOAK_JWKS_URI": issuer + "/protocol/openid-connect/certs",
        }, verified.manifest["artifacts"]["mcp"]
    finally:
        os.close(fd)


def signature_explanation(error):
    """The fixed text of the signature failure behind an error, when the installed manager gives one."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        explanation = getattr(error, "signature_explanation", None)
        if isinstance(explanation, str):
            return " Cause: " + explanation + "."
        error = error.__cause__ or error.__context__
    return ""


def main(root, digest):
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise RuntimeError("installation path must be canonical")
    operations = load("launcher_operations", Path(__file__).with_name("operations.py"))
    if (not operations.HEX.fullmatch(digest) or operations.selected_digest(root) != digest
            or (root / operations.VERSIONS_DIR).is_symlink()):
        raise RuntimeError("unexpected Operations selection")
    directory = root / operations.VERSIONS_DIR / digest
    _, manifest = operations.verify_directory(directory, digest)
    if not {"deploy.py", "mcp_runtime.py", "development_candidate.py"} <= manifest["files"].keys():
        raise RuntimeError("incomplete Operations capabilities")
    # An installed manager that knows this name retries passing network failures within these seconds.
    os.environ["DEVLOG_SIGNATURE_RETRY_SECONDS"] = "60"
    checks = SignatureChecks(subprocess.run)
    # Before the manager is loaded: its modules bind subprocess.run as a default argument on import.
    subprocess.run = checks
    try:
        manager = load("installed_manager", directory / "deploy.py")
        settings, artifact = select(root, manager, digest, verify_ahead=verify_signatures_ahead)
    finally:
        checks.close()
        subprocess.run = checks.run
    supervisor = load("installed_mcp_runtime", directory / "mcp_runtime.py")
    with tempfile.TemporaryDirectory(prefix="devlog-mcp-record-") as work:
        record = Path(work) / "artifact.json"
        record.write_text(json.dumps(artifact), encoding="utf-8")
        keep = {"HOME", "PATH", "LANG", "KEYCLOAK_MCP_ACTOR_CLIENT_ID", "DEVLOG_MCP_CLIENT_SECRET_FILE"}
        for key in list(os.environ):
            if key not in keep:
                del os.environ[key]
        os.environ.update(settings, DEVLOG_MCP_ARTIFACT_RECORD=str(record))
        return supervisor.main()


if __name__ == "__main__":
    try:
        os.umask(0o077)
        raise SystemExit(main(Path(sys.argv[1]), sys.argv[2]))
    except Exception as error:
        sys.exit("DevLog MCP refused startup: verify installation, runtime and client identity."
                 + signature_explanation(error))
