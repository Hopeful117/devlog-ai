#!/usr/bin/env python3
"""Strict, dependency-free standalone v2/v3 manifest and bundle validation."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile


REPOSITORY = "Hopeful117/devlog-ai"
WORKFLOW = ".github/workflows/release.yml"
PREDICATE = f"https://github.com/{REPOSITORY}/attestations/release-build/v1"
COMPATIBILITY = "fresh-install-linux-amd64-v1"
PLATFORM = "linux/amd64"
HEX = r"[0-9a-f]{64}"
SHA = r"[0-9a-f]{40}"
COMPONENTS = ("core", "ai-engine", "frontend")
BUNDLE_FILES = {
    "README.md", "backup.sh", "bootstrap.sh", "compose.yaml", "compose.sh", "config.example",
    "diagnose.sh", "infrastructure.json", "keycloak-secrets.sh",
    "keycloak/devlog-realm.json", "postgres-init.sh", "recover.sh", "recovery.py",
    "verify_manifest.py", "maintenance.py",
}
V2_BUNDLE_FILES = BUNDLE_FILES - {"maintenance.py"}
V2_INITIAL_BUNDLE_FILES = V2_BUNDLE_FILES - {"backup.sh", "recover.sh", "recovery.py"}
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
MAX_MEMBER_BYTES = 1024 * 1024
MAX_COMPATIBILITY_PAIRS = 8


def fail(message):
    raise ValueError(message)


def exact_keys(value, expected, label):
    if type(value) is not dict or value.keys() != set(expected):
        fail(f"{label} has an unsupported shape")


def positive_integer(value):
    return type(value) is int and value > 0


def validate_upgrade_contract(contract, artifacts, target_version):
    exact_keys(contract, {"schemaVersion", "pairs"}, "upgrade compatibility")
    if type(contract["schemaVersion"]) is not int or contract["schemaVersion"] != 1:
        fail("unsupported upgrade compatibility schema")
    pairs = contract["pairs"]
    if type(pairs) is not list or len(pairs) > MAX_COMPATIBILITY_PAIRS:
        fail("upgrade compatibility pair list exceeds its bound")
    seen_digests = set()
    seen_versions = set()
    for pair in pairs:
        exact_keys(pair, {"source", "configuration", "secretContractSha256", "migration", "evidence"},
                   "compatibility pair")
        source = pair["source"]
        exact_keys(source, {"manifestSha256", "releaseVersion", "sourceSha", "artifacts"},
                   "compatibility source")
        if (not re.fullmatch(HEX, source["manifestSha256"])
                or not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-[0-9A-Za-z.-]+",
                                    source["releaseVersion"])
                or not re.fullmatch(SHA, source["sourceSha"])):
            fail("invalid compatibility source identity")
        exact_keys(source["artifacts"], {
            "core", "ai-engine", "frontend", "mcpSha256", "standaloneSha256",
            "postgresImageSha256", "keycloakImageSha256",
        }, "compatibility source artifacts")
        if any(not isinstance(value, str) or not re.fullmatch(HEX, value)
               for value in source["artifacts"].values()):
            fail("invalid compatibility source artifact digest")
        if (source["manifestSha256"] in seen_digests or source["releaseVersion"] in seen_versions
                or source["releaseVersion"] == target_version):
            fail("duplicate compatibility source pair")
        seen_digests.add(source["manifestSha256"])
        seen_versions.add(source["releaseVersion"])
        exact_keys(pair["configuration"], {"sourceSha256", "targetSha256"}, "configuration contract")
        if any(not isinstance(value, str) or not re.fullmatch(HEX, value)
               for value in pair["configuration"].values()):
            fail("invalid configuration contract digest")
        if not isinstance(pair["secretContractSha256"], str) or not re.fullmatch(HEX, pair["secretContractSha256"]):
            fail("invalid secret contract digest")
        exact_keys(pair["migration"], {"sourceFingerprint", "targetFingerprint"}, "migration fingerprints")
        if any(not isinstance(value, str) or not re.fullmatch(HEX, value)
               for value in pair["migration"].values()):
            fail("invalid migration fingerprint")
        exact_keys(pair["evidence"], {"asset", "sha256"}, "compatibility evidence")
        if pair["evidence"] != artifacts["compatibilityReport"]:
            fail("compatibility evidence does not match the report asset")


def sha256_stream(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def validate_bundle(path, manifest, extract_to=None):
    identity = manifest["artifacts"]["standalone"]
    expected_files = V2_BUNDLE_FILES if manifest["manifestSchemaVersion"] == 2 else BUNDLE_FILES
    bundle_path = Path(path)
    if bundle_path.stat().st_size > MAX_BUNDLE_BYTES:
        fail("standalone bundle exceeds its size limit")
    with bundle_path.open("rb") as stream:
        if sha256_stream(stream) != identity["sha256"]:
            fail("standalone bundle digest does not match the manifest")
    try:
        with tarfile.open(bundle_path, "r:gz") as archive:
            members = archive.getmembers()
            if len(members) > 32 or len({item.name for item in members}) != len(members):
                fail("standalone bundle has duplicate or excessive members")
            regular = {}
            directories = set()
            for member in members:
                raw = member.name
                member_path = PurePosixPath(raw)
                if (member_path.is_absolute() or ".." in member_path.parts
                        or "\\" in raw or str(member_path) != raw):
                    fail("standalone bundle contains an unsafe path")
                if member.isdir():
                    if raw != "keycloak" or raw in directories:
                        fail("standalone bundle contains an unexpected directory")
                    directories.add(raw)
                    continue
                if not member.isfile() or member.size > MAX_MEMBER_BYTES:
                    fail("standalone bundle contains an unsupported member")
                if raw not in expected_files | {"bundle-inventory.json"}:
                    fail("standalone bundle contains an unexpected file")
                regular[raw] = member
            if (manifest["manifestSchemaVersion"] == 2
                    and set(regular) == V2_INITIAL_BUNDLE_FILES | {"bundle-inventory.json"}):
                expected_files = V2_INITIAL_BUNDLE_FILES
            if set(regular) != expected_files | {"bundle-inventory.json"}:
                fail("standalone bundle inventory is incomplete")

            inventory_stream = archive.extractfile(regular["bundle-inventory.json"])
            inventory_raw = inventory_stream.read(MAX_MEMBER_BYTES + 1)
            if (len(inventory_raw) > MAX_MEMBER_BYTES
                    or hashlib.sha256(inventory_raw).hexdigest() != identity["inventorySha256"]):
                fail("standalone bundle inventory digest mismatch")

            def unique(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        fail("standalone inventory contains a duplicate JSON key")
                    result[key] = value
                return result

            inventory = json.loads(inventory_raw, object_pairs_hook=unique)
            exact_keys(inventory, {"schemaVersion", "files"}, "bundle inventory")
            if type(inventory["schemaVersion"]) is not int or inventory["schemaVersion"] != 1:
                fail("unsupported bundle inventory schema")
            files = inventory["files"]
            if type(files) is not list:
                fail("invalid bundle inventory file list")
            expected_paths = sorted(expected_files)
            if [entry.get("path") for entry in files if type(entry) is dict] != expected_paths:
                fail("bundle inventory paths are incomplete or unordered")
            total = len(inventory_raw)
            for entry in files:
                exact_keys(entry, {"path", "sha256"}, "bundle file identity")
                name = entry["path"]
                if name not in expected_files or not re.fullmatch(HEX, entry["sha256"]):
                    fail("invalid bundle file identity")
                member = regular[name]
                total += member.size
                if total > MAX_BUNDLE_BYTES:
                    fail("standalone bundle expands beyond its size limit")
                with archive.extractfile(member) as stream:
                    digest = sha256_stream(stream)
                if digest != entry["sha256"]:
                    fail("bundle member digest does not match its inventory")

            if extract_to is not None:
                destination = Path(extract_to)
                destination.mkdir(mode=0o700, parents=True, exist_ok=True)
                for name in sorted(expected_files):
                    member = regular[name]
                    target = destination.joinpath(*PurePosixPath(name).parts)
                    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, target.open("xb") as output:
                        while chunk := source.read(1024 * 1024):
                            output.write(chunk)
                    target.chmod(member.mode & 0o755)
    except (OSError, tarfile.TarError, EOFError):
        fail("standalone bundle is unreadable or invalid")


def validate(path, expected_version=None):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                fail("manifest contains a duplicate JSON key")
            result[key] = value
        return result

    with open(path, encoding="utf-8") as stream:
        manifest = json.load(stream, object_pairs_hook=unique)
    schema = manifest.get("manifestSchemaVersion")
    manifest_keys = {
        "manifestSchemaVersion", "releaseVersion", "source", "workflow", "artifacts",
        "validatedPlatforms", "provenance", "contracts", "validation", "infrastructure",
    }
    if schema == 3:
        manifest_keys.add("upgradeCompatibility")
    exact_keys(manifest, manifest_keys, "manifest")
    if type(schema) is not int or schema not in (2, 3):
        fail("only manifest schema v2 or v3 is standalone-installable")
    version = manifest["releaseVersion"]
    if (type(version) is not str
            or not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-[0-9A-Za-z.-]+", version)
            or ".." in version or version.endswith(("-", "."))):
        fail("invalid release version")
    if expected_version is not None and version != expected_version:
        fail("release version does not match the requested version")

    exact_keys(manifest["source"], {"repository", "sha"}, "source identity")
    source = manifest["source"]
    if source["repository"] != REPOSITORY or not re.fullmatch(SHA, source["sha"]):
        fail("invalid source identity")
    exact_keys(manifest["workflow"], {"path", "sha", "runId", "attempt"}, "workflow identity")
    workflow = manifest["workflow"]
    if (workflow["path"] != WORKFLOW or not re.fullmatch(SHA, workflow["sha"])
            or not positive_integer(workflow["runId"]) or not positive_integer(workflow["attempt"])):
        fail("invalid workflow identity")
    if manifest["validatedPlatforms"] != [PLATFORM]:
        fail("unsupported release platform")

    expected_artifact_keys = {"images", "mcp", "standalone"}
    if schema == 3:
        expected_artifact_keys |= {"deploymentManager", "compatibilityReport"}
    exact_keys(manifest["artifacts"], expected_artifact_keys, "artifact inventory")
    artifacts = manifest["artifacts"]
    exact_keys(artifacts["images"], COMPONENTS, "application image inventory")
    digests = []
    image_names = []
    for component in COMPONENTS:
        reference = artifacts["images"][component]
        name = f"ghcr.io/hopeful117/devlog-ai-release-{component}"
        if type(reference) is not str or not re.fullmatch(re.escape(name) + r"@sha256:" + HEX, reference):
            fail(f"invalid immutable application image identity: {component}")
        image_names.append(name)
        digests.append(reference.rsplit("@sha256:", 1)[1])
    exact_keys(artifacts["mcp"], {"asset", "sha256"}, "MCP identity")
    if artifacts["mcp"]["asset"] != "devlog-mcp.jar" or not re.fullmatch(HEX, artifacts["mcp"]["sha256"]):
        fail("invalid MCP artifact identity")
    bundle = artifacts["standalone"]
    exact_keys(bundle, {
        "asset", "sha256", "sourceSha", "platform", "compatibilityScope", "inventorySha256",
    }, "standalone bundle identity")
    if (bundle["asset"] != f"devlog-install-{version}-linux-amd64.tar.gz"
            or not re.fullmatch(HEX, bundle["sha256"])
            or bundle["sourceSha"] != source["sha"]
            or bundle["platform"] != PLATFORM
            or bundle["compatibilityScope"] != COMPATIBILITY
            or not re.fullmatch(HEX, bundle["inventorySha256"])):
        fail("invalid standalone bundle identity")
    if schema == 3:
        for key, name in (
            ("deploymentManager", f"devlog-deploy-{version}.tar.gz"),
            ("compatibilityReport", f"devlog-compatibility-{version}.json"),
        ):
            asset = artifacts[key]
            exact_keys(asset, {"asset", "sha256"}, f"{key} identity")
            if asset["asset"] != name or not re.fullmatch(HEX, asset["sha256"]):
                fail(f"invalid {key} asset identity")
        validate_upgrade_contract(manifest["upgradeCompatibility"], artifacts, version)

    exact_keys(manifest["infrastructure"], {"platform", "images"}, "infrastructure")
    infra = manifest["infrastructure"]
    exact_keys(infra["images"], {"postgres", "keycloak"}, "infrastructure image inventory")
    if infra["platform"] != PLATFORM:
        fail("unsupported infrastructure platform")
    policies = {
        "postgres": (
            "pgvector/pgvector:pg17",
            r"PostgreSQL 17\.\d+; pgvector 0\.\d+\.\d+",
        ),
        "keycloak": (
            "quay.io/keycloak/keycloak:26.0",
            r"Keycloak 26\.0\.\d+",
        ),
    }
    for component, (repository, version_pattern) in policies.items():
        image = infra["images"][component]
        exact_keys(image, {"image", "indexDigest", "version", "platform"}, f"{component} image")
        if (type(image["image"]) is not str
                or not re.fullmatch(re.escape(repository) + r"@sha256:" + HEX, image["image"])
                or not re.fullmatch("sha256:" + HEX, image["indexDigest"])
                or type(image["version"]) is not str
                or not re.fullmatch(version_pattern, image["version"])
                or image["platform"] != PLATFORM):
            fail(f"invalid immutable infrastructure image identity: {component}")
        digests.extend((image["image"].rsplit("@sha256:", 1)[1], image["indexDigest"][7:]))
    if len(digests) != len(set(digests)):
        fail("duplicate release component or index digest")

    root = f"https://github.com/{REPOSITORY}"
    expected_attestations = {
        name: f"https://api.github.com/repos/{REPOSITORY}/attestations/sha256:{digest}"
        for name, digest in zip(image_names, (d for d in digests[:3]))
    }
    expected_attestations["devlog-mcp.jar"] = (
        f"https://api.github.com/repos/{REPOSITORY}/attestations/sha256:{artifacts['mcp']['sha256']}"
    )
    expected_attestations[bundle["asset"]] = (
        f"https://api.github.com/repos/{REPOSITORY}/attestations/sha256:{bundle['sha256']}"
    )
    if schema == 3:
        for key in ("deploymentManager", "compatibilityReport"):
            asset = artifacts[key]
            expected_attestations[asset["asset"]] = (
                f"https://api.github.com/repos/{REPOSITORY}/attestations/sha256:{asset['sha256']}"
            )
    exact_keys(manifest["provenance"], {"policy", "predicateType", "attestations", "run"}, "provenance")
    provenance = manifest["provenance"]
    expected_run = f"{root}/actions/runs/{workflow['runId']}/attempts/{workflow['attempt']}"
    if (provenance["policy"] != "github-hosted-release-workflow-v1"
            or provenance["predicateType"] != PREDICATE
            or provenance["attestations"] != expected_attestations
            or provenance["run"] != expected_run):
        fail("provenance policy or subjects do not match the release identities")

    exact_keys(manifest["contracts"], {"configuration", "migrations"}, "contracts")
    if manifest["contracts"] != {
        "configuration": f"{root}/blob/{source['sha']}/docs/stories/0291-configuration-surface-reduction-validation/standard-installation-contract.md",
        "migrations": f"{root}/tree/{source['sha']}/backend/src/main/resources/db/migration",
    }:
        fail("source contracts do not match the release revision")
    exact_keys(manifest["validation"], {"mcpJava", "verified", "compatibility"}, "validation")
    if manifest["validation"] != {
        "mcpJava": 21,
        "verified": ["shared-quality", "provider-free-runtime-smoke", "mcp-stdio-smoke"],
        "compatibility": "same-release-components-on-fresh-test-database",
    }:
        fail("validation scope is unsupported")
    return bundle["asset"]


CONTINUATION_PREDICATE = "https://github.com/Hopeful117/devlog-ai/attestations/release-continuation/v1"
CONTINUE_WORKFLOW = ".github/workflows/release-continue.yml"


def continuation_binds(predicate, manifest):
    """A continuation predicate must name exactly this origin build, source and release version."""
    if not isinstance(predicate, dict):
        return False
    workflow = manifest["workflow"]
    continuation = predicate.get("continuation")
    return (predicate.get("kind") == "release-continuation"
            and predicate.get("origin") == {"runId": workflow["runId"], "attempt": workflow["attempt"],
                                            "workflowSha": workflow["sha"]}
            and predicate.get("source") == manifest["source"]
            and predicate.get("releaseVersion") == manifest["releaseVersion"]
            and isinstance(continuation, dict)
            and continuation.get("workflow") == CONTINUE_WORKFLOW
            and isinstance(continuation.get("workflowSha"), str)
            and re.fullmatch(SHA, continuation["workflowSha"]) is not None)


def subject_statements(results, name, digest):
    for result in results:
        statement = result["verificationResult"]["statement"]
        if {"name": name, "digest": {"sha256": digest}} in statement.get("subject", []):
            yield statement


def continuation_operation(arguments):
    """Pure helpers for bootstrap's continuation path. They only read gh's verification output.

    --continuation-pins MANIFEST DISCOVERY SUBJECT DIGEST: the continuation workflow digests that
    the discovered, subject-bound statements name. Each is verified again by the caller.
    --continuation-match MANIFEST VERIFICATION SUBJECT DIGEST PIN: succeeds only when the pinned
    verification contains a statement that binds the origin and names exactly that pin.
    """
    operation = arguments[0]
    manifest = json.load(open(arguments[1], encoding="utf-8"))
    results = json.load(open(arguments[2], encoding="utf-8"))
    if operation == "--continuation-pins" and len(arguments) == 5:
        pins = []
        for statement in subject_statements(results, arguments[3], arguments[4]):
            if statement.get("predicateType") == CONTINUATION_PREDICATE and continuation_binds(
                    statement.get("predicate"), manifest):
                pin = statement["predicate"]["continuation"]["workflowSha"]
                if pin not in pins:
                    pins.append(pin)
        return pins
    if operation == "--continuation-match" and len(arguments) == 6:
        for statement in subject_statements(results, arguments[3], arguments[4]):
            if (statement.get("predicateType") == CONTINUATION_PREDICATE
                    and continuation_binds(statement.get("predicate"), manifest)
                    and statement["predicate"]["continuation"]["workflowSha"] == arguments[5]):
                return []
        raise ValueError("no pinned continuation statement binds this subject")
    raise ValueError("unsupported continuation operation")


def required_file_digests(manifest):
    """Every release file artifact verification needs locally, derived once from the signed artifacts.

    Bootstrap acquisition and the deployment preflight both use this list. Each name is a declared
    asset, so a missing file is a verification failure, never an optional download.
    """
    artifacts = manifest["artifacts"]
    pairs = [(artifacts["standalone"]["asset"], artifacts["standalone"]["sha256"])]
    for key in ("deploymentManager", "compatibilityReport"):
        if key in artifacts:
            pairs.append((artifacts[key]["asset"], artifacts[key]["sha256"]))
    jar = artifacts["mcp"]
    pairs.append((jar["asset"], jar["sha256"]))
    # The checksum file carries the jar digest; its content is checked against the signed value.
    pairs.append((jar["asset"] + ".sha256", jar["sha256"]))
    return pairs


if __name__ == "__main__":
    try:
        arguments = sys.argv[1:]
        if len(arguments) == 2 and arguments[1] == "--required-files":
            asset = validate(arguments[0])
            for name, digest in required_file_digests(json.load(open(arguments[0], encoding="utf-8"))):
                print(f"{name}\t{digest}")
            sys.exit(0)
        if arguments and arguments[0].startswith("--continuation-"):
            for line in continuation_operation(arguments):
                print(line)
            sys.exit(0)
        manifest_path = arguments[0]
        version = arguments[1] if len(arguments) > 1 and arguments[1] != "--bundle" else None
        bundle_index = arguments.index("--bundle") if "--bundle" in arguments else None
        extract_index = arguments.index("--extract") if "--extract" in arguments else None
        asset = validate(manifest_path, version)
        if bundle_index is not None:
            validate_bundle(arguments[bundle_index + 1], json.load(open(manifest_path, encoding="utf-8")),
                            arguments[extract_index + 1] if extract_index is not None else None)
        elif extract_index is not None:
            fail("bundle extraction requires bundle validation")
        print(asset)
    except (OSError, ValueError, KeyError, TypeError, IndexError, json.JSONDecodeError):
        sys.exit("Release manifest is invalid or unsupported.")
