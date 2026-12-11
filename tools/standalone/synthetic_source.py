"""Disposable synthetic historical source for the Scenario B rehearsal.

Builds a five-service Compose-labelled source under its own project name (never
devlog-ai), with real local images, a cleanly shut down PostgreSQL volume, an AI
Engine store encrypted by the image's own credential store, and a Keycloak H2
store in its container writable layer. Every container is left exited.
"""

import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import historical_migration as m  # noqa: E402

KEYCLOAK_IMAGE = ("quay.io/keycloak/keycloak:26.0@sha256:"
                  "ecd43971114b0c764f8a3288dddab73f98cb473daccc4feaffe4dc14adeaf866")


def pinned_service_images(images_env: Path) -> dict:
    """The digest-pinned service images from an official prepared target's .env."""
    wanted = {"AI_ENGINE_IMAGE", "CORE_IMAGE", "FRONTEND_IMAGE"}
    found = {}
    for line in images_env.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key in wanted:
            found[key] = value
    if set(found) != wanted:
        raise SystemExit("images env does not pin every service image")
    return found

AI_STORE_SCRIPT = r"""
import base64, sqlite3, sys
from datetime import datetime, timezone
from app.security.credential_store import EncryptedCredentialStore, StoredCredential
key = sys.argv[1]
for name in ("ai-bindings.sqlite3", "ai-oauth.sqlite3"):
    sqlite3.connect("/data/" + name).close()
store = EncryptedCredentialStore("/data/ai-credentials.sqlite3", key)
store.put(StoredCredential(handle="rehearsal-handle", provider="rehearsal-provider",
                           access_token="rehearsal-access-token", refresh_token=None,
                           access_token_expires_at=datetime.now(timezone.utc)))
print("AI_STORE_CREATED")
"""


def run(args, **kwargs):
    kwargs.setdefault("stdout", subprocess.PIPE)
    kwargs.setdefault("stderr", subprocess.PIPE)
    kwargs.setdefault("timeout", 600)
    kwargs.setdefault("check", False)
    return subprocess.run(["docker", *args], **kwargs)


def labels(project: str, service: str, root: Path) -> list[str]:
    return [
        "--label", f"com.docker.compose.project={project}",
        "--label", f"com.docker.compose.service={service}",
        "--label", f"com.docker.compose.project.working_dir={root}",
        "--label", f"com.docker.compose.project.config_files={root / 'compose.yaml'}",
        "--label", f"com.docker.compose.project.environment_file={root / '.env'}",
    ]


def build(project: str, root: Path, images_env: Path) -> dict:
    if not m._valid_source_project(project) or project == m.PROJECT:
        raise SystemExit("synthetic source project must be valid and not devlog-ai")
    root.mkdir(parents=True, mode=0o700)
    (root / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    pg_password = secrets.token_hex(32)
    kc_admin = secrets.token_hex(24)
    key = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    service_auth = secrets.token_hex(32)
    (root / ".env").write_text("SYNTHETIC_FIXTURE=1\n", encoding="utf-8")
    (root / ".env").chmod(0o600)
    import re
    match = re.search(r'"image": "(pgvector/pgvector:pg17@sha256:[0-9a-f]{64})"',
                      (HERE / "infrastructure.json").read_text(encoding="utf-8"))
    pg_image = match.group(1)
    names = {s: f"{project}-{s}-1" for s in ("postgres", "ai-engine", "backend", "frontend", "keycloak")}
    for s in names.values():
        run(["rm", "-f", s])
    for vol in ("postgres-data", "ai-data", "core-workspaces"):
        run(["volume", "create", f"{project}_{vol}"], check=True)

    # PostgreSQL: create the historical databases, then stop cleanly.
    run(["run", "-d", "--name", names["postgres"], *labels(project, "postgres", root),
         "-e", "POSTGRES_USER=devlog", "-e", f"POSTGRES_PASSWORD={pg_password}",
         "-v", f"{project}_postgres-data:/var/lib/postgresql/data", pg_image], check=True)
    deadline = time.monotonic() + 180
    while run(["exec", names["postgres"], "pg_isready", "-h", "127.0.0.1", "-U", "devlog"]).returncode:
        if time.monotonic() > deadline:
            raise SystemExit("synthetic PostgreSQL did not become ready")
        time.sleep(1)
    # Historical Keycloak runs start-dev on its H2 dev-file store (no KC_DB), so
    # the source has no PostgreSQL keycloak role or database to represent.
    sql = ("CREATE DATABASE devlog_ai OWNER devlog;\n"
           "CREATE EXTENSION IF NOT EXISTS vector;\n")
    run(["exec", "-i", names["postgres"], "psql", "-X", "-h", "127.0.0.1", "-U", "devlog",
         "-d", "postgres", "-v", "ON_ERROR_STOP=1"], input=sql.encode(), check=True)
    run(["stop", "--time", "120", names["postgres"]], check=True)

    # AI Engine: the image's own credential store encrypts the stored credential.
    db_password = secrets.token_hex(32)
    images = pinned_service_images(images_env)
    ai_image = images["AI_ENGINE_IMAGE"]
    run(["run", "--name", names["ai-engine"], *labels(project, "ai-engine", root),
         "-e", f"DEVLOG_CREDENTIAL_ENCRYPTION_KEY={key}",
         "-e", f"DEVLOG_SERVICE_AUTH_SECRET={service_auth}",
         "-v", f"{project}_ai-data:/data", "--entrypoint", "python", ai_image,
         "-c", AI_STORE_SCRIPT, key], check=True)

    run(["run", "--name", names["backend"], *labels(project, "backend", root),
         "-e", f"DEVLOG_SERVICE_AUTH_SECRET={service_auth}",
         "-e", "KEYCLOAK_ISSUER_URI=http://devlog.localhost:18084/realms/devlog",
         # Historical backend database settings (present on the live source
         # contract; synthetic values, never a live host or credential).
         "-e", "DB_URL=jdbc:postgresql://postgres:5432/devlog_ai",
         "-e", "DB_USERNAME=devlog",
         "-e", f"DB_PASSWORD={db_password}",
         "-v", f"{project}_core-workspaces:/var/lib/devlog-ai/workspaces",
         "--entrypoint", "true", images["CORE_IMAGE"]], check=True)
    run(["run", "--name", names["frontend"], *labels(project, "frontend", root),
         "--entrypoint", "true", images["FRONTEND_IMAGE"]], check=True)

    # Keycloak: H2 dev-file data stays in the container writable layer.
    import_dir = root / "keycloak-import" / "import"
    import_dir.mkdir(parents=True)
    realm = import_dir / "devlog-realm.json"
    realm.write_text(json.dumps({"realm": "devlog", "enabled": True}), encoding="utf-8")
    run(["create", "--name", names["keycloak"], *labels(project, "keycloak", root),
         "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=admin",
         "-e", f"KC_BOOTSTRAP_ADMIN_PASSWORD={kc_admin}",
         KEYCLOAK_IMAGE, "start-dev", "--import-realm"], check=True)
    # docker cp of a directory named "import" creates /opt/keycloak/data/import.
    run(["cp", str(import_dir), f"{names['keycloak']}:/opt/keycloak/data/"], check=True)
    run(["start", names["keycloak"]], check=True)
    deadline = time.monotonic() + 300
    while True:
        logs = run(["logs", names["keycloak"]])
        if b"Listening on" in logs.stdout + logs.stderr:
            break
        if time.monotonic() > deadline:
            raise SystemExit("synthetic Keycloak did not finish its import")
        time.sleep(2)
    run(["stop", "--time", "120", names["keycloak"]], check=True)
    return {"project": project, "root": str(root), "containers": names}


def remove(project: str, root: Path) -> None:
    names = [f"{project}-{s}-1" for s in ("postgres", "ai-engine", "backend", "frontend", "keycloak")]
    for name in names:
        run(["rm", "-f", name])
    for vol in ("postgres-data", "ai-data", "core-workspaces"):
        run(["volume", "rm", f"{project}_{vol}"])
    import shutil
    shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    # Usage: synthetic_source.py IMAGES_ENV [PROJECT]
    # Builds a stopped synthetic source and leaves it in place for the rehearsal;
    # removal is a separate, explicit operator action (remove()).
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: synthetic_source.py IMAGES_ENV [PROJECT]")
    images_env = Path(sys.argv[1]).resolve()
    project = sys.argv[2] if len(sys.argv) == 3 else "devlog-rehearsal-" + secrets.token_hex(4)
    fixture_root = Path(os.path.expanduser("~/devlog-standalone/rehearsal-B")) / f"synthetic-{project}"
    fixture_root.parent.mkdir(parents=True, exist_ok=True)
    build(project, fixture_root, images_env)
    descriptor = m.collect_descriptor(project=project)
    m.validate_descriptor(descriptor)
    m.verify_stopped(descriptor, descriptor)
    print(json.dumps({"result": "SYNTHETIC_SOURCE_STOPPED_AND_INVENTORIED",
                      "project": project,
                      "sourceFingerprint": descriptor["sourceFingerprint"],
                      "components": {k: v["state"] for k, v in descriptor["components"].items()}},
                     sort_keys=True))
