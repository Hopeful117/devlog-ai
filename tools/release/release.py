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
MANIFEST_V1 = 1
MANIFEST_V2 = 2
INSTALL_COMPATIBILITY = "fresh-install-linux-amd64-v1"
BUNDLE_SUFFIX = "-linux-amd64.tar.gz"
INFRASTRUCTURE_IMAGES = {
    "postgres": {
        "repository": "pgvector/pgvector:pg17",
        "version": re.compile(r"PostgreSQL 17\.[0-9]+; pgvector 0\.[0-9]+\.[0-9]+"),
    },
    "keycloak": {
        "repository": "quay.io/keycloak/keycloak:26.0",
        "version": re.compile(r"Keycloak 26\.0\.[0-9]+"),
    },
}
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
    for path in (CONFIGURATION, MIGRATIONS, "tools/standalone/infrastructure.json"):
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


def bundle_asset(release_version):
    return f"devlog-install-{release_version}{BUNDLE_SUFFIX}"


def validate_infrastructure(infrastructure):
    require(
        type(infrastructure) is dict and infrastructure.keys() == {"platform", "images"}
        and infrastructure["platform"] == PLATFORM,
        "Invalid standalone infrastructure contract.",
    )
    images = infrastructure["images"]
    require(
        type(images) is dict and images.keys() == set(INFRASTRUCTURE_IMAGES),
        "Both pinned infrastructure images are required.",
    )
    for component, policy in INFRASTRUCTURE_IMAGES.items():
        image = images[component]
        require(
            type(image) is dict
            and image.keys() == {"image", "indexDigest", "version", "platform"}
            and image["platform"] == PLATFORM,
            f"Invalid {component} image identity.",
        )
        require(
            isinstance(image["image"], str)
            and re.fullmatch(rf"{re.escape(policy['repository'])}@sha256:{SHAPE}", image["image"]),
            f"Invalid immutable image reference for {component}.",
        )
        require(
            isinstance(image["indexDigest"], str)
            and re.fullmatch(rf"sha256:{SHAPE}", image["indexDigest"]),
            f"Invalid image-index digest for {component}.",
        )
        require(
            isinstance(image["version"], str) and policy["version"].fullmatch(image["version"]),
            f"Invalid tested upstream version for {component}.",
        )


def validate_bundle_identity(bundle, identity, infrastructure):
    require(
        type(bundle) is dict and bundle.keys() == {
            "asset", "sha256", "sourceSha", "platform", "compatibilityScope", "inventorySha256",
        },
        "Invalid standalone bundle identity.",
    )
    require(bundle["asset"] == bundle_asset(identity["releaseVersion"]),
            "Standalone bundle asset name does not match the release.")
    require(bundle["sourceSha"] == identity["source"]["sha"],
            "Standalone bundle source revision differs from the application artifacts.")
    require(bundle["platform"] == PLATFORM, "Unsupported standalone bundle platform.")
    require(bundle["compatibilityScope"] == INSTALL_COMPATIBILITY,
            "Unsupported standalone compatibility scope.")
    require(isinstance(bundle["sha256"], str) and re.fullmatch(SHAPE, bundle["sha256"]),
            "Invalid standalone bundle checksum.")
    require(isinstance(bundle["inventorySha256"], str) and re.fullmatch(SHAPE, bundle["inventorySha256"]),
            "Invalid standalone inventory checksum.")
    validate_infrastructure(infrastructure)


def create_v2_inventory(directory, identity):
    inventory = create_inventory(directory, identity)
    metadata = read_json(directory / "bundle.json")
    require(
        type(metadata) is dict and metadata.keys() == {"bundle", "infrastructure"},
        "Invalid standalone build metadata.",
    )
    validate_bundle_identity(metadata["bundle"], identity, metadata["infrastructure"])
    bundle_path = directory / metadata["bundle"]["asset"]
    require(bundle_path.is_file(), "Standalone bundle asset is missing.")
    require(file_sha256(bundle_path) == metadata["bundle"]["sha256"],
            "Standalone bundle digest does not match build metadata.")
    return {
        **inventory,
        "standalone": metadata["bundle"],
        "infrastructure": metadata["infrastructure"],
    }


def validate_v2_inventory(inventory, identity):
    require(
        type(inventory) is dict
        and inventory.keys() == {"images", "mcp", "standalone", "infrastructure"},
        "Invalid v2 artifact inventory.",
    )
    validate_inventory({"images": inventory["images"], "mcp": inventory["mcp"]}, identity)
    validate_bundle_identity(inventory["standalone"], identity, inventory["infrastructure"])
    digests = [reference.partition("@sha256:")[2] for reference in inventory["images"].values()]
    for image in inventory["infrastructure"]["images"].values():
        digests.extend((image["image"].partition("@sha256:")[2], image["indexDigest"][7:]))
    require(len(digests) == len(set(digests)),
            "Release components unexpectedly share an image or index digest.")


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
    if "standalone" in inventory:
        expected[inventory["standalone"]["asset"]] = inventory["standalone"]["sha256"]
    return expected


def write_attestation_inputs(directory, inventory, identity):
    if "standalone" in inventory:
        validate_v2_inventory(inventory, identity)
    else:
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


def verify_artifacts(inventory, directory, identity, infrastructure=None):
    if "standalone" in inventory:
        if infrastructure is not None:
            inventory = {**inventory, "infrastructure": infrastructure}
        validate_v2_inventory(inventory, identity)
        bundle = inventory["standalone"]
        require((directory / bundle["asset"]).is_file(), "Standalone bundle artifact is missing.")
        require(file_sha256(directory / bundle["asset"]) == bundle["sha256"],
                "Standalone bundle failed SHA-256 verification.")
    else:
        validate_inventory(inventory, identity)
    check_jar({"mcp": inventory["mcp"]}, directory)
    for name, digest in subjects(inventory).items():
        if name == JAR or (inventory.get("standalone") and name == inventory["standalone"]["asset"]):
            artifact = directory / name
        else:
            artifact = f"oci://{name}@sha256:{digest}"
        verify_attestation(identity, name, digest, artifact)


def manifest_for(identity, inventory):
    validate_inventory(inventory, identity)
    revision = identity["source"]
    root = f"https://github.com/{revision['repository']}"
    return {
        "manifestSchemaVersion": MANIFEST_V1,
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


def manifest_v2_for(identity, inventory):
    validate_v2_inventory(inventory, identity)
    manifest = manifest_for(identity, {"images": inventory["images"], "mcp": inventory["mcp"]})
    manifest["manifestSchemaVersion"] = MANIFEST_V2
    manifest["artifacts"]["standalone"] = inventory["standalone"]
    manifest["infrastructure"] = inventory["infrastructure"]
    asset = inventory["standalone"]["asset"]
    digest = inventory["standalone"]["sha256"]
    manifest["provenance"]["attestations"][asset] = (
        f"https://api.github.com/repos/{identity['source']['repository']}/attestations/sha256:{digest}"
    )
    return manifest


def validate_manifest(manifest, identity):
    require(type(manifest) is dict and type(manifest.get("manifestSchemaVersion")) is int,
            "Unsupported release manifest schema.")
    if manifest["manifestSchemaVersion"] == MANIFEST_V1:
        expected = manifest_for(identity, manifest["artifacts"])
    elif manifest["manifestSchemaVersion"] == MANIFEST_V2:
        require(
            type(manifest.get("artifacts")) is dict
            and manifest["artifacts"].keys() == {"images", "mcp", "standalone"}
            and "infrastructure" in manifest,
            "Incomplete v2 standalone manifest.",
        )
        inventory = {
            "images": manifest["artifacts"]["images"],
            "mcp": manifest["artifacts"]["mcp"],
            "standalone": manifest["artifacts"]["standalone"],
            "infrastructure": manifest["infrastructure"],
        }
        validate_v2_inventory(inventory, identity)
        expected = manifest_v2_for(identity, inventory)
    else:
        raise ReleaseError("Unsupported release manifest schema.")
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
        inventory = create_v2_inventory(directory, identity)
        check_jar(inventory, directory)
        scan_candidate(directory, inventory, identity)
        from check_content import scan_install_bundle
        scan_install_bundle(directory / inventory["standalone"]["asset"], inventory["standalone"])
        write_json(directory / "inventory.json", inventory)
        print("Exact application and standalone artifact inventory and content checks passed.")
    elif args.operation == "attestation-inputs":
        write_attestation_inputs(directory, read_json(directory / "inventory.json"), identity)
    elif args.operation == "verify-artifacts":
        manifest = read_verified_manifest(directory, identity)
        verify_artifacts(manifest["artifacts"], directory, identity, manifest.get("infrastructure"))
    elif args.operation == "verify-staged":
        verify_artifacts(read_json(directory / "inventory.json"), directory, identity)
    elif args.operation == "manifest":
        write_json(directory / MANIFEST, manifest_v2_for(identity, read_json(directory / "inventory.json")))
    else:
        manifest = read_verified_manifest(directory, identity)
        check_jar({"mcp": manifest["artifacts"]["mcp"]}, directory)
        if manifest["manifestSchemaVersion"] == MANIFEST_V2:
            bundle = manifest["artifacts"]["standalone"]
            require((directory / bundle["asset"]).is_file()
                    and file_sha256(directory / bundle["asset"]) == bundle["sha256"],
                    "Standalone bundle failed SHA-256 verification.")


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
