"""Verify provider-free runtime on a fresh isolated network, without building images."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

from release import (
    JAR, PLATFORM, ReleaseError, check_jar, read_json, release_identity,
    require, validate_v2_inventory, validate_v3_inventory,
)

# Reuse the read-only STDIO probe. Do not invoke the install/reload commands.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.devlog_mcp.deploy import DeployError, probe


FIXTURE = Path(__file__).with_name("smoke.compose.yml").resolve()


def docker(arguments, *, stage, env=None, timeout=300):
    result = subprocess.run(
        ["docker", *arguments], capture_output=True, env=env, timeout=timeout, check=False,
    )
    require(result.returncode == 0, stage)
    return result.stdout.decode().strip()


def runtime(images, infrastructure, jar, *, pull=True, source_sha=None):
    upstream = {name: item["image"] for name, item in infrastructure["images"].items()}
    for image in [*images.values(), *upstream.values()]:
        if pull:
            docker(["pull", "--platform", PLATFORM, image], stage="Remote smoke image pull failed.")
        platform, _, config_id = docker(
            ["image", "inspect", "--format", "{{.Os}}/{{.Architecture}} {{.Id}}", image],
            stage="Smoke image unavailable locally.",
        ).partition(" ")
        require(platform == PLATFORM, "A smoke image is not Linux/amd64.")
        print(f"Smoke image: {image} ({platform}, config {config_id})", flush=True)

    keycloak_version = docker(
        ["run", "--rm", "--platform", PLATFORM, "--entrypoint",
         "/opt/keycloak/bin/kc.sh", upstream["keycloak"], "--version"],
        stage="Cannot verify the pinned Keycloak image version.",
    )
    require(infrastructure["images"]["keycloak"]["version"] in keycloak_version,
            "Pinned Keycloak image version differs from the release contract.")

    if source_sha is not None:
        for component, image in images.items():
            revision = docker(
                ["image", "inspect", "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}', image],
                stage="Cannot inspect source revision label.",
            )
            require(revision == source_sha, f"Source revision label mismatch for {component}.")

    project = f"devlog-release-smoke-{secrets.token_hex(8)}"
    with tempfile.TemporaryDirectory(prefix=project) as directory:
        realm = Path(directory) / "realm.json"
        realm.write_text('{"realm":"release-smoke","enabled":true}\n')
        # A non-root identity-provider container needs access to its non-secret fixture.
        realm.chmod(0o644)
        env = {
            **os.environ,
            "SMOKE_POSTGRES_IMAGE": upstream["postgres"],
            "SMOKE_KEYCLOAK_IMAGE": upstream["keycloak"],
            "SMOKE_CORE_IMAGE": images["core"],
            "SMOKE_AI_ENGINE_IMAGE": images["ai-engine"],
            "SMOKE_FRONTEND_IMAGE": images["frontend"],
            "SMOKE_REALM": str(realm),
            "SMOKE_DB_PASSWORD": secrets.token_hex(24),
            "SMOKE_SERVICE_SECRET": secrets.token_hex(32),
            "SMOKE_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        }
        compose = ["compose", "--env-file", "/dev/null", "-p", project, "-f", str(FIXTURE)]

        def action(*args):
            return docker([*compose, *args], stage=f"Isolated Compose {args[0]} failed.", env=env)

        print(f"Isolated smoke project: {project}", flush=True)
        try:
            action("up", "-d", "--wait", "--wait-timeout", "90", "--no-build", "--pull", "never",
                   "postgres", "keycloak", "ai-engine")
            postgres_version = action(
                "exec", "-T", "postgres", "psql", "-U", "release_smoke", "-d", "release_smoke",
                "-Atc", "SELECT version(); SELECT default_version FROM pg_available_extensions WHERE name='vector';",
            )
            require("PostgreSQL 17.12" in postgres_version and "0.8.7" in postgres_version,
                    "Pinned PostgreSQL/pgvector versions differ from the tested release contract.")
            expect_http(compose, env, "AI Engine capability health", "http://localhost:8000/health", 200, {
                "status": "healthy", "generationCapability": "NOT_CONFIGURED",
                "embeddingCapability": "NOT_CONFIGURED", "chatgptEnrollment": "NOT_CONFIGURED",
            })
            expect_http(compose, env, "provider-independent configuration read",
                        "http://localhost:8000/api/v1/embeddings/configuration", 200,
                        {"configured_provider": None, "credential_configured": False})
            expect_http(compose, env, "test OIDC discovery",
                        "http://keycloak:8080/realms/release-smoke/.well-known/openid-configuration", 200,
                        {"issuer": "http://keycloak:8080/realms/release-smoke"})
            action("up", "-d", "--no-build", "--pull", "never", "backend")
            expect_http(compose, env, "Core health from AI Engine", "http://backend:8080/actuator/health",
                        200, {"status": "UP"})
            action("up", "-d", "--no-build", "--pull", "never", "frontend")
            expect_http(compose, env, "Frontend HTML", "http://frontend:8080/", 200, "<html")
            expect_http(
                compose, env, "Frontend reverse proxy to Keycloak",
                "http://frontend:8080/realms/release-smoke/.well-known/openid-configuration",
                200, {"issuer": "http://keycloak:8080/realms/release-smoke"},
            )
            expect_http(compose, env, "Frontend → Core authenticated boundary",
                        "http://frontend:8080/api/v1/projects", 401)
            verify_stdio(images["core"], jar, f"{project}-mcp")
        finally:
            action("down", "--volumes", "--timeout", "5")


HTTP_PROBE = """
import json, sys, time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

url, status, expected = sys.argv[1:]
expected = json.loads(expected)
deadline = time.monotonic() + 100
while time.monotonic() < deadline:
    try:
        with urlopen(url, timeout=3) as response:
            if response.status == int(status):
                body = response.read().decode()
                if expected is None or (isinstance(expected, str) and expected in body):
                    sys.exit(0)
                if isinstance(expected, dict):
                    observed = json.loads(body)
                    if isinstance(observed, dict) and expected.items() <= observed.items():
                        sys.exit(0)
    except HTTPError as error:
        if error.code == int(status) and expected is None:
            sys.exit(0)
    except (URLError, ValueError, TimeoutError):
        pass
    time.sleep(1)
sys.exit(1)
"""


def expect_http(compose, env, name, url, status, expected=None):
    docker(
        [*compose, "exec", "-T", "ai-engine", "python", "-c", HTTP_PROBE, url, str(status), json.dumps(expected)],
        stage=f"Provider-free probe failed: {name}.", env=env, timeout=110,
    )
    print(f"Passed: {name}", flush=True)


def verify_stdio(image, jar, container):
    command = [
        "docker", "run", "--rm", "--name", container, "-i", "--network", "none",
        "--platform", PLATFORM, "--pull", "never", "--entrypoint", "java",
        "--mount", f"type=bind,src={jar.resolve()},dst=/tmp/devlog-mcp.jar,readonly",
        image, "-jar", "/tmp/devlog-mcp.jar",
    ]
    try:
        result = probe(jar, timeout=90, command=command)
        require("get_engineering_context" in result["tools"], "MCP STDIO tool discovery failed.")
    except DeployError as error:
        raise ReleaseError("MCP STDIO initialization or tool listing failed.") from error
    finally:
        # The probe may terminate the Docker client before the ephemeral container exits.
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=30, check=False)
    print("Passed: MCP STDIO initialize and tools/list (no tool execution).", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    identity = release_identity()
    inventory = read_json(args.directory / "inventory.json")
    if "deploymentManager" in inventory:
        validate_v3_inventory(inventory, identity)
    else:
        validate_v2_inventory(inventory, identity)
    check_jar(inventory, args.directory)
    runtime(inventory["images"], inventory["infrastructure"], args.directory / JAR,
            source_sha=identity["source"]["sha"])


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        sys.exit(str(error))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        sys.exit("Isolated smoke could not complete: required artifact, response or tooling unavailable.")
