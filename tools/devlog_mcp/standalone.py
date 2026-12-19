"""Claude Desktop STDIO entry point for a verified permanent Development installation.

Install beside a trusted copy of operations.py from the verified Operations archive.
Run with python3 -I -B standalone.py ROOT OPERATIONS_MANIFEST_SHA256.
"""

import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError("installed module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def select(root, manager, digest):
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
    manager = load("installed_manager", directory / "deploy.py")
    settings, artifact = select(root, manager, digest)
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
    except Exception:
        sys.exit("DevLog MCP refused startup: verify installation, runtime and client identity.")
