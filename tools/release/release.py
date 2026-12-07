"""Deterministic manifest and verification policy for the DevLog release workflow."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import zipfile

from check_content import ContentError, scan_candidate
from ghcr import COMPONENTS, REPOSITORY, image_name


WORKFLOW = ".github/workflows/release.yml"
PREDICATE_TYPE = "https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1"
JAR = "devlog-mcp.jar"
CHECKSUM = JAR + ".sha256"
MANIFEST = "release-manifest.json"
PLATFORM = "linux/amd64"
CONFIGURATION = (
    "docs/stories/0291-configuration-surface-reduction-validation/standard-installation-contract.md"
)
MIGRATIONS = "backend/src/main/resources/db/migration"
SHAPE = r"[0-9a-f]{64}"
NUMBER = r"(?:0|[1-9][0-9]*)"
PRERELEASE_ID = rf"(?:{NUMBER}|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
RC_VERSION = re.compile(
    rf"v{NUMBER}\.{NUMBER}\.{NUMBER}-{PRERELEASE_ID}(?:\.{PRERELEASE_ID})*"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)


class ReleaseError(ValueError):
    """A fixed diagnostic safe to print in a workflow log."""


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def validate_request(version, source_sha):
    require(len(version) <= 128 and RC_VERSION.fullmatch(version), "Expected a v-prefixed SemVer prerelease.")
    require(re.fullmatch(r"[0-9a-f]{40}", source_sha), "Expected the full lowercase Git SHA.")


def run(command, *, stage, cwd=None):
    result = subprocess.run(command, cwd=cwd, capture_output=True, timeout=300, check=False)
    require(result.returncode == 0, stage)
    return result.stdout


def authorize_source(directory, source_sha, workflow_sha):
    head = run(["git", "rev-parse", "HEAD"], cwd=directory, stage="Cannot resolve dispatch checkout.").decode().strip()
    require(head == workflow_sha, "Dispatch checkout does not match the signing workflow revision.")
    run(
        ["git", "merge-base", "--is-ancestor", source_sha, workflow_sha],
        cwd=directory,
        stage="Source SHA is absent or not in the authorized main dispatch history.",
    )
    run(
        ["git", "merge-base", "--is-ancestor", source_sha, "refs/remotes/origin/main"],
        cwd=directory,
        stage="Source SHA is absent from fetched origin/main.",
    )
    for path in (CONFIGURATION, MIGRATIONS):
        run(["git", "cat-file", "-e", f"{source_sha}:{path}"], cwd=directory,
            stage="Source revision lacks a required configuration or migration reference.")


def release_identity():
    version = os.environ["RELEASE_VERSION"]
    source_sha = os.environ["SOURCE_SHA"]
    validate_request(version, source_sha)
    repository = os.environ["GITHUB_REPOSITORY"]
    require(repository == REPOSITORY, "Invalid release repository identity.")
    workflow_sha = os.environ["GITHUB_WORKFLOW_SHA"]
    require(re.fullmatch(r"[0-9a-f]{40}", workflow_sha), "Invalid signing workflow SHA.")
    run_id = positive_integer(os.environ["GITHUB_RUN_ID"])
    attempt = positive_integer(os.environ["GITHUB_RUN_ATTEMPT"])
    return {
        "releaseVersion": version,
        "source": {"repository": repository, "sha": source_sha},
        "workflow": {"path": WORKFLOW, "sha": workflow_sha, "runId": run_id, "attempt": attempt},
    }


def positive_integer(value):
    require(re.fullmatch(r"[1-9][0-9]{0,18}", value), "Invalid workflow run or attempt number.")
    return int(value)


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def read_json(path):
    def unique_keys(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "JSON contains a duplicate key.")
        return result

    return json.loads(path.read_text(), object_pairs_hook=unique_keys)


def create_inventory(directory, identity):
    images = {}
    for component in COMPONENTS:
        digest = (directory / f"{component}.digest").read_text().strip()
        name = image_name(identity["source"]["repository"], component)
        images[component] = f"{name}@{digest}"
    digest = file_sha256(directory / JAR)
    inventory = {"images": images, "mcp": {"asset": JAR, "sha256": digest}}
    validate_inventory(inventory, identity)
    return inventory


def validate_inventory(inventory, identity):
    require(type(inventory) is dict and inventory.keys() == {"images", "mcp"}, "Invalid artifact inventory.")
    images = inventory["images"]
    require(type(images) is dict and images.keys() == set(COMPONENTS), "All three OCI images are required.")
    repository = identity["source"]["repository"]
    for component, reference in images.items():
        name = image_name(repository, component)
        require(
            isinstance(reference, str) and re.fullmatch(rf"{re.escape(name)}@sha256:{SHAPE}", reference),
            f"Missing or invalid OCI digest reference for {component}.",
        )
    require(len({ref.partition("@")[2] for ref in images.values()}) == len(COMPONENTS),
            "The component images unexpectedly share a digest.")
    mcp = inventory["mcp"]
    require(type(mcp) is dict and mcp.keys() == {"asset", "sha256"} and mcp["asset"] == JAR,
            "Missing or invalid MCP JAR identity.")
    require(isinstance(mcp["sha256"], str) and re.fullmatch(SHAPE, mcp["sha256"]), "Invalid MCP SHA-256.")


def subjects(inventory):
    expected = {}
    for reference in inventory["images"].values():
        name, digest = reference.split("@sha256:")
        expected[name] = digest
    expected[JAR] = inventory["mcp"]["sha256"]
    return expected


def write_attestation_inputs(directory, inventory, identity):
    validate_inventory(inventory, identity)
    write_json(directory / "predicate.json", identity)
    (directory / "subjects.sha256").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in subjects(inventory).items())
    )


def check_jar(inventory, directory):
    digest = inventory["mcp"]["sha256"]
    require((directory / CHECKSUM).read_text() == f"{digest}  {JAR}\n", "MCP checksum asset does not match.")
    require(file_sha256(directory / JAR) == digest, "Downloaded MCP JAR failed SHA-256 verification.")


def matches_attestation(results, predicate, name, digest):
    for result in results:
        statement = result["verificationResult"]["statement"]
        if statement["predicateType"] == PREDICATE_TYPE and statement["predicate"] == predicate:
            if {"name": name, "digest": {"sha256": digest}} in statement["subject"]:
                return True
    return False


def verify_attestation(identity, name, digest, artifact):
    workflow = identity["workflow"]
    repository = identity["source"]["repository"]
    output = run(
        [
            "gh", "attestation", "verify", str(artifact), "--repo", repository,
            "--signer-workflow", f"{repository}/{WORKFLOW}", "--signer-digest", workflow["sha"],
            "--source-ref", "refs/heads/main", "--source-digest", workflow["sha"],
            "--deny-self-hosted-runners", "--predicate-type", PREDICATE_TYPE, "--format", "json",
        ],
        stage="GitHub attestation verification unavailable or failed for a required subject.",
    )
    require(matches_attestation(json.loads(output), identity, name, digest),
            "Verified attestation does not bind the required subject, source SHA and run.")


def verify_artifacts(inventory, directory, identity):
    validate_inventory(inventory, identity)
    check_jar(inventory, directory)
    for name, digest in subjects(inventory).items():
        artifact = directory / JAR if name == JAR else f"oci://{name}@sha256:{digest}"
        verify_attestation(identity, name, digest, artifact)


def manifest_for(identity, inventory):
    validate_inventory(inventory, identity)
    revision = identity["source"]
    root = f"https://github.com/{revision['repository']}"
    return {
        "manifestSchemaVersion": 1,
        **identity,
        "artifacts": inventory,
        "validatedPlatforms": [PLATFORM],
        "provenance": {
            "policy": "github-hosted-release-workflow-v1",
            "predicateType": PREDICATE_TYPE,
            "attestations": {
                name: f"https://api.github.com/repos/{revision['repository']}/attestations/sha256:{digest}"
                for name, digest in subjects(inventory).items()
            },
            "run": f"{root}/actions/runs/{identity['workflow']['runId']}/attempts/{identity['workflow']['attempt']}",
        },
        "contracts": {
            "configuration": f"{root}/blob/{revision['sha']}/{CONFIGURATION}",
            "migrations": f"{root}/tree/{revision['sha']}/{MIGRATIONS}",
        },
        "validation": {
            "mcpJava": 21,
            "verified": ["shared-quality", "provider-free-runtime-smoke", "mcp-stdio-smoke"],
            "compatibility": "same-release-components-on-fresh-test-database",
        },
    }


def validate_manifest(manifest, identity):
    expected = manifest_for(identity, manifest["artifacts"])
    # Canonical serialization also distinguishes booleans from integers.
    require(json.dumps(manifest, sort_keys=True) == json.dumps(expected, sort_keys=True),
            "Manifest does not match the exact release identity, schema, contracts and validation scope.")


def read_verified_manifest(directory, identity):
    manifest_path = directory / MANIFEST
    manifest = read_json(manifest_path)
    validate_manifest(manifest, identity)
    verify_attestation(identity, MANIFEST, file_sha256(manifest_path), manifest_path)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(
        "preflight", "check-built", "attestation-inputs", "verify-staged", "verify-artifacts",
        "manifest", "verify-manifest",
    ))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory
    identity = release_identity()

    if args.operation == "preflight":
        require(os.environ["GITHUB_REF"] == "refs/heads/main", "Dispatch the workflow on main.")
        require(identity["workflow"]["attempt"] == 1, "Use a fresh dispatch, not a workflow rerun.")
        require(identity["releaseVersion"] != "v0.4.0-rc.1", "This historical release version is retired.")
        authorize_source(directory, identity["source"]["sha"], identity["workflow"]["sha"])
    elif args.operation == "check-built":
        inventory = create_inventory(directory, identity)
        check_jar(inventory, directory)
        scan_candidate(directory, inventory, identity)
        write_json(directory / "inventory.json", inventory)
        print("Exact four-artifact inventory and candidate content checks passed.")
    elif args.operation == "attestation-inputs":
        write_attestation_inputs(directory, read_json(directory / "inventory.json"), identity)
    elif args.operation == "verify-artifacts":
        manifest = read_verified_manifest(directory, identity)
        verify_artifacts(manifest["artifacts"], directory, identity)
    elif args.operation == "verify-staged":
        verify_artifacts(read_json(directory / "inventory.json"), directory, identity)
    elif args.operation == "manifest":
        write_json(directory / MANIFEST, manifest_for(identity, read_json(directory / "inventory.json")))
    else:
        manifest = read_verified_manifest(directory, identity)
        check_jar(manifest["artifacts"], directory)


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        sys.exit(f"Release validation blocked: {error}")
    except ContentError as error:
        sys.exit(f"Candidate content blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError,
            RuntimeError, tarfile.TarError, zipfile.BadZipFile, subprocess.TimeoutExpired):
        sys.exit("Release validation blocked: required input, tooling or verification data unavailable or invalid.")
