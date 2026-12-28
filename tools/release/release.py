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
from development_candidate import (
    PASSING, RATE_LIMITED, SETUP, SIGNATURE_REPORT, SignatureFailure, explain_signature_failure, signature_checks,
)
from ghcr import COMPONENTS, REPOSITORY, image_name


WORKFLOW = ".github/workflows/release.yml"
# A continuation attests with its own workflow identity; it never claims the origin signer.
CONTINUE_WORKFLOW = ".github/workflows/release-continue.yml"
CONTINUATION_PREDICATE = "https://github.com/Hopeful117/devlog-ai/attestations/release-continuation/v1"
PREDICATE_TYPE = "https://github.com/Hopeful117/devlog-ai/attestations/release-build/v1"
JAR = "devlog-mcp.jar"
CHECKSUM = JAR + ".sha256"
MANIFEST = "release-manifest.json"
PLATFORM = "linux/amd64"
MANIFEST_V1 = 1
MANIFEST_V2 = 2
MANIFEST_V3 = 3
MAX_COMPATIBILITY_PAIRS = 8
CANDIDATE_CHECKS = (
    "source-identity-and-health", "verified-quiescent-backup", "target-identity-and-health",
    "migration-fingerprints", "authoritative-state-preserved",
)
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


class SignatureUnavailable(ReleaseError):
    """The check could not be made. This says nothing about the signature itself."""


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def validate_request(version, source_sha):
    require(len(version) <= 128 and RC_VERSION.fullmatch(version), "Expected a v-prefixed SemVer prerelease.")
    require(re.fullmatch(r"[0-9a-f]{40}", source_sha), "Expected the full lowercase Git SHA.")


def run(command, *, stage, cwd=None):
    if command[:3] == ["gh", "attestation", "verify"]:
        try:
            return signature_checks.run(command, Path(command[3].split("@", 1)[0]).name, timeout=300)
        except SignatureFailure as error:
            unavailable = error.category in (PASSING, RATE_LIMITED, SETUP)
            raise (SignatureUnavailable if unavailable else ReleaseError)(f"{stage} {error}") from error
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
    """Identity of the ORIGINAL build. A continuation names that build explicitly and never its own run."""
    version = os.environ["RELEASE_VERSION"]
    source_sha = os.environ["SOURCE_SHA"]
    validate_request(version, source_sha)
    repository = os.environ["GITHUB_REPOSITORY"]
    require(repository == REPOSITORY, "Invalid release repository identity.")
    if "RELEASE_ORIGIN_RUN_ID" in os.environ:
        workflow_sha = os.environ["RELEASE_ORIGIN_WORKFLOW_SHA"]
        run_id = positive_integer(os.environ["RELEASE_ORIGIN_RUN_ID"])
        attempt = positive_integer(os.environ["RELEASE_ORIGIN_ATTEMPT"])
        require(attempt == 1, "Only the first attempt of an origin run can be a release origin.")
    else:
        workflow_sha = os.environ["GITHUB_WORKFLOW_SHA"]
        run_id = positive_integer(os.environ["GITHUB_RUN_ID"])
        attempt = positive_integer(os.environ["GITHUB_RUN_ATTEMPT"])
    require(re.fullmatch(r"[0-9a-f]{40}", workflow_sha), "Invalid signing workflow SHA.")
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


def create_v3_inventory(directory, identity):
    base = create_v2_inventory(directory, identity)
    manager_metadata = read_json(directory / "deployment-manager.json")
    require(type(manager_metadata) is dict and manager_metadata.keys() == {"asset", "sha256"},
            "Invalid deployment-manager build metadata.")
    manager_path = directory / manager_metadata["asset"]
    require(manager_path.is_file() and file_sha256(manager_path) == manager_metadata["sha256"],
            "Deployment-manager package failed its build digest check.")
    report_name = f"devlog-compatibility-{identity['releaseVersion']}.json"
    inventory = {**base, "deploymentManager": manager_metadata}
    report_path = directory / report_name
    write_json(report_path, compatibility_report(identity, inventory, []))
    inventory["compatibilityReport"] = {"asset": report_name, "sha256": file_sha256(report_path)}
    return inventory


def target_artifact_digests(inventory):
    return {
        **{name: ref.partition("@sha256:")[2] for name, ref in inventory["images"].items()},
        "mcpSha256": inventory["mcp"]["sha256"],
        "standaloneSha256": inventory["standalone"]["sha256"],
        "deploymentManagerSha256": inventory["deploymentManager"]["sha256"],
        **{f"{name}ImageSha256": item["image"].partition("@sha256:")[2]
           for name, item in inventory["infrastructure"]["images"].items()},
    }


def compatibility_report(identity, inventory, observed_pairs):
    return {
        "schemaVersion": 1,
        "targetReleaseVersion": identity["releaseVersion"],
        "targetSourceSha": identity["source"]["sha"],
        "targetArtifacts": target_artifact_digests(inventory),
        "pairs": observed_pairs,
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


def validate_v3_inventory(inventory, identity):
    require(
        type(inventory) is dict and inventory.keys() == {
            "images", "mcp", "standalone", "infrastructure",
            "deploymentManager", "compatibilityReport",
        },
        "Invalid v3 artifact inventory.",
    )
    validate_v2_inventory(
        {key: inventory[key] for key in ("images", "mcp", "standalone", "infrastructure")},
        identity,
    )
    for key in ("deploymentManager", "compatibilityReport"):
        asset = inventory[key]
        require(type(asset) is dict and asset.keys() == {"asset", "sha256"},
                f"Invalid {key} asset identity.")
        expected = (
            f"devlog-deploy-{identity['releaseVersion']}.tar.gz"
            if key == "deploymentManager"
            else f"devlog-compatibility-{identity['releaseVersion']}.json"
        )
        require(asset["asset"] == expected and isinstance(asset["sha256"], str)
                and re.fullmatch(SHAPE, asset["sha256"]),
                f"Invalid {key} asset name or checksum.")


def validate_compatibility_contract(contract, inventory):
    require(type(contract) is dict and contract.keys() == {"schemaVersion", "pairs"}
            and type(contract["schemaVersion"]) is int and contract["schemaVersion"] == 1,
            "Invalid compatibility contract schema.")
    pairs = contract["pairs"]
    require(type(pairs) is list and len(pairs) <= MAX_COMPATIBILITY_PAIRS,
            "Compatibility contract exceeds its bounded pair limit.")
    seen_digests = set()
    seen_versions = set()
    for pair in pairs:
        require(type(pair) is dict and pair.keys() == {
            "source", "configuration", "secretContractSha256", "migration", "evidence",
        }, "Invalid exact-pair compatibility declaration.")
        source = pair["source"]
        require(type(source) is dict and source.keys() == {
            "manifestSha256", "releaseVersion", "sourceSha", "artifacts",
        }, "Invalid compatibility source identity.")
        for field in ("manifestSha256",):
            require(isinstance(source[field], str) and re.fullmatch(SHAPE, source[field]),
                    "Invalid source manifest digest.")
        require(isinstance(source["releaseVersion"], str)
                and RC_VERSION.fullmatch(source["releaseVersion"])
                and isinstance(source["sourceSha"], str)
                and re.fullmatch(r"[0-9a-f]{40}", source["sourceSha"]),
                "Invalid source release identity.")
        require(type(source["artifacts"]) is dict and source["artifacts"].keys() == {
            "core", "ai-engine", "frontend", "mcpSha256", "standaloneSha256",
            "postgresImageSha256", "keycloakImageSha256",
        }, "Compatibility source artifact identities are incomplete.")
        for digest in source["artifacts"].values():
            require(isinstance(digest, str) and re.fullmatch(SHAPE, digest),
                    "Invalid compatibility source artifact digest.")
        require(source["manifestSha256"] not in seen_digests
                and source["releaseVersion"] not in seen_versions,
                "Duplicate compatibility source pair.")
        seen_digests.add(source["manifestSha256"])
        seen_versions.add(source["releaseVersion"])
        configuration = pair["configuration"]
        require(type(configuration) is dict and configuration.keys() == {"sourceSha256", "targetSha256"}
                 and all(isinstance(value, str) and re.fullmatch(SHAPE, value)
                         for value in configuration.values())
                 and configuration["sourceSha256"] == configuration["targetSha256"],
                 "Invalid configuration compatibility contract.")
        require(isinstance(pair["secretContractSha256"], str)
                and re.fullmatch(SHAPE, pair["secretContractSha256"]),
                "Invalid secret compatibility contract.")
        migration = pair["migration"]
        require(type(migration) is dict and migration.keys() == {
            "sourceFingerprint", "targetFingerprint",
        } and all(isinstance(value, str) and re.fullmatch(SHAPE, value)
                  for value in migration.values()),
                "Invalid migration-state compatibility fingerprints.")
        evidence = pair["evidence"]
        require(type(evidence) is dict and evidence.keys() == {"asset", "sha256"}
                and evidence == inventory["compatibilityReport"],
                "Compatibility test evidence does not match the attested report asset.")


def validate_compatibility_report(report, contract, inventory, identity):
    require(type(report) is dict and report.keys() == {
        "schemaVersion", "targetReleaseVersion", "targetSourceSha",
        "targetArtifacts", "pairs",
    } and type(report["schemaVersion"]) is int and report["schemaVersion"] == 1,
        "Invalid digest-bound compatibility test report.")
    require(report["targetReleaseVersion"] == identity["releaseVersion"]
            and report["targetSourceSha"] == identity["source"]["sha"],
            "Compatibility report target release identity mismatch.")
    require(report["targetArtifacts"] == target_artifact_digests(inventory),
            "Compatibility report does not bind the exact target artifacts.")
    report_pairs = report["pairs"]
    require(type(report_pairs) is list and len(report_pairs) == len(contract["pairs"]),
            "Compatibility report pair count mismatch.")
    expected_pairs = []
    for pair in contract["pairs"]:
        source = pair["source"]
        expected_pairs.append({
            "sourceManifestSha256": source["manifestSha256"],
            "sourceReleaseVersion": source["releaseVersion"],
            "sourceSha": source["sourceSha"],
            "sourceArtifacts": source["artifacts"],
            "configuration": pair["configuration"],
            "secretContractSha256": pair["secretContractSha256"],
            "migration": pair["migration"],
            "result": "PASS",
            "checks": list(CANDIDATE_CHECKS),
        })
    require(report_pairs == expected_pairs,
             "Compatibility report does not contain passing evidence for every declared exact pair.")


def compatibility_from_report(directory, inventory, identity):
    validate_v3_inventory(inventory, identity)
    evidence = inventory["compatibilityReport"]
    path = directory / evidence["asset"]
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 64 * 1024
            and file_sha256(path) == evidence["sha256"],
            "Compatibility report asset failed size or SHA-256 verification.")
    report = read_json(path)
    require(type(report) is dict and type(report.get("pairs")) is list
            and len(report["pairs"]) <= MAX_COMPATIBILITY_PAIRS,
            "Compatibility report exceeds its bounded pair limit.")
    contract = {"schemaVersion": 1, "pairs": [{
        "source": {"manifestSha256": result["sourceManifestSha256"],
                   "releaseVersion": result["sourceReleaseVersion"],
                   "sourceSha": result["sourceSha"], "artifacts": result["sourceArtifacts"]},
        "configuration": result["configuration"],
        "secretContractSha256": result["secretContractSha256"],
        "migration": result["migration"],
        "evidence": evidence,
    } for result in report["pairs"]]}
    validate_compatibility_contract(contract, inventory)
    validate_compatibility_report(report, contract, inventory, identity)
    return contract


def manifest_v3_for(identity, inventory, compatibility):
    validate_v3_inventory(inventory, identity)
    validate_compatibility_contract(compatibility, inventory)
    require(all(pair["source"]["releaseVersion"] != identity["releaseVersion"]
                for pair in compatibility["pairs"]),
            "An upgrade pair requires different source and target releases.")
    base_inventory = {
        key: inventory[key] for key in (
            "images", "mcp", "standalone", "infrastructure",
        )
    }
    manifest = manifest_v2_for(identity, base_inventory)
    manifest["manifestSchemaVersion"] = MANIFEST_V3
    manifest["artifacts"]["deploymentManager"] = inventory["deploymentManager"]
    manifest["artifacts"]["compatibilityReport"] = inventory["compatibilityReport"]
    for key in ("deploymentManager", "compatibilityReport"):
        asset = inventory[key]["asset"]
        digest = inventory[key]["sha256"]
        manifest["provenance"]["attestations"][asset] = (
            f"https://api.github.com/repos/{identity['source']['repository']}/attestations/sha256:{digest}"
        )
    manifest["upgradeCompatibility"] = compatibility
    return manifest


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
    for key in ("deploymentManager", "compatibilityReport"):
        if key in inventory:
            expected[inventory[key]["asset"]] = inventory[key]["sha256"]
    return expected


def write_attestation_inputs(directory, inventory, identity):
    if "deploymentManager" in inventory:
        compatibility = compatibility_from_report(directory, inventory, identity)
        manifest_v3_for(identity, inventory, compatibility)
    elif "standalone" in inventory:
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


def bundled_attestation(artifact, digest):
    """An attestation bundle stored beside a file artifact (attestations/<digest>.jsonl), or None.

    The bundle is verified cryptographically by gh with the same policy as a fetched attestation, so
    using it removes the online lookup without trusting the file's location or name.
    """
    if not isinstance(artifact, Path):
        return None
    candidate = artifact.parent / "attestations" / f"{digest}.jsonl"
    if candidate.is_symlink() or not candidate.is_file():
        return None
    return candidate


def verify_attestation(identity, name, digest, artifact, bundle=None):
    workflow = identity["workflow"]
    repository = identity["source"]["repository"]
    source = [str(bundle)] if bundle is not None else []
    output = run(
        [
            "gh", "attestation", "verify", str(artifact), "--repo", repository,
            "--signer-workflow", f"{repository}/{WORKFLOW}", "--signer-digest", workflow["sha"],
            "--source-ref", "refs/heads/main", "--source-digest", workflow["sha"],
            "--deny-self-hosted-runners", "--predicate-type", PREDICATE_TYPE, "--format", "json",
            *(["--bundle", source[0]] if source else []),
        ],
        stage="GitHub attestation verification unavailable or failed for a required subject.",
    )
    require(matches_attestation(json.loads(output), identity, name, digest),
            "Verified attestation does not bind the required subject, source SHA and run.")


def matches_continuation(results, predicate, name, digest):
    for result in results:
        statement = result["verificationResult"]["statement"]
        if statement["predicateType"] == CONTINUATION_PREDICATE and statement["predicate"] == predicate:
            if {"name": name, "digest": {"sha256": digest}} in statement["subject"]:
                return True
    return False


def verify_continuation_attestation(repository, continuation, name, digest, artifact):
    """Continuation signer and predicate are both exact; the origin signer is never accepted here."""
    output = run(
        [
            "gh", "attestation", "verify", str(artifact), "--repo", repository,
            "--signer-workflow", f"{repository}/{CONTINUE_WORKFLOW}",
            "--signer-digest", continuation["workflowSha"],
            "--source-ref", "refs/heads/main", "--source-digest", continuation["workflowSha"],
            "--deny-self-hosted-runners", "--predicate-type", CONTINUATION_PREDICATE, "--format", "json",
        ],
        stage="GitHub continuation attestation verification unavailable or failed for a required subject.",
    )
    require(matches_continuation(json.loads(output), continuation["predicate"], name, digest),
            "Verified continuation attestation does not bind the required subject, origin and continuation run.")


UNAVAILABLE = "Attestation lookup unavailable; provenance could not be decided, so nothing was accepted."
ABSENT = "absent"
ORIGIN = "origin"
CONTINUATION = "continuation"
UNVERIFIED = "unverified"


def observe_attestations(repository, digest):
    """Whether GitHub holds any attestation for the digest.

    Only a successful lookup, or a not-found answer for the digest, can establish
    absence. Every other failure is unavailability and is never read as absence.
    """
    try:
        output = signature_checks.run(["gh", "api", f"repos/{repository}/attestations/sha256:{digest}"],
                                      f"sha256:{digest[:12]}", timeout=300)
    except SignatureFailure as error:
        if error.not_found:
            return ABSENT
        raise SignatureUnavailable(UNAVAILABLE) from error
    try:
        body = json.loads(output)
    except ValueError as error:
        raise ReleaseError(UNAVAILABLE) from error
    require(type(body) is dict and type(body.get("attestations")) is list, UNAVAILABLE)
    return "present" if body["attestations"] else ABSENT


def binds_origin(predicate, identity):
    """A continuation predicate must name exactly this origin build, source and release version."""
    workflow = identity["workflow"]
    if type(predicate) is not dict:
        return False
    continuation = predicate.get("continuation")
    return (predicate.get("kind") == "release-continuation"
            and predicate.get("origin") == {"runId": workflow["runId"], "attempt": workflow["attempt"],
                                            "workflowSha": workflow["sha"]}
            and predicate.get("source") == identity["source"]
            and predicate.get("releaseVersion") == identity["releaseVersion"]
            and type(continuation) is dict and continuation.get("workflow") == CONTINUE_WORKFLOW
            and type(continuation.get("workflowSha")) is str
            and re.fullmatch(r"[0-9a-f]{40}", continuation["workflowSha"]) is not None)


def discovered_continuations(identity, name, digest, artifact):
    """Continuation predicates that a verified continuation signer made for this origin.

    This only selects what to pin. Each candidate is verified again with its own signer digest.
    """
    repository = identity["source"]["repository"]
    output = run(
        ["gh", "attestation", "verify", str(artifact), "--repo", repository,
         "--signer-workflow", f"{repository}/{CONTINUE_WORKFLOW}", "--source-ref", "refs/heads/main",
         "--deny-self-hosted-runners", "--predicate-type", CONTINUATION_PREDICATE, "--format", "json"],
        stage="GitHub continuation attestation discovery failed for a required subject.",
    )
    predicates = []
    for result in json.loads(output):
        statement = result["verificationResult"]["statement"]
        if (statement["predicateType"] == CONTINUATION_PREDICATE
                and {"name": name, "digest": {"sha256": digest}} in statement["subject"]
                and binds_origin(statement["predicate"], identity)
                and statement["predicate"] not in predicates):
            predicates.append(statement["predicate"])
    return predicates


def classify_subject(identity, name, digest, artifact, continuation=None, failures=None):
    """Decide provenance for one subject. Each outcome is distinct and none is inferred from errors.

    ABSENT: a successful lookup found no attestation at all.
    ORIGIN or CONTINUATION: a signer verified the subject against its exact identity.
    UNVERIFIED: attestations exist, but none verifies. Lookup failures, and checks that could not be made,
    raise instead.
    """
    failures = [] if failures is None else failures  # receives why each signer did not verify
    repository = identity["source"]["repository"]
    bundle = bundled_attestation(artifact, digest)
    if bundle is not None:
        try:
            verify_attestation(identity, name, digest, artifact, bundle=bundle)
            return ORIGIN
        except ReleaseError:
            pass  # Fall through to the online lookup; a bundle that does not verify is never accepted.
    if observe_attestations(repository, digest) == ABSENT:
        return ABSENT
    try:
        verify_attestation(identity, name, digest, artifact)
        return ORIGIN
    except SignatureUnavailable:
        raise
    except ReleaseError as error:
        failures.append(error)
    try:
        if continuation is not None:
            verify_continuation_attestation(repository, continuation, name, digest, artifact)
            return CONTINUATION
    except SignatureUnavailable:
        raise
    except ReleaseError as error:
        failures.append(error)
    try:
        for predicate in discovered_continuations(identity, name, digest, artifact):
            pinned = {"predicate": predicate, "workflowSha": predicate["continuation"]["workflowSha"]}
            verify_continuation_attestation(repository, pinned, name, digest, artifact)
            return CONTINUATION
    except SignatureUnavailable:
        raise
    except ReleaseError as error:
        failures.append(error)
    return UNVERIFIED


def verify_subject(identity, name, digest, artifact, continuation=None):
    """Origin, declared continuation, or a discovered and re-pinned continuation. Anything else refuses."""
    failures = []
    state = classify_subject(identity, name, digest, artifact, continuation, failures)
    require(state != ABSENT, f"No attestation exists for a required subject ({name}).")
    if state == UNVERIFIED:
        raise ReleaseError(f"Attestations for a required subject ({name}) do not verify.") from next(iter(failures), None)
    return state


def verify_artifacts(inventory, directory, identity, infrastructure=None, compatibility=None, continuation=None):
    if "deploymentManager" in inventory:
        if infrastructure is not None:
            inventory = {**inventory, "infrastructure": infrastructure}
        validate_v3_inventory(inventory, identity)
        observed = compatibility_from_report(directory, inventory, identity)
        require(compatibility is None or observed == compatibility,
                "Compatibility report differs from the signed manifest declarations.")
        for key in ("standalone", "deploymentManager"):
            asset = inventory[key]
            path = directory / asset["asset"]
            require(path.is_file() and file_sha256(path) == asset["sha256"],
                    f"{key} asset failed SHA-256 verification.")
    elif "standalone" in inventory:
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
    file_subjects = {JAR}
    for key in ("standalone", "deploymentManager", "compatibilityReport"):
        if key in inventory:
            file_subjects.add(inventory[key]["asset"])
    for name, digest in subjects(inventory).items():
        if name in file_subjects:
            artifact = directory / name
        else:
            artifact = f"oci://{name}@sha256:{digest}"
        verify_subject(identity, name, digest, artifact, continuation)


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
    elif manifest["manifestSchemaVersion"] == MANIFEST_V3:
        require(type(manifest.get("artifacts")) is dict
                and "deploymentManager" in manifest["artifacts"]
                and "compatibilityReport" in manifest["artifacts"]
                and "upgradeCompatibility" in manifest,
                "Incomplete v3 upgrade manifest.")
        inventory = {
            **manifest["artifacts"],
            "infrastructure": manifest.get("infrastructure"),
        }
        expected = manifest_v3_for(identity, inventory, manifest["upgradeCompatibility"])
    else:
        raise ReleaseError("Unsupported release manifest schema.")
    # Canonical serialization also distinguishes booleans from integers.
    require(json.dumps(manifest, sort_keys=True) == json.dumps(expected, sort_keys=True),
            "Manifest does not match the exact release identity, schema, contracts and validation scope.")


def read_verified_manifest(directory, identity, continuation=None):
    manifest_path = directory / MANIFEST
    manifest = read_json(manifest_path)
    validate_manifest(manifest, identity)
    verify_subject(identity, MANIFEST, file_sha256(manifest_path), manifest_path, continuation)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(
        "preflight", "check-built", "attestation-inputs", "verify-staged", "verify-artifacts",
        "manifest", "verify-manifest", "verify-manifest-only",
    ))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--continuation", type=Path,
                        help="Declared continuation (predicate and signer digest) for origin attestations that are missing.")
    args = parser.parse_args()
    directory = args.directory
    identity = release_identity()
    continuation = None
    if args.continuation:
        continuation = read_json(args.continuation)
        require(type(continuation) is dict and set(continuation) == {"predicate", "workflowSha"}
                and re.fullmatch(r"[0-9a-f]{40}", continuation["workflowSha"] or "")
                and continuation["predicate"].get("kind") == "release-continuation",
                "Continuation declaration is malformed.")

    if args.operation == "preflight":
        require(os.environ["GITHUB_REF"] == "refs/heads/main", "Dispatch the workflow on main.")
        require(identity["workflow"]["attempt"] == 1, "Use a fresh dispatch, not a workflow rerun.")
        require(identity["releaseVersion"] != "v0.4.0-rc.1", "This historical release version is retired.")
        authorize_source(directory, identity["source"]["sha"], identity["workflow"]["sha"])
    elif args.operation == "check-built":
        inventory = create_v3_inventory(directory, identity)
        check_jar(inventory, directory)
        scan_candidate(directory, inventory, identity)
        from check_content import scan_install_bundle
        scan_install_bundle(directory / inventory["standalone"]["asset"], inventory["standalone"])
        validate_v3_inventory(inventory, identity)
        compatibility_from_report(directory, inventory, identity)
        write_json(directory / "inventory.json", inventory)
        print("Exact application and standalone artifact inventory and content checks passed.")
    elif args.operation == "attestation-inputs":
        write_attestation_inputs(directory, read_json(directory / "inventory.json"), identity)
    elif args.operation == "verify-artifacts":
        manifest = read_verified_manifest(directory, identity, continuation)
        verify_artifacts(
            manifest["artifacts"], directory, identity, manifest.get("infrastructure"),
            manifest.get("upgradeCompatibility"), continuation,
        )
    elif args.operation == "verify-staged":
        verify_artifacts(read_json(directory / "inventory.json"), directory, identity, continuation=continuation)
    elif args.operation == "verify-manifest-only":
        read_verified_manifest(directory, identity, continuation)
    elif args.operation == "manifest":
        inventory = read_json(directory / "inventory.json")
        compatibility = compatibility_from_report(directory, inventory, identity)
        write_json(directory / MANIFEST, manifest_v3_for(identity, inventory, compatibility))
    else:
        manifest = read_verified_manifest(directory, identity, continuation)
        check_jar({"mcp": manifest["artifacts"]["mcp"]}, directory)
        if manifest["manifestSchemaVersion"] == MANIFEST_V2:
            bundle = manifest["artifacts"]["standalone"]
            require((directory / bundle["asset"]).is_file()
                    and file_sha256(directory / bundle["asset"]) == bundle["sha256"],
                    "Standalone bundle failed SHA-256 verification.")
        elif manifest["manifestSchemaVersion"] == MANIFEST_V3:
            for key in ("standalone", "deploymentManager", "compatibilityReport"):
                asset = manifest["artifacts"][key]
                require((directory / asset["asset"]).is_file()
                        and file_sha256(directory / asset["asset"]) == asset["sha256"],
                        f"{key} artifact failed SHA-256 verification.")


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        explanation = explain_signature_failure(error)
        if explanation:
            print(f"{SIGNATURE_REPORT}{explanation}", file=sys.stderr)
        sys.exit(f"Release validation blocked: {error}")
    except ContentError as error:
        sys.exit(f"Candidate content blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError,
            RuntimeError, tarfile.TarError, zipfile.BadZipFile, subprocess.TimeoutExpired):
        sys.exit("Release validation blocked: required input, tooling or verification data unavailable or invalid.")
