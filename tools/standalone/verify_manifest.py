#!/usr/bin/env python3
"""Strict, dependency-free v2 release-manifest validator for the installer."""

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
    "verify_manifest.py",
}
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
MAX_MEMBER_BYTES = 1024 * 1024


def fail(message):
    raise ValueError(message)


def exact_keys(value, expected, label):
    if type(value) is not dict or value.keys() != set(expected):
        fail(f"{label} has an unsupported shape")


def positive_integer(value):
    return type(value) is int and value > 0


def sha256_stream(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def validate_bundle(path, manifest, extract_to=None):
    identity = manifest["artifacts"]["standalone"]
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
                if raw not in BUNDLE_FILES | {"bundle-inventory.json"}:
                    fail("standalone bundle contains an unexpected file")
                regular[raw] = member
            if set(regular) != BUNDLE_FILES | {"bundle-inventory.json"}:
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
            expected_paths = sorted(BUNDLE_FILES)
            if [entry.get("path") for entry in files if type(entry) is dict] != expected_paths:
                fail("bundle inventory paths are incomplete or unordered")
            total = len(inventory_raw)
            for entry in files:
                exact_keys(entry, {"path", "sha256"}, "bundle file identity")
                name = entry["path"]
                if name not in BUNDLE_FILES or not re.fullmatch(HEX, entry["sha256"]):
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
                for name in sorted(BUNDLE_FILES):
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
    exact_keys(manifest, {
        "manifestSchemaVersion", "releaseVersion", "source", "workflow", "artifacts",
        "validatedPlatforms", "provenance", "contracts", "validation", "infrastructure",
    }, "manifest")
    if type(manifest["manifestSchemaVersion"]) is not int or manifest["manifestSchemaVersion"] != 2:
        fail("only manifest schema v2 is standalone-installable")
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

    exact_keys(manifest["artifacts"], {"images", "mcp", "standalone"}, "artifact inventory")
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


if __name__ == "__main__":
    try:
        arguments = sys.argv[1:]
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
