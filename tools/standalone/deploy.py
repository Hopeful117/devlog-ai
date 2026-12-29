#!/usr/bin/env python3
"""Operator-invoked, fail-closed standalone release preflight and reconciliation."""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import datetime
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.request

import sys  # installed manager directories stay immutable: no bytecode is written beside them
sys.dont_write_bytecode = True
_maintenance_spec = importlib.util.spec_from_file_location(
    "devlog_maintenance", Path(__file__).with_name("maintenance.py"),
)
if _maintenance_spec is None or _maintenance_spec.loader is None:
    raise RuntimeError("verified maintenance helper is unavailable")
maintenance = importlib.util.module_from_spec(_maintenance_spec)
_maintenance_spec.loader.exec_module(maintenance)
_bundle_spec = importlib.util.spec_from_file_location(
    "devlog_bundle_validator", Path(__file__).with_name("verify_manifest.py"),
)
bundle_validator = importlib.util.module_from_spec(_bundle_spec)
_bundle_spec.loader.exec_module(bundle_validator)
_operations_spec = importlib.util.spec_from_file_location(
    "devlog_operations", Path(__file__).with_name("operations.py"),
)
if _operations_spec is None or _operations_spec.loader is None:
    raise RuntimeError("verified operations layout is unavailable")
operations = importlib.util.module_from_spec(_operations_spec)
_operations_spec.loader.exec_module(operations)
_schema_contract_spec = importlib.util.spec_from_file_location(
    "devlog_schema_contract", Path(__file__).with_name("schema_contract.py"),
)
if _schema_contract_spec is None or _schema_contract_spec.loader is None:
    raise RuntimeError("verified AI Engine schema contract is unavailable")
schema_contract = importlib.util.module_from_spec(_schema_contract_spec)
_schema_contract_spec.loader.exec_module(schema_contract)
_development_candidate_path = Path(__file__).with_name("development_candidate.py")
if not _development_candidate_path.is_file():
    _development_candidate_path = Path(__file__).resolve().parents[1] / "release" / "development_candidate.py"
_development_candidate_spec = importlib.util.spec_from_file_location(
    "devlog_development_candidate", _development_candidate_path,
)
if _development_candidate_spec is None or _development_candidate_spec.loader is None:
    raise RuntimeError("Development candidate verification is unavailable")
development_candidate = importlib.util.module_from_spec(_development_candidate_spec)
_development_candidate_spec.loader.exec_module(development_candidate)


REPOSITORY = "Hopeful117/devlog-ai"
RELEASE_BASE = f"https://github.com/{REPOSITORY}/releases/download"
COMPONENTS = ("core", "ai-engine", "frontend")
SERVICES = maintenance.SERVICES
CONTROL_FILES = ("maintenance.py", "recovery.py", "recover.sh", "backup.sh", "compose.sh")
# Story 0295 controls from the approved baseline; the first official v2
# bundle predates backup/recovery. Known controls may be replaced; local
# modifications may not.
LEGACY_RECOVERY_DIGESTS = {
    "backup.sh": "0007b8370c629a70831359f4b8c1ac7620d5d66cec90ff2e9d7edcf163819c9b",
    "recover.sh": "82a88305c54ed3de1266c2733ce545a26722fc138c419638d03ed32a860688da",
    "recovery.py": "645dcbbde5e89e23237e32da1c4ba4c53c3931ebf31d1eabd465eab110915f61",
}
VOLUME_MOUNTS = {
    "postgres": ("postgres-data", "/var/lib/postgresql/data"),
    "keycloak": ("keycloak-data", "/opt/keycloak/data"),
    "ai-engine": ("ai-data", "/data"),
    "core": ("core-workspaces", "/var/lib/devlog-ai/workspaces"),
}
SECRET_CONTRACT = {
    "schemaVersion": 1,
    "secrets": {
        "postgres-bootstrap": "lowercase-hex-64:0600",
        "devlog-db": "lowercase-hex-64:0600",
        "keycloak-db": "lowercase-hex-64:0600",
        "keycloak-admin": "lowercase-hex-64:0600",
        "devlog-service-auth": "lowercase-hex-64:0600",
        "devlog-credential-encryption": "base64-32-byte:0600",
    },
}
DEVELOPMENT_POLICY = ".development-policy.json"
DEVELOPMENT_STORE = Path(os.environ.get(
    "DEVLOG_DEVELOPMENT_STORE", Path.home() / ".local" / "share" / "devlog-ai" / "development-artifacts",
))


class DeploymentBlocked(Exception):
    pass


signature_checks = development_candidate.signature_checks


def acquire_lock(root: Path, **options) -> int:
    """Take the maintenance lock. Signatures checked before it are checked again under it."""
    fd = maintenance.acquire(root, **options)
    signature_checks.forget()
    return fd


def explained(error: BaseException, message: str) -> str:
    """Add the signature failure behind an error, which the general messages on the way up leave out."""
    explanation = development_candidate.explain_signature_failure(error)
    return f"{message}: {explanation}" if explanation and explanation not in message else message


@dataclass(frozen=True)
class VerifiedTarget:
    """Channel-specific proof accepted by the shared installation lifecycle."""

    channel: str
    manifest: dict
    manifest_bytes: bytes
    release_manifest_sha256: str
    candidate_manifest_sha256: str | None
    candidate_directory: Path | None
    payload_digest: str | None
    verification_evidence: dict | None
    candidate_manifest: dict | None = None


def resolve_stable_target(directory: Path, *, artifacts: bool) -> VerifiedTarget:
    path = directory / "release-manifest.json"
    manifest = verify_manifest_with_release_tool(path, artifacts=artifacts)
    raw = path.read_bytes()
    return VerifiedTarget(
        "STABLE", manifest, raw, hashlib.sha256(raw).hexdigest(),
        None, None, None, None,
    )


def transition_source(root: Path, candidate_id: str) -> dict:
    """Eligibility to plan only. The protected update issues the permit after backup."""
    if os.path.lexists(root / DEVELOPMENT_POLICY) or maintenance.has_runtime_binding(root):
        raise DeploymentBlocked("one-time transition requires an undesignated original source")
    fresh = maintenance._fresh_cutover_module()
    failed = fresh.read_journal(root)
    if (candidate_id != "sha256:" + fresh.V109_CANDIDATE
            or not fresh.is_pre_fence_failure(failed)
            or failed["binding"]["installationId"] != maintenance.installation_identity(root)
            or not fresh.source_failure_resolved(root, failed)
            or os.path.lexists(root / ".active-development-target.json")):
        raise DeploymentBlocked("one-time transition requires a reconciled Stable source")
    release = operations.read_regular(root / ".active-release").decode("ascii").strip()
    require_selected_operations(root, release)
    selected = operations.classify(root)
    targets = [t for t in selected.manifest["applicationTargets"] if isinstance(t, dict)
               and t.get("channel") == "DEVELOPMENT" and "sha256:" + t["candidateManifestSha256"] == candidate_id]
    if len(targets) != 1 or targets[0]["releaseManifestSha256"] != fresh.V109_RELEASE:
        raise DeploymentBlocked("selected Operations does not authorize the exact transition candidate")
    return targets[0]


def materialize_development_target(root: Path, candidate_id: str, output: Path, *,
                                   store: Path = DEVELOPMENT_STORE,
                                   verifier=None, source_transition=False) -> VerifiedTarget:
    """Verify candidate provenance, then materialize a closed view for shared staging."""
    maintenance.assert_available(root)
    transition = None
    if source_transition:
        transition = transition_source(root, candidate_id)
    else:
        development_policy(root)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", candidate_id):
        raise DeploymentBlocked("Development selection must be an exact candidate-manifest digest")
    try:
        candidate_directory = store / "development" / "candidates" / candidate_id[7:]
        kwargs = {} if verifier is None else {"verifier": verifier}
        candidate, actual = development_candidate.verify_candidate(candidate_directory, **kwargs)
        if actual != candidate_id:
            raise development_candidate.CandidateError("candidate identity differs from selection")
        raw = (candidate_directory / "releaseManifest.artifact").read_bytes()
        manifest = json_file(candidate_directory / "releaseManifest.artifact")
        development_candidate._validate_embedded_release(candidate_directory, candidate)
        development_policy_from_candidate = candidate["channel"] == "DEVELOPMENT"
        if not development_policy_from_candidate:
            raise development_candidate.CandidateError("candidate channel is inconsistent")
        identity = hashlib.sha256(raw).hexdigest()
        if transition and (identity != transition["releaseManifestSha256"]
                           or candidate["compatibility"]["predecessorManifestSha256"] !=
                           "sha256:" + operations.read_regular(root / ".active-release").decode("ascii").strip()):
            raise DeploymentBlocked("candidate does not bind the exact Stable source and Development release")
        require_selected_operations(
            root, identity, channel="DEVELOPMENT",
            candidate_sha256=actual.removeprefix("sha256:"),
        )
        if output.exists() or output.is_symlink():
            raise DeploymentBlocked("Development target materialization path already exists")
        output.mkdir(mode=0o700, parents=True)
        (output / "release-manifest.json").write_bytes(raw)
        declarations = manifest.get("artifacts", {})
        mapping = {
            "mcp": "mcp", "standalone": "standalone",
            "deploymentManager": "deploymentManager",
            "compatibilityReport": "compatibilityReport",
        }
        for release_name, candidate_name in mapping.items():
            descriptor = declarations.get(release_name)
            if type(descriptor) is not dict or type(descriptor.get("asset")) is not str:
                raise development_candidate.CandidateError("embedded release asset declaration is invalid")
            asset = descriptor["asset"]
            if Path(asset).name != asset or asset.startswith(".") or "\\" in asset:
                raise development_candidate.CandidateError("embedded release asset path is unsafe")
            source = candidate_directory / f"{candidate_name}.artifact"
            if (source.is_symlink() or not source.is_file()
                    or development_candidate.sha256_file(source) != candidate["artifacts"][candidate_name]["digest"]):
                raise development_candidate.CandidateError("candidate payload changed before materialization")
            shutil.copyfile(source, output / asset)
        retained = output / ".development-candidate"
        retained.mkdir(mode=0o700)
        for path in candidate_directory.iterdir():
            if path.is_symlink() or not path.is_file():
                raise development_candidate.CandidateError("candidate retention inventory is unsafe")
            shutil.copyfile(path, retained / path.name)
        return VerifiedTarget(
            "DEVELOPMENT", manifest, raw, identity, actual, candidate_directory,
            candidate["payload"]["digest"],
            json.loads((candidate_directory / "verification-evidence.json").read_text())
            if (candidate_directory / "verification-evidence.json").is_file() else None,
            candidate,
        )
    except development_candidate.CandidateError as error:
        raise DeploymentBlocked(f"Development target verification failed: {error}") from error


def development_policy(root: Path) -> dict:
    path = root / DEVELOPMENT_POLICY
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise DeploymentBlocked("Development channel is not explicitly enabled for this installation")
    try:
        value = json_file(path)
    except DeploymentBlocked as error:
        raise DeploymentBlocked("Development installation policy is malformed") from error
    if (set(value) != {"schemaVersion", "enabled", "scope"}
            or value["schemaVersion"] != 1 or value["enabled"] is not True
            or value["scope"] not in {"DISPOSABLE", "PERMANENT_PERSONAL"}):
        raise DeploymentBlocked("Development installation policy is invalid")
    return value


def inspect_development_candidate(root_value: str, candidate_id: str,
                                  store: Path = DEVELOPMENT_STORE) -> dict:
    root = maintenance.canonical_root(root_value)
    maintenance.assert_available(root)
    policy = development_policy(root)
    try:
        identity = development_candidate.acquire_candidate(candidate_id, store)
        candidate_dir = store / "development" / "candidates" / identity.split(":", 1)[1]
        manifest, actual = development_candidate.verify_candidate(candidate_dir)
    except development_candidate.CandidateError as error:
        raise DeploymentBlocked(f"Development candidate verification failed: {error}") from error
    if actual != candidate_id:
        raise DeploymentBlocked("Development candidate differs from the requested identity")
    selected = root / ".active-release"
    if selected.is_symlink() or not selected.is_file():
        raise DeploymentBlocked("Development candidate requires an identified active release")
    active_digest = selected.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{64}", active_digest):
        raise DeploymentBlocked("Active release identity is malformed")
    active_manifest = root / "releases" / active_digest / "release-manifest.json"
    if (active_manifest.is_symlink() or not active_manifest.is_file()
            or hashlib.sha256(active_manifest.read_bytes()).hexdigest() != active_digest):
        raise DeploymentBlocked("Active release evidence is missing or changed")
    active_development = active_development_target(root, active_digest)
    if active_development is None:
        verify_manifest_with_release_tool(active_manifest, artifacts=False)
    if manifest["compatibility"]["predecessorManifestSha256"] != f"sha256:{active_digest}":
        raise DeploymentBlocked("Development candidate does not declare this exact active predecessor")
    release_bytes = (candidate_dir / "releaseManifest.artifact").read_bytes()
    release_manifest = json_file(candidate_dir / "releaseManifest.artifact")
    release_digest = hashlib.sha256(release_bytes).hexdigest()
    operations_state = require_selected_operations(
        root, release_digest, channel="DEVELOPMENT",
        candidate_sha256=actual.removeprefix("sha256:"),
    )
    return {
        "result": "CANDIDATE_VERIFIED",
        "channel": "DEVELOPMENT",
        "scope": policy["scope"],
        "candidateManifestSha256": actual,
        "embeddedReleaseManifestSha256": release_digest,
        "releaseVersion": release_manifest["releaseVersion"],
        "operationsManifestSha256": operations_state["operationsManifestSha256"],
        "payloadDigest": manifest["payload"]["digest"],
        "compatibilityEvidenceSha256": manifest["compatibility"]["evidenceSha256"],
        "sourceRevision": manifest["source"]["revision"],
        "predecessorManifestSha256": active_digest,
        "activation": "NOT_PERFORMED",
        "runtime": "NOT_OBSERVED",
    }


def json_file(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024**2:
        raise DeploymentBlocked("release manifest is missing, unsafe or exceeds its size limit")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise DeploymentBlocked("manifest contains a duplicate JSON key")
            result[key] = value
        return result
    try:
        with path.open(encoding="utf-8") as stream:
            value = json.load(stream, object_pairs_hook=unique)
    except (OSError, ValueError) as error:
        raise DeploymentBlocked("release manifest is unreadable or malformed") from error
    if type(value) is not dict:
        raise DeploymentBlocked("release manifest has an unsupported shape")
    return value


def env_values(path: Path) -> dict[str, str]:
    if path.is_symlink() or not path.is_file():
        raise DeploymentBlocked("installation configuration is missing or unsafe")
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or key in values:
            raise DeploymentBlocked("installation configuration has an unsupported shape")
        values[key] = value
    return values


def source_asset(version: str, name: str, limit: int) -> bytes:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+-[0-9A-Za-z.-]+", version) or ".." in version:
        raise DeploymentBlocked("compatibility source release version is invalid")
    url = f"{RELEASE_BASE}/{version}/{name}"
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if not response.geturl().startswith("https://"):
                raise DeploymentBlocked("source release download left HTTPS")
            raw = response.read(limit + 1)
    except (OSError, TimeoutError) as error:
        raise DeploymentBlocked("official source release manifest is unavailable") from error
    if len(raw) > limit:
        raise DeploymentBlocked("official source release manifest exceeds its size limit")
    return raw


def identity_from_manifest(manifest: dict, raw: bytes) -> dict:
    artifacts = manifest.get("artifacts", {})
    images = artifacts.get("images", {})
    return {
        "manifestSha256": hashlib.sha256(raw).hexdigest(),
        "releaseVersion": manifest.get("releaseVersion", ""),
        "components": {
            **{
                name: images.get(name, "").partition("@sha256:")[2]
                for name in COMPONENTS
            },
            "mcpSha256": artifacts.get("mcp", {}).get("sha256", ""),
            "standaloneSha256": artifacts.get("standalone", {}).get("sha256", ""),
            "postgresImageSha256": manifest.get("infrastructure", {}).get(
                "images", {},
            ).get("postgres", {}).get("image", "").partition("@sha256:")[2],
            "keycloakImageSha256": manifest.get("infrastructure", {}).get(
                "images", {},
            ).get("keycloak", {}).get("image", "").partition("@sha256:")[2],
        },
    }


def identity_for_target(target: VerifiedTarget, operations_state: dict,
                        policy: dict | None = None,
                        source_update_permit_sha256: str | None = None) -> dict:
    identity = identity_from_manifest(target.manifest, target.manifest_bytes)
    if target.channel == "STABLE":
        return identity
    if target.candidate_manifest is None:
        raise DeploymentBlocked("Development target envelope is unavailable for journaling")
    evidence_bytes = development_candidate.canonical_bytes(target.verification_evidence)
    identity["distribution"] = {
        "channel": "DEVELOPMENT",
        "candidateManifestSha256": target.candidate_manifest_sha256.removeprefix("sha256:"),
        "payloadDigest": target.payload_digest,
        "compatibilityEvidenceSha256": target.candidate_manifest["compatibility"]["evidenceSha256"]
            .removeprefix("sha256:"),
        "sourceRevision": target.candidate_manifest["source"]["revision"],
        "verificationEvidenceSha256": hashlib.sha256(evidence_bytes).hexdigest(),
        "operationsManifestSha256": operations_state["operationsManifestSha256"],
        "installationScope": policy["scope"],
        "predecessorManifestSha256": target.manifest["upgradeCompatibility"]["pairs"][0]
            ["source"]["manifestSha256"],
    }
    if source_update_permit_sha256 is not None:
        identity["distribution"]["sourceUpdatePermitSha256"] = source_update_permit_sha256
    return identity


def source_update_permit_digest(permit: dict) -> str:
    value = {key: item for key, item in permit.items() if key != "permitSha256"}
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8"),
    ).hexdigest()


def make_source_update_permit(plan: dict, record: dict, backup: dict,
                              confirmation_sha256: str) -> dict:
    """Create the one-use, exact-candidate transition authority after backup verification."""
    distribution = record["target"]["distribution"]
    permit = {
        "schemaVersion": 1,
        "permitId": uuid.uuid4().hex,
        "installationId": plan["installationId"],
        "sourceManifestSha256": plan["source"]["manifestSha256"],
        "candidateManifestSha256": distribution["candidateManifestSha256"],
        "targetManifestSha256": plan["target"]["manifestSha256"],
        "operationsManifestSha256": plan["operations"]["operationsManifestSha256"],
        "predecessorManifestSha256": distribution["predecessorManifestSha256"],
        "backupSetId": backup["backupSetId"],
        "compatibilityEvidenceSha256": distribution["compatibilityEvidenceSha256"],
        "confirmationSha256": confirmation_sha256,
        "state": "ISSUED",
    }
    permit["permitSha256"] = source_update_permit_digest(permit)
    return permit


def verify_manifest_with_release_tool(path: Path, *, artifacts: bool) -> dict:
    if path.is_symlink() or not path.is_file():
        raise DeploymentBlocked("release manifest is missing or unsafe")
    raw = path.read_bytes()
    manifest = json_file(path)
    if artifacts:
        # Same inventory the bootstrap fetch downloads: a missing declared file is refused before any tool runs.
        for name, _digest in bundle_validator.required_file_digests(manifest):
            declared = path.parent / name
            if declared.is_symlink() or not declared.is_file():
                raise DeploymentBlocked(f"target release file is missing or unsafe: {name}")
    workflow = manifest.get("workflow", {})
    source = manifest.get("source", {})
    env = {
        **os.environ,
        "GITHUB_REPOSITORY": REPOSITORY,
        "RELEASE_VERSION": str(manifest.get("releaseVersion", "")),
        "SOURCE_SHA": str(source.get("sha", "")),
        "GITHUB_WORKFLOW_SHA": str(workflow.get("sha", "")),
        "GITHUB_RUN_ID": str(workflow.get("runId", "")),
        "GITHUB_RUN_ATTEMPT": str(workflow.get("attempt", "")),
    }
    # An operations bundle ships the release verifier beside the manager; the source
    # tree keeps it under tools/release.
    release_tool = Path(__file__).with_name("release.py")
    if not release_tool.is_file():
        release_tool = Path(__file__).resolve().parents[1] / "release" / "release.py"
    operation = "verify-artifacts" if artifacts else "verify-manifest-only"
    try:
        result = subprocess.run(
            [
                sys.executable, "-I", "-B", "-c",
                "import runpy,sys; sys.path.insert(0,sys.argv[1]); "
                "script=sys.argv[2]; sys.argv=sys.argv[2:]; "
                "runpy.run_path(script,run_name='__main__')",
                str(release_tool.parent), str(release_tool), operation, str(path.parent),
            ],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, timeout=180, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DeploymentBlocked("official manifest provenance verification is unavailable") from error
    if result.returncode:
        # Only the verifier's own fixed explanation is kept; any other output stays withheld.
        report = next((line.removeprefix(development_candidate.SIGNATURE_REPORT)
                       for line in (result.stderr or b"").decode("utf-8", "replace").splitlines()
                       if line.startswith(development_candidate.SIGNATURE_REPORT)), "")
        raise DeploymentBlocked("official manifest provenance verification failed" + (f": {report}" if report else ""))
    if path.read_bytes() != raw:
        raise DeploymentBlocked("official manifest provenance verification failed")
    return manifest


def component_refs(values: dict[str, str]) -> dict[str, str]:
    result = {}
    for component in COMPONENTS:
        ref = values.get(f"{component.upper().replace('-', '_')}_IMAGE", "")
        match = re.fullmatch(
            rf"ghcr\.io/{REPOSITORY.lower()}-release-{re.escape(component)}@sha256:([0-9a-f]{{64}})",
            ref,
        )
        if not match:
            raise DeploymentBlocked("configured component identity is not an immutable official digest")
        result[component] = match.group(1)
    for component, repository in (
        ("postgres", "pgvector/pgvector:pg17"),
        ("keycloak", "quay.io/keycloak/keycloak:26.0"),
    ):
        ref = values.get(f"{component.upper()}_IMAGE", "")
        match = re.fullmatch(re.escape(repository) + r"@sha256:([0-9a-f]{64})", ref)
        if not match:
            raise DeploymentBlocked("configured infrastructure identity is not an immutable official digest")
        result[f"{component}ImageSha256"] = match.group(1)
    return result


def release_images(manifest: dict) -> dict[str, str]:
    return {
        **manifest["artifacts"]["images"],
        **{name: image["image"] for name, image in manifest["infrastructure"]["images"].items()},
    }


def runtime_manifest(target: dict, verified: VerifiedTarget) -> dict:
    """Keep the signed inner manifest intact while selecting Development image subjects."""
    if verified.channel == "STABLE":
        return target
    try:
        candidate, identity = development_candidate.verify_candidate(
            verified.candidate_directory,
        )
    except development_candidate.CandidateError as error:
        raise DeploymentBlocked("Development image subjects failed provenance verification") from error
    if identity != verified.candidate_manifest_sha256:
        raise DeploymentBlocked("Development runtime candidate identity changed")
    result = json.loads(json.dumps(target))
    for component in COMPONENTS:
        declaration = candidate["artifacts"][component]
        if declaration["digest"] != target["artifacts"]["images"][component].rsplit("@", 1)[-1]:
            raise DeploymentBlocked("Development image subject differs from embedded release identity")
        result["artifacts"]["images"][component] = declaration["reference"]
    return result


def released_transition(root: Path):
    """A reconstruction is not a deployment. Require separate destination designation."""
    binding = maintenance.released_runtime(root, verify_volumes=True)
    if not binding or development_policy(root)["scope"] != "PERMANENT_PERSONAL":
        raise DeploymentBlocked("no designated released personal destination")
    fresh = maintenance._fresh_cutover_module()
    marker = json_file(root / ".active-development-target.json")
    record = fresh.sibling("recovery").transition_receipt(
        fresh.read_private_evidence(root / ".source-update-receipt.json"),
        maintenance.installation_identity(root), marker)
    if (binding["releaseManifestSha256"] != record["target"]["manifestSha256"]
            or marker["installationScope"] != "ONE_TIME_SOURCE_UPDATE"):
        raise DeploymentBlocked("destination does not match the captured source release")
    return record


def historical_v109_activation(root: Path) -> dict:
    """Validate the immutable original activation independently of today's Operations selector."""
    fresh = maintenance._fresh_cutover_module()
    path = root / ".source-update-receipt.json"
    try:
        raw = fresh.read_private_evidence(path)
        record = json.loads(raw, object_pairs_hook=unique_json_pairs)
        maintenance.validate_record_identity(maintenance.installation_identity(root), record)
        distribution = record["target"]["distribution"]
        permit = record["sourceUpdatePermit"]
        if (raw != (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
                or record["outcome"] != "SUCCEEDED" or record["lastProvenStage"] != "VERIFIED"
                or record["target"]["manifestSha256"] != fresh.V109_RELEASE
                or distribution["channel"] != "DEVELOPMENT"
                or distribution["installationScope"] != "ONE_TIME_SOURCE_UPDATE"
                or distribution["candidateManifestSha256"] != fresh.V109_CANDIDATE
                or permit["state"] != "CONSUMED"
                or permit["installationId"] != maintenance.installation_identity(root)
                or permit["targetManifestSha256"] != fresh.V109_RELEASE
                or permit["candidateManifestSha256"] != fresh.V109_CANDIDATE
                or source_update_permit_digest(permit) != permit.get("permitSha256")):
            raise ValueError
        _, historical_manifest = operations.verify_directory(
            root / operations.VERSIONS_DIR / distribution["operationsManifestSha256"],
            distribution["operationsManifestSha256"],
        )
        if not operations.declares_application_target(
                historical_manifest, channel="DEVELOPMENT",
                manifest_sha256=fresh.V109_RELEASE, candidate_sha256=fresh.V109_CANDIDATE):
            raise ValueError
        _, candidate_id = development_candidate.verify_candidate(
            root / "development-candidates" / fresh.V109_CANDIDATE,
        )
        release_bytes = operations.read_regular(
            root / "releases" / fresh.V109_RELEASE / "release-manifest.json",
        )
        if (candidate_id != "sha256:" + fresh.V109_CANDIDATE
                or hashlib.sha256(release_bytes).hexdigest() != fresh.V109_RELEASE
                or release_bytes != (root / "development-candidates" / fresh.V109_CANDIDATE
                                     / "releaseManifest.artifact").read_bytes()):
            raise ValueError
        return record
    except Exception as error:
        if isinstance(error, DeploymentBlocked):
            raise
        raise DeploymentBlocked("immutable V109 activation evidence is invalid or incomplete") from error


def active_release_identity(record: dict | None) -> dict | None:
    """The release that the last operation left active, or None when that is not proven (Story 0324)."""
    if record is None:
        return None
    if record["outcome"] == "SUCCEEDED":
        return record["target"]
    # The validated record guarantees that no migration was attempted: the source never stopped being selected.
    return record["source"] if record["outcome"] == "FAILED_PRE_MIGRATION" else None


def active_development_target(root: Path, release_digest: str) -> VerifiedTarget | None:
    marker = root / ".active-development-target.json"
    if not marker.exists() and not marker.is_symlink():
        return None
    try:
        metadata = json_file(marker)
    except DeploymentBlocked as error:
        raise DeploymentBlocked("active Development target marker is malformed") from error
    expected = {
        "schemaVersion", "channel", "candidateManifestSha256",
        "releaseManifestSha256", "operationsManifestSha256", "installationScope",
    }
    if (set(metadata) != expected or metadata["schemaVersion"] != 1
            or metadata["channel"] != "DEVELOPMENT"
            or metadata["releaseManifestSha256"] != release_digest
            or metadata["installationScope"] not in {
                "DISPOSABLE", "PERMANENT_PERSONAL", "ONE_TIME_SOURCE_UPDATE",
            }
            or not re.fullmatch(r"[0-9a-f]{64}", str(metadata["candidateManifestSha256"]))
            or not re.fullmatch(r"[0-9a-f]{64}", str(metadata["operationsManifestSha256"]))):
        raise DeploymentBlocked("active Development target identity is inconsistent")
    retained = root / "development-candidates" / metadata["candidateManifestSha256"]
    try:
        candidate, candidate_id = development_candidate.verify_candidate(retained)
    except development_candidate.CandidateError as error:
        raise DeploymentBlocked("active Development candidate evidence is unavailable") from error
    manifest_path = root / "releases" / release_digest / "release-manifest.json"
    raw = manifest_path.read_bytes()
    record = maintenance.read_record(root)
    if record is None and metadata["installationScope"] == "ONE_TIME_SOURCE_UPDATE":
        record = released_transition(root)
    installed = active_release_identity(record) or {}
    declared_predecessor = candidate["compatibility"]["predecessorManifestSha256"].removeprefix("sha256:")
    if (candidate_id != "sha256:" + metadata["candidateManifestSha256"]
            or hashlib.sha256(raw).hexdigest() != release_digest
            or raw != (retained / "releaseManifest.artifact").read_bytes()
            or installed.get("manifestSha256") != release_digest
            or installed.get("distribution", {}).get(
                "candidateManifestSha256",
            ) != metadata["candidateManifestSha256"]
            or installed.get("distribution", {}).get(
                "operationsManifestSha256",
            ) != metadata["operationsManifestSha256"]
            or installed.get("distribution", {}).get(
                "installationScope",
            ) != metadata["installationScope"]
            or installed.get("distribution", {}).get(
                "compatibilityEvidenceSha256",
            ) != candidate["compatibility"]["evidenceSha256"].removeprefix("sha256:")
            or installed.get("distribution", {}).get(
                "sourceRevision",
            ) != candidate["source"]["revision"]
            or installed.get("distribution", {}).get(
                "payloadDigest",
            ) != candidate["payload"]["digest"]
             or installed.get("distribution", {}).get(
                 "predecessorManifestSha256",
             ) != declared_predecessor):
        raise DeploymentBlocked("active Development release does not match retained candidate evidence")
    if metadata["installationScope"] == "ONE_TIME_SOURCE_UPDATE":
        permit = record.get("sourceUpdatePermit")
        if (not permit or permit.get("state") != "CONSUMED"
                or permit.get("permitSha256")
                != installed["distribution"].get("sourceUpdatePermitSha256")
                or source_update_permit_digest(permit) != permit.get("permitSha256")):
            raise DeploymentBlocked("one-time Development transition permit is missing or invalid")
    evidence_path = retained / "verification-evidence.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    return VerifiedTarget(
        "DEVELOPMENT", json_file(retained / "releaseManifest.artifact"),
        raw, release_digest, candidate_id, retained, candidate["payload"]["digest"], evidence,
        candidate,
    )


def verified_bundle(directory: Path, manifest: dict, output: Path) -> None:
    asset = directory / manifest["artifacts"]["standalone"]["asset"]
    if asset.is_symlink() or not asset.is_file():
        raise DeploymentBlocked("verified standalone bundle is missing or unsafe")
    bundle_validator.validate_bundle(asset, manifest, output)


def configuration_digest(bundle: Path) -> str:
    # Story 0295 added an operator-held backup recipient outside the
    # application configuration contract. Backup preflight validates it.
    values = env_values(bundle / "config.example")
    values.pop("BACKUP_AGE_RECIPIENT", None)
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def compose_status(root: Path) -> dict[str, dict]:
    output = run_command(
        [str(root / "compose.sh"), "ps", "--all", "--format", "json"], cwd=root, timeout=30,
    )
    try:
        rows = (json.loads(output) if output.startswith("[")
                else [json.loads(line) for line in output.splitlines()])
        by_service = {row["Service"]: row for row in rows}
        if len(by_service) != len(rows) or set(by_service) != set(SERVICES):
            raise ValueError
    except (ValueError, KeyError, TypeError) as error:
        raise DeploymentBlocked("required installation containers are missing, ambiguous or unknown") from error
    return by_service


def observe_runtime(root: Path, manifest: dict, *, stopped: bool | None = False) -> dict[str, dict]:
    rows = compose_status(root)
    project = maintenance.runtime_project(root, verify_volumes=True)
    for service, image in release_images(manifest).items():
        row = rows[service]
        if (row.get("Project") != project or row.get("Image") != image
                or not re.fullmatch(r"[a-f0-9]{12,64}", row.get("ID", ""))):
            raise DeploymentBlocked("container project or image does not match the verified installation")
        if stopped is True and row.get("State") not in {"exited", "created"}:
            raise DeploymentBlocked("all five supported installation services must be observed stopped")
        if stopped is False and (row.get("State"), row.get("Health")) != ("running", "healthy"):
            raise DeploymentBlocked("all five supported installation services must be observed healthy")
        # Inspect only identity and volume metadata; never request container environments.
        info = json.loads(run_command([
            "docker", "inspect", "--type", "container", "--format",
            '[{{json .Image}},{{json .Mounts}},{{json .HostConfig.RestartPolicy.Name}},'
            '{{json (index .Config.Labels "com.docker.compose.project.working_dir")}},'
            '{{json (index .Config.Labels "com.docker.compose.project.environment_file")}}]',
            row["ID"],
        ], cwd=root, timeout=20))
        local_id = run_command(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image], cwd=root, timeout=20,
        )
        if info[0] != local_id or not re.fullmatch(r"sha256:[a-f0-9]{64}", local_id):
            raise DeploymentBlocked("container image contents differ from the pinned image")
        # Compose versions that keep the first file's directory as the
        # project directory may report the selected release subdirectory.
        working_directory = Path(info[3])
        if (working_directory != root and working_directory.parent != root / "releases"
                or info[4] != str(root / ".env")):
            raise DeploymentBlocked("container configuration belongs to a different installation")
        if service in VOLUME_MOUNTS:
            logical, destination = VOLUME_MOUNTS[service]
            expected_volume = f"{project}_{logical}"
            if not any(mount.get("Name") == expected_volume and mount.get("Type") == "volume"
                       and mount.get("Destination") == destination for mount in info[1]):
                raise DeploymentBlocked("container data mount does not match the installation volume")
            labels = json.loads(run_command([
                "docker", "volume", "inspect", "--format", "{{json .Labels}}", expected_volume,
            ], cwd=root, timeout=20))
            if (not labels or labels.get("com.docker.compose.project") != project
                    or labels.get("com.docker.compose.volume") != logical):
                raise DeploymentBlocked("data volume ownership does not match the installation")
        row["RestartPolicy"] = info[2]
    return rows


def check_installation(root: Path) -> dict:
    installation = maintenance.installation_identity(root)
    if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation):
        raise DeploymentBlocked("installation identity is not a supported Story 0293 project")
    project = maintenance.runtime_project(root)
    if (os.environ.get("DEVLOG_COMPOSE_PROJECT", project) != project
            or os.environ.get("DEVLOG_RECOVERY_SAFE_MODE", "false") == "true"
            or os.environ.get("DEVLOG_COMPOSE_RELEASE_DIGEST")):
        raise DeploymentBlocked("Compose execution does not match the installation identity")
    values = env_values(root / ".env")
    if values.get("INSTALL_ROOT") != str(root):
        raise DeploymentBlocked("configured installation root does not match canonical root")
    secrets = root / "secrets"
    if secrets.is_symlink() or not secrets.is_dir():
        raise DeploymentBlocked("installation secret directory is missing or unsafe")
    validate_secret_files(secrets)
    return values


def read_secret_value(path: Path) -> str:
    """Canonical secret-file form: the value followed by exactly one LF (bootstrap.sh)."""
    try:
        text = path.read_bytes().decode("ascii")
    except UnicodeDecodeError as error:
        raise DeploymentBlocked("required installation secret format is unsupported") from error
    if text.endswith("\n"):
        text = text[:-1]
    return text


def validate_secret_files(secrets: Path) -> None:
    for name in SECRET_CONTRACT["secrets"]:
        secret = secrets / name
        if secret.is_symlink() or not secret.is_file() or secret.stat().st_mode & 0o077:
            raise DeploymentBlocked("required installation secret is missing or has unsafe permissions")
        value = read_secret_value(secret)
        if name == "devlog-credential-encryption":
            valid = bool(re.fullmatch(r"[A-Za-z0-9+/]{43}=", value)) and (
                base64.b64encode(base64.b64decode(value)).decode("ascii") == value
            )
        else:
            valid = bool(re.fullmatch(r"[0-9a-f]{64}", value))
        if not valid:
            raise DeploymentBlocked("required installation secret format is unsupported")


def assert_controls(root: Path, *, legacy_bundle: Path | None = None) -> None:
    for name in CONTROL_FILES:
        installed = root / name
        expected = [Path(__file__).with_name(name).read_bytes()]
        legacy_file = legacy_bundle / name if legacy_bundle else None
        if legacy_file and legacy_file.is_file():
            expected.append(legacy_file.read_bytes())
        if legacy_file and not legacy_file.exists() and not installed.exists() and not installed.is_symlink():
            continue
        if installed.is_symlink() or not installed.is_file():
            raise DeploymentBlocked("installation control is missing or unsafe")
        raw = installed.read_bytes()
        if legacy_file and hashlib.sha256(raw).hexdigest() == LEGACY_RECOVERY_DIGESTS.get(name):
            continue
        if raw not in expected:
            raise DeploymentBlocked("installation controls are unknown; use the independently verified manager")


OPERATIONS_WORKFLOW = ".github/workflows/operations-release.yml"
OPERATIONS_PREDICATE = f"https://github.com/{REPOSITORY}/attestations/operations-release/v1"
OPERATIONS_TRANSITION_HISTORY = ".operations-transition-history"
OPERATIONS_RETROSPECTIVE_HISTORY = ".operations-transition-reconciliation"
# Every installed Operations version adds one transition, back to the original activation. This only bounds the
# walk; it is unrelated to operations.MAX_DECLARATIONS, which bounds the lists inside one manifest.
MAX_OPERATIONS_TRANSITIONS = 64

# One narrowly authorized compatibility bridge for HD-IL-13. ops-15 is the
# exact activation manager and predates transition journaling; ops-16 is the
# exact authenticated manager actually installed by it. This is not a version
# range, a general missing-journal exception, or a reusable mutation grant.
FIRST_OPERATIONS_TRANSITION = {
    "installationId": "devlog-cda8c6278d8748ec",
    "activationOperationId": "59f68331f24d45618933b6c18f47ab11",
    "activationEvidenceSha256": "22127081d19b61cf241e234b19277d8a7d6415dfda611abf1efa557dc7ccb66c",
    "sourceStableManifestSha256": "2c935acecb8da867a348186f217ec7622c4704e038c7dfc0771e00ef2fc5d68d",
    "applicationReleaseManifestSha256": "b0a580e6ea3028087fbebdc3bd47a89ec354579bce6df35660b370b965e6659e",
    "applicationCandidateManifestSha256": "67b83597cd7c2ad135386edcc75ecaf3b69060ab4993e02b3cbdbf7a465435b6",
    "applicationCoreArtifactSha256": "2057cda96877ddd6bb5d9763c8cf6efc54d107b71f99255ebe21756e5b897c8c",
    "migrationFingerprint": "15f1b7608f360da813d5bc0d9cff33d5b8c98415e01131ceee9cd84bea7db6b3",
    "backupSetId": "386fabce-a727-4470-b141-14154135d78c",
    "predecessor": {
        "version": "ops-15",
        "manifestSha256": "89e08cd29a74962ab63107e74afafce0ec122874d590957b7f8b2dc1e9394aca",
        "archiveSha256": "582a8b2a14752f56589569e824db8d8bc11f10bac486456f77988ab0fd9f4520",
        "attestationBundleSha256": "e18fa4f3cbde4c54b7b4eb74e7a6de328713c0267f2fca63f6bd845aae4d9e20",
        "sourceSha": "96df250d904a6da7fa9cd5b84994f32ec83ba522",
        "workflowRunId": "50469820512",
    },
    "successor": {
        "version": "ops-16",
        "manifestSha256": "c83b8e32232ff9b8d3bb66a381c093add254f62b6a2a2668bc3ccf0727a3f81a",
        "archiveSha256": "e1b5b10637127ebf8868c1e52a25c4fc2961521eaa22fa0178624aba44ff657a",
        "attestationBundleSha256": "386801005efa615067d737922a015b3a674a7b4abf06d56cfaab5e1a0a0659a8",
        "sourceSha": "2dc334be505b6da511594f88b20cf6283e2b428f",
        "workflowRunId": "50483173710",
    },
    # This is the actual prior selected-ops-15 CLI result captured in the
    # operator session. It is explicitly not represented as a signed,
    # contemporaneous installation receipt.
    "historicalInstallResult": {
        "installationId": "devlog-cda8c6278d8748ec",
        "operationsManifestSha256": "c83b8e32232ff9b8d3bb66a381c093add254f62b6a2a2668bc3ccf0727a3f81a",
        "operationsVersion": "ops-16",
        "previousState": "SELECTED",
        "result": "INSTALLED",
    },
}


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_receipt_bytes(root: Path) -> bytes:
    return maintenance._fresh_cutover_module().read_private_evidence(
        root / ".source-update-receipt.json",
    )


def unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate Operations transition evidence field")
        result[key] = value
    return result


def _operations_runtime_snapshot(root: Path) -> dict:
    """Capture the five-service/volume/application identity around a manager-only change."""
    installation = maintenance.installation_identity(root)
    runtime = maintenance.released_runtime(root, verify_volumes=True)
    project = runtime["project"] if runtime else installation
    historical = maintenance._fresh_cutover_module().sibling("historical_migration")
    rows = historical._target_service_rows(project)
    by_service = {
        row["Config"]["Labels"]["com.docker.compose.service"]: row for row in rows
    }
    if (set(by_service) != set(maintenance.SERVICES)
            or any(row["State"]["Status"] != "running"
                   or row["State"].get("Health", {}).get("Status") != "healthy"
                   for row in rows)):
        raise DeploymentBlocked("Operations transition requires the exact five healthy application services")
    marker = json_file(root / ".active-development-target.json")
    release = operations.read_regular(root / ".active-release").decode("ascii").strip()
    return {
        "installationId": installation,
        "composeProject": project,
        "releaseManifestSha256": release,
        "candidateManifestSha256": marker["candidateManifestSha256"],
        "operationsManifestSha256": marker["operationsManifestSha256"],
        "containers": {
            name: {
                "id": row["Id"],
                "startedAt": row["State"]["StartedAt"],
                "restartCount": row["RestartCount"],
                "restartPolicy": row["HostConfig"]["RestartPolicy"]["Name"],
            }
            for name, row in sorted(by_service.items())
        },
        "volumeIdentities": maintenance._fresh_cutover_module().sibling(
            "runtime_identity",
        ).volume_inventory(project),
    }


def _private_transition_file(path: Path, *, limit: int = 1024 * 1024) -> bytes:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600
                    or info.st_size > limit):
                raise DeploymentBlocked("Operations transition evidence is unsafe")
            value = stream.read(limit + 1)
            if len(value) > limit:
                raise DeploymentBlocked("Operations transition evidence exceeds its size bound")
            return value
    except OSError as error:
        raise DeploymentBlocked("Operations transition evidence is unavailable") from error


def _write_private_transition_file(path: Path, value: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def _write_atomic_private_transition_file(path: Path, value: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    _write_private_transition_file(temporary, value)
    os.replace(temporary, path)
    sync_directory(path.parent)


def _operations_transition_paths(root: Path, successor: str) -> tuple[Path, Path, Path]:
    directory = root / OPERATIONS_TRANSITION_HISTORY / successor
    return directory, directory / "operations.tar.gz", directory / "attestation.sigstore.jsonl"


def _begin_operations_transition(root: Path, predecessor: str, successor: str,
                                 archive: Path, bundle: Path, manifest: dict,
                                 before: dict) -> Path:
    directory, retained_archive, retained_bundle = _operations_transition_paths(root, successor)
    if os.path.lexists(directory):
        record_path = directory / "transition.json"
        try:
            record = json.loads(_private_transition_file(record_path), object_pairs_hook=unique_json_pairs)
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            raise DeploymentBlocked("Operations transition intent is malformed; reconcile before retry") from error
        if (record.get("state") != "INSTALLING"
                or record.get("predecessorManifestSha256") != predecessor
                or record.get("successorManifestSha256") != successor
                or record.get("archiveSha256") != _file_sha256(archive)
                or record.get("attestationBundleSha256") != _file_sha256(bundle)
                or record.get("before") != before):
            raise DeploymentBlocked("an uncertain Operations transition requires reconciliation")
        if (hashlib.sha256(_private_transition_file(retained_archive, limit=64 * 1024 * 1024)).hexdigest()
                != record["archiveSha256"]
                or hashlib.sha256(_private_transition_file(retained_bundle)).hexdigest()
                != record["attestationBundleSha256"]):
            raise DeploymentBlocked("retained Operations transition artifacts changed")
        return record_path
    directory.mkdir(mode=0o700, parents=True)
    _write_private_transition_file(retained_archive, archive.read_bytes())
    _write_private_transition_file(retained_bundle, bundle.read_bytes())
    record = {
        "schemaVersion": 1,
        "state": "INSTALLING",
        "installationId": maintenance.installation_identity(root),
        "predecessorManifestSha256": predecessor,
        "successorManifestSha256": successor,
        "operationsVersion": manifest["operationsVersion"],
        "archiveSha256": _file_sha256(archive),
        "attestationBundleSha256": _file_sha256(bundle),
        "applicationTargets": manifest["applicationTargets"],
        "activeApplication": {
            "releaseManifestSha256": before["releaseManifestSha256"],
            "candidateManifestSha256": before["candidateManifestSha256"],
        },
        "sourceUpdateReceiptSha256": hashlib.sha256(_source_receipt_bytes(root)).hexdigest(),
        "before": before,
    }
    record_path = directory / "transition.json"
    _write_private_transition_file(
        record_path, (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )
    sync_directory(directory)
    sync_directory(directory.parent)
    return record_path


def _complete_operations_transition(root: Path, record_path: Path, after: dict,
                                    result: str) -> dict:
    try:
        record = json.loads(_private_transition_file(record_path), object_pairs_hook=unique_json_pairs)
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise DeploymentBlocked("Operations transition intent is malformed; reconcile before retry") from error
    if (record.get("state") != "INSTALLING" or record.get("installationId") != maintenance.installation_identity(root)
            or record.get("before") != after):
        raise DeploymentBlocked("application runtime changed during the Operations-only transition")
    record.update({"state": "SUCCEEDED", "result": result, "after": after})
    temporary = record_path.with_name(f".transition.{uuid.uuid4().hex}.tmp")
    _write_private_transition_file(
        temporary, (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )
    os.replace(temporary, record_path)
    sync_directory(record_path.parent)
    return record


def _retrospective_transition_paths(root: Path, successor: str) -> tuple[Path, Path, Path]:
    directory = root / OPERATIONS_RETROSPECTIVE_HISTORY / successor
    return directory, directory / "reconciliation.json", directory / "evidence"


def _recovered_artifact_bytes(path_value: str | Path, *, limit: int) -> bytes:
    path = Path(path_value).absolute()
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > limit:
            raise DeploymentBlocked("recovered Operations artifact is unsafe or exceeds its bound")
        raw = path.read_bytes()
    except OSError as error:
        raise DeploymentBlocked("recovered Operations artifact is unavailable") from error
    if len(raw) != info.st_size:
        raise DeploymentBlocked("recovered Operations artifact changed while being read")
    return raw


def _verify_recovered_first_edge_artifact(raw_archive: bytes, raw_bundle: bytes,
                                          expected: dict, *, installed_root: Path | None = None) -> dict:
    """Verify one exact historical artifact and the bundle recovered for this reconciliation."""
    if (hashlib.sha256(raw_archive).hexdigest() != expected["archiveSha256"]
            or hashlib.sha256(raw_bundle).hexdigest() != expected["attestationBundleSha256"]):
        raise DeploymentBlocked("recovered historical Operations artifact identity differs")
    with tempfile.TemporaryDirectory(prefix="devlog-first-ops-edge-") as temporary:
        base = Path(temporary)
        archive = base / "operations.tar.gz"
        bundle = base / "attestation.sigstore.jsonl"
        staged = base / "staged"
        archive.write_bytes(raw_archive)
        bundle.write_bytes(raw_bundle)
        try:
            manifest_bytes = operations.extract_archive(archive, staged)
            manifest = operations.read_manifest_bytes(manifest_bytes)
        except operations.OperationsError as error:
            raise DeploymentBlocked("recovered historical Operations archive is invalid") from error
        if (hashlib.sha256(manifest_bytes).hexdigest() != expected["manifestSha256"]
                or manifest.get("operationsVersion") != expected["version"]
                or manifest.get("source", {}).get("sha") != expected["sourceSha"]
                or manifest.get("source", {}).get("workflow", {}).get("sha") != expected["sourceSha"]
                or manifest.get("source", {}).get("workflow", {}).get("path") != OPERATIONS_WORKFLOW):
            raise DeploymentBlocked("recovered historical Operations manifest identity differs")
        verify_operations_provenance(archive, manifest, bundle)
        if installed_root is not None:
            try:
                _, installed = operations.verify_directory(
                    installed_root / operations.VERSIONS_DIR / expected["manifestSha256"],
                    expected["manifestSha256"],
                )
            except operations.OperationsError as error:
                raise DeploymentBlocked("historical Operations inventory is unavailable") from error
            if installed != manifest:
                raise DeploymentBlocked("recovered artifact differs from its installed inventory")
        return manifest


def _read_retrospective_record(root: Path, successor: str) -> tuple[dict, dict[str, bytes]]:
    directory, record_path, evidence_directory = _retrospective_transition_paths(root, successor)
    if (directory.is_symlink() or evidence_directory.is_symlink()
            or not directory.is_dir() or not evidence_directory.is_dir()):
        raise DeploymentBlocked("retrospective Operations reconciliation directory is unsafe")
    try:
        record = json.loads(_private_transition_file(record_path), object_pairs_hook=unique_json_pairs)
        evidence = {}
        for name in ("ops15-archive.tar.gz", "ops15-attestation.sigstore.jsonl",
                     "ops16-archive.tar.gz", "ops16-attestation.sigstore.jsonl",
                     "historical-install-result-projection.json"):
            evidence[name] = _private_transition_file(evidence_directory / name, limit=64 * 1024 * 1024)
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise DeploymentBlocked("retrospective Operations reconciliation evidence is malformed") from error
    return record, evidence


def _verify_retrospective_first_operations_edge(root: Path, activation_record: dict, successor: str, *,
                                                authenticated: frozenset[str] = frozenset()) -> dict | None:
    """Accept only the one approved ops-15→ops-16 edge, with explicit retrospective provenance.

    `authenticated` names the managers whose transitions down to this edge the caller has already verified.
    """
    case = FIRST_OPERATIONS_TRANSITION
    original_digest = activation_record.get("target", {}).get(
        "distribution", {},
    ).get("operationsManifestSha256")
    if original_digest != case["predecessor"]["manifestSha256"] \
            or successor != case["successor"]["manifestSha256"]:
        return None
    record, evidence = _read_retrospective_record(root, successor)
    predecessor = case["predecessor"]
    next_manager = case["successor"]
    try:
        source_receipt = _source_receipt_bytes(root)
        # The retained receipt is the immutable activation evidence. The operation record it was compared
        # with at reconciliation is absent after a cutover and replaced by every later update.
        receipt_hash = hashlib.sha256(source_receipt).hexdigest()
    except Exception as error:
        raise DeploymentBlocked("original V109 activation evidence is unavailable") from error
    if (record.get("schemaVersion") != 1
            or record.get("kind") != "RETROSPECTIVE_FIRST_OPERATIONS_TRANSITION"
            or record.get("state") != "RECONCILED"
            or record.get("installationId") != case["installationId"]
            or record.get("historicalActivationOperationId") != case["activationOperationId"]
            or record.get("historicalActivationEvidenceSha256") != receipt_hash
            or receipt_hash != case["activationEvidenceSha256"]
            or record.get("sourceUpdateReceiptSha256") != receipt_hash
            or record.get("predecessorManifestSha256") != predecessor["manifestSha256"]
            or record.get("successorManifestSha256") != next_manager["manifestSha256"]
            or record.get("predecessorArchiveSha256") != predecessor["archiveSha256"]
            or record.get("successorArchiveSha256") != next_manager["archiveSha256"]
            or record.get("predecessorWorkflowRunId") != predecessor["workflowRunId"]
            or record.get("successorWorkflowRunId") != next_manager["workflowRunId"]
            or record.get("predecessorRecoveredBundleSha256") != predecessor["attestationBundleSha256"]
            or record.get("successorRecoveredBundleSha256") != next_manager["attestationBundleSha256"]
            or record.get("evidenceDigests") != {
                "ops15Archive": predecessor["archiveSha256"],
                "ops15Bundle": predecessor["attestationBundleSha256"],
                "ops16Archive": next_manager["archiveSha256"],
                "ops16Bundle": next_manager["attestationBundleSha256"],
                "installResult": record.get("historicalInstallResultSha256"),
            }
            or record.get("historicalAttestationBundleSha256") is not None
            or record.get("unavailableHistoricalFacts") != [
                "No contemporaneous Operations transition journal or installation-time runtime snapshot exists.",
                "The attestation-bundle digest used by the historical installer was not durably recorded.",
                "The raw historical installer output was not retained as a standalone host artifact; only its operator-session fields are available.",
            ]):
        raise DeploymentBlocked("retrospective Operations edge is not bound to the exact activation")
    result = json.loads(
        evidence["historical-install-result-projection.json"],
        object_pairs_hook=unique_json_pairs,
    )
    if result != case["historicalInstallResult"]:
        raise DeploymentBlocked("historical installer result differs from the recorded execution evidence")
    if (hashlib.sha256(evidence["ops15-archive.tar.gz"]).hexdigest() != record["predecessorArchiveSha256"]
            or hashlib.sha256(evidence["ops15-attestation.sigstore.jsonl"]).hexdigest()
            != record["predecessorRecoveredBundleSha256"]
            or hashlib.sha256(evidence["ops16-archive.tar.gz"]).hexdigest() != record["successorArchiveSha256"]
            or hashlib.sha256(evidence["ops16-attestation.sigstore.jsonl"]).hexdigest()
            != record["successorRecoveredBundleSha256"]
            or hashlib.sha256(evidence["historical-install-result-projection.json"]).hexdigest()
            != record.get("historicalInstallResultSha256")):
        raise DeploymentBlocked("retrospective Operations evidence bytes changed")
    ops15 = _verify_recovered_first_edge_artifact(
        evidence["ops15-archive.tar.gz"], evidence["ops15-attestation.sigstore.jsonl"],
        predecessor, installed_root=root,
    )
    ops16 = _verify_recovered_first_edge_artifact(
        evidence["ops16-archive.tar.gz"], evidence["ops16-attestation.sigstore.jsonl"],
        next_manager, installed_root=root,
    )
    target = {
        "channel": "DEVELOPMENT",
        "candidateManifestSha256": case["applicationCandidateManifestSha256"],
        "releaseManifestSha256": case["applicationReleaseManifestSha256"],
    }
    release_path = root / "releases" / case["applicationReleaseManifestSha256"] / "release-manifest.json"
    try:
        release_bytes = release_path.read_bytes()
        if hashlib.sha256(release_bytes).hexdigest() != case["applicationReleaseManifestSha256"]:
            raise ValueError
        release_manifest = json.loads(release_bytes)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise DeploymentBlocked("authenticated active application manifest is unavailable") from error
    # Development images run under their own names, which the inner release manifest does not carry.
    candidate_digest = case["applicationCandidateManifestSha256"]
    runtime = runtime_manifest(release_manifest, VerifiedTarget(
        "DEVELOPMENT", release_manifest, release_bytes, case["applicationReleaseManifestSha256"],
        "sha256:" + candidate_digest, root / "development-candidates" / candidate_digest, None, None,
    ))
    application_identity = {
        "releaseVersion": release_manifest.get("releaseVersion"),
        "coreArtifactSha256": case["applicationCoreArtifactSha256"],
        "runtimeImages": release_images(runtime),
    }
    core_image = application_identity["runtimeImages"].get("core", "")
    if not core_image.endswith("@sha256:" + case["applicationCoreArtifactSha256"]):
        raise DeploymentBlocked("active application Core artifact differs from the original V109 activation")
    if (not operations.declares_application_target(
            ops15, channel="DEVELOPMENT",
            manifest_sha256=case["applicationReleaseManifestSha256"],
            candidate_sha256=case["applicationCandidateManifestSha256"])
            or not operations.declares_application_target(
                ops16, channel="DEVELOPMENT",
                manifest_sha256=case["applicationReleaseManifestSha256"],
                candidate_sha256=case["applicationCandidateManifestSha256"])
            or not any(item == {"kind": "operations", "operationsManifestSha256":
                                predecessor["manifestSha256"]}
                       for item in ops16["predecessors"])
            or not any(item == {"kind": "operations", "operationsManifestSha256":
                                "13fec7671abe6b9e218b460968bd5dd23625a24a12450d17b56bc920f612288f"}
                       for item in ops15["predecessors"])):
        raise DeploymentBlocked("recovered Operations artifacts do not authorize the exact edge and target")
    with tempfile.TemporaryDirectory(prefix="devlog-ops15-capability-") as temporary:
        archive_path = Path(temporary) / "ops15.tar.gz"
        archive_path.write_bytes(evidence["ops15-archive.tar.gz"])
        staged = Path(temporary) / "ops15"
        operations.extract_archive(archive_path, staged)
        historical_manager = (staged / "deploy.py").read_text(encoding="utf-8")
        if "OPERATIONS_TRANSITION_HISTORY" in historical_manager \
                or "_begin_operations_transition" in historical_manager:
            raise DeploymentBlocked("the exact predecessor was required to produce transition evidence")
    if (record.get("historicalInstallResult") != case["historicalInstallResult"]
            or record.get("historicalEvidence") != {
                "installerExecution": "OPERATOR_SESSION_RESULT",
                "previousSelectedOperationsManifestSha256": predecessor["manifestSha256"],
                "installedOperationsManifestSha256": next_manager["manifestSha256"],
                "historicalEventTime": "NOT_PERSISTED",
                "historicalRuntimeSnapshot": "NOT_PERSISTED",
                "historicalMigrationObservation": "NOT_PERSISTED",
                "historicalAttestationBundleSha256": "NOT_PERSISTED",
            }):
        raise DeploymentBlocked("retrospective historical observations are incomplete or altered")
    if record.get("applicationTarget") != target:
        raise DeploymentBlocked("retrospective record names a different active application")
    if record.get("applicationIdentity") != application_identity:
        raise DeploymentBlocked("retrospective record names different application artifacts")
    timestamp = record.get("reconciledAt")
    try:
        parsed_timestamp = datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as error:
        raise DeploymentBlocked("retrospective reconciliation timestamp is invalid") from error
    if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
        raise DeploymentBlocked("retrospective reconciliation timestamp has no timezone")
    authorization = record.get("operatorAuthorization")
    if type(authorization) is not dict:
        raise DeploymentBlocked("retrospective human confirmation evidence is invalid")
    expected_confirmation = (
        f"RECONCILE FIRST OPERATIONS EDGE {case['installationId']} "
        f"{case['successor']['manifestSha256']}"
    )
    expected_confirmation_digest = hashlib.sha256(expected_confirmation.encode("utf-8")).hexdigest()
    try:
        confirmed_at = datetime.datetime.fromisoformat(
            authorization.get("confirmedAt", "").replace("Z", "+00:00"),
        )
    except (AttributeError, ValueError) as error:
        raise DeploymentBlocked("retrospective human confirmation evidence is invalid") from error
    if (authorization.get("source") != "EXPLICIT_HD-IL-13_HUMAN_AUTHORIZATION"
            or authorization.get("scope") != "FIRST_OPS15_TO_OPS16_EDGE_ONLY"
            or authorization.get("confirmationPhraseSha256") != expected_confirmation_digest
            or confirmed_at.tzinfo is None or confirmed_at.utcoffset() is None
            or parsed_timestamp < confirmed_at):
        raise DeploymentBlocked("retrospective human authorization is not bound to the exact case")
    recovery_observation = record.get("recoveryObservation")
    if type(recovery_observation) is not dict:
        raise DeploymentBlocked("retrospective current-state observation is incomplete")
    try:
        observed_at = datetime.datetime.fromisoformat(
            recovery_observation.get("observedAt", "").replace("Z", "+00:00"),
        )
    except (AttributeError, ValueError) as error:
        raise DeploymentBlocked("retrospective current-state observation time is invalid") from error
    if (observed_at.tzinfo is None or observed_at.utcoffset() is None
            or parsed_timestamp < observed_at
            or recovery_observation.get("observedAt") != record.get("historicalCurrentObservedAt")
            or recovery_observation.get("migrationFingerprint") != case["migrationFingerprint"]
            or recovery_observation.get("activeOperationsManifestSha256")
            != record.get("recoveryManagerManifestSha256")
            or type(recovery_observation.get("runtimeSnapshot")) is not dict):
        raise DeploymentBlocked("retrospective current-state observation is incomplete")
    recovery_manager_digest = record.get("recoveryManagerManifestSha256")
    try:
        _, recovery_manager = operations.verify_directory(
            root / operations.VERSIONS_DIR / recovery_manager_digest, recovery_manager_digest,
        )
    except (operations.OperationsError, TypeError) as error:
        raise DeploymentBlocked("authenticated retrospective recovery manager inventory is unavailable") from error
    if (not operations.declares_application_target(
            recovery_manager, channel="DEVELOPMENT",
            manifest_sha256=case["applicationReleaseManifestSha256"],
            candidate_sha256=case["applicationCandidateManifestSha256"])):
        raise DeploymentBlocked("retrospective recovery manager does not preserve exact ops-16 authority")
    if recovery_manager_digest not in authenticated and not verify_operations_successor_continuity(
            root, activation_record,
            {"state": "SELECTED", "operationsManifestSha256": recovery_manager_digest},
            through_digest=next_manager["manifestSha256"]):
        raise DeploymentBlocked("retrospective recovery manager does not descend from exact ops-16")
    return record


def _first_operations_edge_assessment(root: Path, ops15_archive: bytes, ops15_bundle: bytes,
                                      ops16_archive: bytes, ops16_bundle: bytes,
                                      maintenance_fd: int) -> dict:
    case = FIRST_OPERATIONS_TRANSITION
    installation = maintenance.installation_identity(root)
    if installation != case["installationId"]:
        raise DeploymentBlocked("retrospective recovery is restricted to the exact HD-IL-13 installation")
    maintenance.assert_available(root, maintenance_fd)
    activation = maintenance.read_record(root)
    if (not activation or activation.get("operationId") != case["activationOperationId"]
            or activation.get("installationId") != installation
            or activation.get("outcome") != "SUCCEEDED"
            or activation.get("lastProvenStage") != "VERIFIED"
            or activation.get("migration") != "SUCCEEDED"
            or activation.get("target", {}).get("manifestSha256")
            != case["applicationReleaseManifestSha256"]
            or activation.get("source", {}).get("manifestSha256")
            != case["sourceStableManifestSha256"]
            or activation.get("source", {}).get("releaseVersion") != "v0.4.0-rc.23"
            or activation.get("target", {}).get("distribution", {}).get("channel") != "DEVELOPMENT"
            or activation.get("target", {}).get("distribution", {}).get("candidateManifestSha256")
            != case["applicationCandidateManifestSha256"]
            or activation.get("target", {}).get("components", {}).get("core")
            != case["applicationCoreArtifactSha256"]
            or activation.get("target", {}).get("distribution", {}).get("operationsManifestSha256")
            != case["predecessor"]["manifestSha256"]
            or activation.get("target", {}).get("distribution", {}).get("sourceUpdatePermitSha256")
            is None):
        raise DeploymentBlocked("the exact successful original V109 activation is not established")
    receipt = _source_receipt_bytes(root)
    receipt_digest = hashlib.sha256(receipt).hexdigest()
    activation_bytes = maintenance._fresh_cutover_module().read_private_evidence(
        root / maintenance.RECORD_NAME,
    )
    activation_digest = hashlib.sha256(activation_bytes).hexdigest()
    if receipt != activation_bytes or receipt_digest != case["activationEvidenceSha256"] \
            or activation_digest != receipt_digest:
        raise DeploymentBlocked("the immutable V109 activation receipt changed or is not byte-identical")
    permit = activation.get("sourceUpdatePermit")
    if (not isinstance(permit, dict) or permit.get("state") != "CONSUMED"
            or permit.get("permitSha256") != activation["target"]["distribution"]["sourceUpdatePermitSha256"]):
        raise DeploymentBlocked("the original one-time source permit is not consumed and bound")
    fresh = maintenance._fresh_cutover_module()
    failed_cutover = fresh.read_journal(root)
    if (failed_cutover is not None
            and (not fresh.is_pre_fence_failure(failed_cutover)
                 or not fresh.source_failure_resolved(root, failed_cutover))):
        raise DeploymentBlocked("an unresolved or post-fence cutover operation is present")
    if maintenance.has_runtime_binding(root) or os.path.lexists(root / DEVELOPMENT_POLICY):
        raise DeploymentBlocked("first-edge reconciliation is limited to the original V109 source")
    release = operations.read_regular(root / ".active-release").decode("ascii").strip()
    active = active_development_target(root, release)
    if not _is_exact_first_v109_development_target(release, active, case):
        raise DeploymentBlocked("active application is not the exact V109 Development candidate")
    _verify_original_v109_runtime_identity(root, installation)
    selected = require_selected_operations(
        root, release, channel="DEVELOPMENT",
        candidate_sha256=case["applicationCandidateManifestSha256"],
    )
    selected_digest = selected["operationsManifestSha256"]
    if selected_digest == case["successor"]["manifestSha256"]:
        raise DeploymentBlocked("a new authenticated selected successor is required as recovery authority")
    verify_operations_successor_continuity(
        root, activation, selected,
        through_digest=case["successor"]["manifestSha256"],
    )
    # Verify the authenticated installed successor chain only as far as ops-16.
    # The supplied ops-15/ops-16 artifacts below establish the missing first edge.
    _verify_recovered_first_edge_artifact(
        ops15_archive, ops15_bundle, case["predecessor"], installed_root=root,
    )
    ops16 = _verify_recovered_first_edge_artifact(
        ops16_archive, ops16_bundle, case["successor"], installed_root=root,
    )
    if (not operations.declares_application_target(
            ops16, channel="DEVELOPMENT",
            manifest_sha256=release,
            candidate_sha256=case["applicationCandidateManifestSha256"])
            or not any(item == {"kind": "operations", "operationsManifestSha256":
                                case["predecessor"]["manifestSha256"]}
                       for item in ops16["predecessors"])):
        raise DeploymentBlocked("authenticated ops-16 does not preserve the exact ops-15 target")
    fingerprint = database_fingerprint(root, maintenance_fd=maintenance_fd)
    if fingerprint != case["migrationFingerprint"]:
        raise DeploymentBlocked("live V109 migration fingerprint differs from the original activation")
    target_manifest, target = target_from_operation_record(root, activation["target"])
    observed = observe_target(
        root, target_manifest, release,
        candidate_manifest_sha256=case["applicationCandidateManifestSha256"],
        distribution=activation["target"]["distribution"],
    )
    if {service: row["ID"] for service, row in observed.items()} != activation.get("verifiedContainers"):
        raise DeploymentBlocked("current application containers differ from the original V109 activation")
    snapshot = _operations_runtime_snapshot(root)
    cutover = fresh.read_journal(root)
    if (cutover is None or cutover.get("operationId") != "84942b15-df32-4bdb-aa2e-69298cabab4c"
            or not fresh.is_pre_fence_failure(cutover)
            or fresh._boundary_crossed(cutover)):
        raise DeploymentBlocked("retrospective reconciliation requires the exact reconciled pre-fence operation")
    historical = fresh.sibling("historical_migration")
    live_rows = historical._target_service_rows(installation)
    # The pre-fence operation observed the previous application: the V109 activation then recreated the
    # containers and changed the configuration identity. Only the four volumes are common to both, and the
    # activation record above already identifies the current containers.
    pre_fence = json.loads(fresh.read_private_evidence(fresh.pre_fence_receipt_path(root, cutover)))
    volumes = fresh.sibling("runtime_identity").volume_inventory(installation)
    if (volumes != pre_fence["sourceObservation"]["volumeIdentities"]
            or volumes["postgres-data"] != cutover["binding"]["sourceVolumeIdentity"]):
        raise DeploymentBlocked("source volumes differ from the reconciled pre-fence observation")
    configuration = fresh.configuration_digest(root, fresh.sibling("recovery"))
    fresh.verify_no_storage_users(historical, live_rows, original_services_allowed=True)
    target_images = release_images(target_manifest)
    return {
        "installationId": installation,
        "historicalActivationOperationId": activation["operationId"],
        "historicalActivationEvidenceSha256": activation_digest,
        "sourceUpdateReceiptSha256": receipt_digest,
        "predecessorManifestSha256": case["predecessor"]["manifestSha256"],
        "successorManifestSha256": case["successor"]["manifestSha256"],
        "historicalInstallResult": case["historicalInstallResult"],
        "applicationTarget": {
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": case["applicationCandidateManifestSha256"],
            "releaseManifestSha256": case["applicationReleaseManifestSha256"],
        },
        "applicationIdentity": {
            "releaseVersion": target_manifest.get("releaseVersion"),
            "coreArtifactSha256": case["applicationCoreArtifactSha256"],
            "runtimeImages": target_images,
        },
        "migrationFingerprint": fingerprint,
        "runtimeSnapshot": snapshot,
        "activeOperationsManifestSha256": selected_digest,
        "backupSetId": case["backupSetId"],
        "sourceVolumeIdentity": cutover["binding"]["sourceVolumeIdentity"],
        "currentConfigurationSha256": configuration,
        "currentObservedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds",
        ).replace("+00:00", "Z"),
        "unavailableHistoricalFacts": [
            "No contemporaneous Operations transition journal or installation-time runtime snapshot exists.",
            "The attestation-bundle digest used by the historical installer was not durably recorded.",
            "The raw historical installer output was not retained as a standalone host artifact; only its operator-session fields are available.",
        ],
    }


def _is_exact_first_v109_development_target(release: str, active: VerifiedTarget | None,
                                           case: dict) -> bool:
    """Compare candidate digest identity independent of its optional sha256: display prefix."""
    candidate_digest = active.candidate_manifest_sha256 if active is not None else None
    return bool(
        release == case["applicationReleaseManifestSha256"]
        and active is not None
        and isinstance(candidate_digest, str)
        and candidate_digest.removeprefix("sha256:") == case["applicationCandidateManifestSha256"]
        and active.channel == "DEVELOPMENT"
        and active.manifest.get("releaseVersion") == "v0.0.0-dev.50353398255"
    )


def _verify_original_v109_runtime_identity(root: Path, installation: str) -> dict:
    """Verify the original unbound source runtime through its canonical project and volumes."""
    if maintenance.has_runtime_binding(root):
        raise DeploymentBlocked("first-edge reconciliation is limited to the original unbound V109 source")
    try:
        project = maintenance.runtime_project(root)
        if project != installation:
            raise DeploymentBlocked("original V109 Compose project differs from the installation identity")
        runtime_identity = maintenance._runtime_identity_module()
        volumes = runtime_identity.volume_inventory(project)
    except DeploymentBlocked:
        raise
    except Exception as error:
        raise DeploymentBlocked("original V109 runtime volume identity is unavailable") from error
    if set(volumes) != set(runtime_identity.VOLUMES):
        raise DeploymentBlocked("original V109 runtime volume identity is incomplete")
    return {"project": project, "volumeIdentities": volumes}


def _persist_first_operations_edge_reconciliation(root: Path, assessment: dict,
                                                   artifacts: dict[str, bytes]) -> dict:
    case = FIRST_OPERATIONS_TRANSITION
    successor = case["successor"]["manifestSha256"]
    directory, record_path, evidence_directory = _retrospective_transition_paths(root, successor)
    names = {
        "ops15Archive": "ops15-archive.tar.gz",
        "ops15Bundle": "ops15-attestation.sigstore.jsonl",
        "ops16Archive": "ops16-archive.tar.gz",
        "ops16Bundle": "ops16-attestation.sigstore.jsonl",
        "installResult": "historical-install-result-projection.json",
    }
    digests = {key: hashlib.sha256(artifacts[key]).hexdigest() for key in names}
    if digests != {
        "ops15Archive": case["predecessor"]["archiveSha256"],
        "ops15Bundle": case["predecessor"]["attestationBundleSha256"],
        "ops16Archive": case["successor"]["archiveSha256"],
        "ops16Bundle": case["successor"]["attestationBundleSha256"],
        "installResult": hashlib.sha256(
            (json.dumps(case["historicalInstallResult"], sort_keys=True, separators=(",", ":"))
             + "\n").encode()
        ).hexdigest(),
    }:
        raise DeploymentBlocked("retrospective evidence bundle differs from the exact approved case")
    if os.path.lexists(directory):
        if directory.is_symlink() or not directory.is_dir() or directory.stat().st_uid != os.geteuid():
            raise DeploymentBlocked("retrospective reconciliation path is unsafe")
        existing_intent = directory / "intent.json"
        if not os.path.lexists(existing_intent):
            raise DeploymentBlocked("an unrecognized retrospective reconciliation directory exists")
        intent = json.loads(_private_transition_file(existing_intent), object_pairs_hook=unique_json_pairs)
        if (intent.get("schemaVersion") != 1 or intent.get("state") != "RECONCILING"
                or intent.get("installationId") != assessment["installationId"]
                or intent.get("evidenceDigests") != digests
                or intent.get("historicalActivationEvidenceSha256")
                != assessment["historicalActivationEvidenceSha256"]):
            raise DeploymentBlocked("conflicting retrospective reconciliation intent requires investigation")
        if os.path.lexists(record_path):
            current, _ = _read_retrospective_record(root, successor)
            if (current.get("state") != "RECONCILED"
                    or current.get("reconciliationId") != intent.get("reconciliationId")
                    or current.get("evidenceDigests") != digests):
                raise DeploymentBlocked("retrospective reconciliation result conflicts with its intent")
            activation = maintenance.read_record(root)
            verified = _verify_retrospective_first_operations_edge(root, activation, successor)
            if verified != current:
                raise DeploymentBlocked("existing retrospective reconciliation failed independent verification")
            return {"result": "ALREADY_RECONCILED", "record": current}
    else:
        directory.mkdir(mode=0o700, parents=True)
        evidence_directory.mkdir(mode=0o700)
        intent = {
            "schemaVersion": 1,
            "state": "RECONCILING",
            "reconciliationId": str(uuid.uuid4()),
            "installationId": assessment["installationId"],
            "historicalActivationEvidenceSha256": assessment["historicalActivationEvidenceSha256"],
            "evidenceDigests": digests,
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="seconds",
            ).replace("+00:00", "Z"),
        }
        _write_private_transition_file(
            directory / "intent.json",
            (json.dumps(intent, sort_keys=True, separators=(",", ":")) + "\n").encode(),
        )
        sync_directory(directory)
    if evidence_directory.is_symlink() or os.path.lexists(evidence_directory) \
            and not evidence_directory.is_dir():
        raise DeploymentBlocked("retrospective evidence directory is unsafe")
    if not evidence_directory.exists():
        evidence_directory.mkdir(mode=0o700)
    for key, name in names.items():
        target = evidence_directory / name
        raw = artifacts[key]
        if os.path.lexists(target):
            if hashlib.sha256(_private_transition_file(target, limit=64 * 1024 * 1024)).hexdigest() \
                    != digests[key]:
                raise DeploymentBlocked("conflicting retained retrospective evidence requires reconciliation")
        else:
            _write_atomic_private_transition_file(target, raw)
    sync_directory(evidence_directory)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    result = {
        "schemaVersion": 1,
        "kind": "RETROSPECTIVE_FIRST_OPERATIONS_TRANSITION",
        "state": "RECONCILED",
        "reconciliationId": intent["reconciliationId"],
        "installationId": assessment["installationId"],
        "historicalActivationOperationId": assessment["historicalActivationOperationId"],
        "historicalActivationEvidenceSha256": assessment["historicalActivationEvidenceSha256"],
        "sourceUpdateReceiptSha256": assessment["sourceUpdateReceiptSha256"],
        "predecessorManifestSha256": assessment["predecessorManifestSha256"],
        "successorManifestSha256": assessment["successorManifestSha256"],
        "predecessorArchiveSha256": case["predecessor"]["archiveSha256"],
        "successorArchiveSha256": case["successor"]["archiveSha256"],
        "predecessorWorkflowRunId": case["predecessor"]["workflowRunId"],
        "successorWorkflowRunId": case["successor"]["workflowRunId"],
        "predecessorRecoveredBundleSha256": case["predecessor"]["attestationBundleSha256"],
        "successorRecoveredBundleSha256": case["successor"]["attestationBundleSha256"],
        "historicalAttestationBundleSha256": None,
        "historicalInstallResult": assessment["historicalInstallResult"],
        "historicalInstallResultSha256": digests["installResult"],
        "evidenceDigests": digests,
        "applicationTarget": assessment["applicationTarget"],
        "applicationIdentity": assessment["applicationIdentity"],
        "migrationFingerprint": assessment["migrationFingerprint"],
        "backupSetId": assessment["backupSetId"],
        "historicalEvidence": {
            "installerExecution": "OPERATOR_SESSION_RESULT",
            "previousSelectedOperationsManifestSha256": case["predecessor"]["manifestSha256"],
            "installedOperationsManifestSha256": case["successor"]["manifestSha256"],
            "historicalEventTime": "NOT_PERSISTED",
            "historicalRuntimeSnapshot": "NOT_PERSISTED",
            "historicalMigrationObservation": "NOT_PERSISTED",
            "historicalAttestationBundleSha256": "NOT_PERSISTED",
        },
        "historicalExecutionProvenance": (
            "Direct selected-ops-15 installer invocation/result retained in the OpenCode operator "
            "execution context; no signed contemporaneous host audit record exists."
        ),
        "unavailableHistoricalFacts": assessment["unavailableHistoricalFacts"],
        "reconciledAt": now,
        "operatorAuthorization": assessment["operatorAuthorization"],
        "recoveryManagerManifestSha256": assessment["activeOperationsManifestSha256"],
        "recoveryObservation": {
            "observedAt": assessment["currentObservedAt"],
            "runtimeSnapshot": assessment["runtimeSnapshot"],
            "migrationFingerprint": assessment["migrationFingerprint"],
            "activeOperationsManifestSha256": assessment["activeOperationsManifestSha256"],
            "sourceVolumeIdentity": assessment["sourceVolumeIdentity"],
            "configurationSha256": assessment["currentConfigurationSha256"],
        },
        "purpose": "HD-IL-13 exact original V109 ops-15→ops-16 first successor edge only",
        "historicalCurrentObservedAt": assessment["currentObservedAt"],
        "authorityLimitations": [
            "This retrospective reconciliation is not a contemporaneous ops-15 transition journal.",
            "It grants no application activation, migration, ownership, enrollment, writer-transfer, or Operations-install authority.",
            "It cannot reconcile a different or later missing Operations transition.",
            "The observed configuration is current; its equality with the pre-activation configuration is not claimed.",
        ],
    }
    temporary = record_path.with_name(f".reconciliation.{uuid.uuid4().hex}.tmp")
    _write_private_transition_file(
        temporary, (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )
    os.replace(temporary, record_path)
    sync_directory(directory)
    sync_directory(directory.parent)
    return {"result": "RECONCILED", "record": result}


def reconcile_first_operations_transition(root_value: str, ops15_archive_value: str,
                                          ops15_bundle_value: str, ops16_archive_value: str,
                                          ops16_bundle_value: str) -> dict:
    """Governed, one-installation retrospective reconciliation of ops-15→ops-16 only."""
    root = maintenance.canonical_root(root_value)
    if any(os.environ.get(key) for key in (
            "DEVLOG_COMPOSE_PROJECT", "DEVLOG_RECOVERY_SAFE_MODE", "DEVLOG_COMPOSE_RELEASE_DIGEST",
            "DEVLOG_MAINTENANCE_FD")):
        raise DeploymentBlocked("first Operations-edge reconciliation refuses inherited runtime overrides")
    artifacts = {
        "ops15Archive": _recovered_artifact_bytes(ops15_archive_value, limit=64 * 1024 * 1024),
        "ops15Bundle": _recovered_artifact_bytes(ops15_bundle_value, limit=2 * 1024 * 1024),
        "ops16Archive": _recovered_artifact_bytes(ops16_archive_value, limit=64 * 1024 * 1024),
        "ops16Bundle": _recovered_artifact_bytes(ops16_bundle_value, limit=2 * 1024 * 1024),
        "installResult": (json.dumps(
            FIRST_OPERATIONS_TRANSITION["historicalInstallResult"],
            sort_keys=True, separators=(",", ":"),
        ) + "\n").encode(),
    }
    fd = acquire_lock(root, timeout=3.0)
    try:
        maintenance.assert_available(root, fd)
        assessment = _first_operations_edge_assessment(
            root, artifacts["ops15Archive"], artifacts["ops15Bundle"],
            artifacts["ops16Archive"], artifacts["ops16Bundle"], fd,
        )
        expected = (
            f"RECONCILE FIRST OPERATIONS EDGE {assessment['installationId']} "
            f"{assessment['successorManifestSha256']}"
        )
        print(json.dumps({
            "result": "READY_FOR_RETROSPECTIVE_CONFIRMATION",
            "installationId": assessment["installationId"],
            "historicalActivationOperationId": assessment["historicalActivationOperationId"],
            "predecessorManifestSha256": assessment["predecessorManifestSha256"],
            "successorManifestSha256": assessment["successorManifestSha256"],
            "activeApplication": assessment["applicationTarget"],
            "migrationFingerprint": assessment["migrationFingerprint"],
            "activeOperationsManifestSha256": assessment["activeOperationsManifestSha256"],
            "unavailableHistoricalFacts": assessment["unavailableHistoricalFacts"],
            "confirmation": expected,
        }, sort_keys=True), flush=True)
        try:
            answer = input("Type the exact retrospective reconciliation confirmation: ")
        except (EOFError, KeyboardInterrupt) as error:
            raise DeploymentBlocked("retrospective reconciliation confirmation was not supplied") from error
        if not hmac.compare_digest(answer, expected):
            raise DeploymentBlocked("retrospective reconciliation confirmation did not match")
        signature_checks.forget()  # the evidence is authenticated again after the confirmation
        repeated = _first_operations_edge_assessment(
            root, artifacts["ops15Archive"], artifacts["ops15Bundle"],
            artifacts["ops16Archive"], artifacts["ops16Bundle"], fd,
        )
        comparable = {key: value for key, value in assessment.items() if key != "currentObservedAt"}
        if {key: value for key, value in repeated.items() if key != "currentObservedAt"} != comparable:
            raise DeploymentBlocked("first Operations-edge evidence changed after confirmation")
        repeated["operatorAuthorization"] = {
            "source": "EXPLICIT_HD-IL-13_HUMAN_AUTHORIZATION",
            "scope": "FIRST_OPS15_TO_OPS16_EDGE_ONLY",
            "confirmedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="seconds",
            ).replace("+00:00", "Z"),
            "confirmationPhraseSha256": hashlib.sha256(expected.encode("utf-8")).hexdigest(),
        }
        result = _persist_first_operations_edge_reconciliation(root, repeated, artifacts)
        # Report success only for evidence that the ordinary continuity check accepts.
        verify_operations_successor_continuity(root, maintenance.read_record(root))
        return result
    finally:
        os.close(fd)


def verify_operations_successor_continuity(root: Path, activation_record: dict,
                                           selected: dict | None = None, *,
                                           through_digest: str | None = None) -> list[dict]:
    """Require exact authenticated installed transitions, optionally stopping at a verified ancestor.

    The walk reads and compares; every signature it needs is then checked, and the chain is returned only
    when all of them are valid. Within an installation command those checks run in parallel.
    """
    with tempfile.TemporaryDirectory(prefix="devlog-ops-transitions-") as evidence:
        signatures = []
        chain = _walk_operations_chain(root, activation_record, selected, through_digest,
                                       Path(evidence), signatures)
        signature_checks.each(verify_operations_provenance, signatures)
        return chain


def _walk_operations_chain(root: Path, activation_record: dict, selected: dict | None,
                           through_digest: str | None, evidence: Path, signatures: list) -> list[dict]:
    """The chain as recorded. It proves nothing until every entry added to signatures is verified."""
    distribution = activation_record.get("target", {}).get("distribution", {})
    historical_digest = distribution.get("operationsManifestSha256")
    if not isinstance(historical_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", historical_digest):
        raise DeploymentBlocked("historical V109 activation has no exact Operations identity")
    selected_state = selected or operations.classify(root).as_dict()
    current_digest = selected_state.get("operationsManifestSha256")
    if selected_state.get("state") != "SELECTED" or not re.fullmatch(r"[0-9a-f]{64}", str(current_digest)):
        raise DeploymentBlocked("current Operations selection is not authenticated")
    if (through_digest is not None
            and not re.fullmatch(r"[0-9a-f]{64}", str(through_digest))):
        raise DeploymentBlocked("Operations continuity boundary is malformed")
    try:
        _, historical_manifest = operations.verify_directory(
            root / operations.VERSIONS_DIR / historical_digest, historical_digest,
        )
    except operations.OperationsError as error:
        raise DeploymentBlocked("historical activation Operations inventory is unavailable") from error
    target = activation_record.get("target", {})
    if not operations.declares_application_target(
            historical_manifest, channel="DEVELOPMENT",
            manifest_sha256=target.get("manifestSha256", ""),
            candidate_sha256=distribution.get("candidateManifestSha256")):
        raise DeploymentBlocked("historical Operations manager did not authorize the exact V109 candidate")
    if current_digest == historical_digest:
        return []

    try:
        source_receipt_bytes = _source_receipt_bytes(root)
        source_receipt = json.loads(source_receipt_bytes)
    except Exception as error:
        raise DeploymentBlocked("immutable V109 source activation receipt is unavailable") from error
    if source_receipt.get("operationId") != activation_record.get("operationId"):
        raise DeploymentBlocked("V109 activation receipt names a different original operation")
    receipt_digest = hashlib.sha256(source_receipt_bytes).hexdigest()
    chain = []
    cursor = current_digest
    seen = set()
    boundary_digest = through_digest or historical_digest
    while cursor != boundary_digest:
        if cursor in seen or len(chain) >= MAX_OPERATIONS_TRANSITIONS:
            raise DeploymentBlocked("Operations successor continuity is cyclic or exceeds its bound")
        seen.add(cursor)
        directory, archive, bundle = _operations_transition_paths(root, cursor)
        record_path = directory / "transition.json"
        if not os.path.lexists(record_path):
            if os.path.lexists(directory):
                raise DeploymentBlocked("partial Operations transition directory cannot use retrospective recovery")
            retrospective = _verify_retrospective_first_operations_edge(
                root, activation_record, cursor, authenticated=frozenset(seen - {cursor}),
            )
            if retrospective is None:
                raise DeploymentBlocked("authenticated Operations successor transition evidence is missing")
            chain.append(retrospective)
            cursor = retrospective["predecessorManifestSha256"]
            continue
        try:
            record = json.loads(_private_transition_file(record_path), object_pairs_hook=unique_json_pairs)
            archive_bytes = _private_transition_file(archive, limit=64 * 1024 * 1024)
            bundle_bytes = _private_transition_file(bundle)
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            raise DeploymentBlocked("authenticated Operations successor transition evidence is missing") from error
        predecessor = record.get("predecessorManifestSha256")
        if (record.get("schemaVersion") != 1 or record.get("state") != "SUCCEEDED"
                or record.get("result") not in {"INSTALLED", "RECONCILED_INSTALLED"}
                or record.get("installationId") != maintenance.installation_identity(root)
                or record.get("successorManifestSha256") != cursor
                or record.get("sourceUpdateReceiptSha256") != receipt_digest
                or not re.fullmatch(r"[0-9a-f]{64}", str(predecessor))
                or hashlib.sha256(archive_bytes).hexdigest() != record.get("archiveSha256")
                or hashlib.sha256(bundle_bytes).hexdigest() != record.get("attestationBundleSha256")
                or record.get("before") != record.get("after")):
            raise DeploymentBlocked("Operations successor transition evidence is inconsistent")
        temporary = evidence / cursor
        temporary.mkdir(mode=0o700)
        archive_path = temporary / "operations.tar.gz"
        bundle_path = temporary / "attestation.sigstore.jsonl"
        archive_path.write_bytes(archive_bytes)
        bundle_path.write_bytes(bundle_bytes)
        with tempfile.TemporaryDirectory(prefix="devlog-ops-transition-") as staging:
            try:
                raw_manifest = operations.extract_archive(archive_path, Path(staging) / "staged")
                manifest = operations.read_manifest_bytes(raw_manifest)
            except operations.OperationsError as error:
                raise DeploymentBlocked("authenticated Operations successor archive is invalid") from error
            if (hashlib.sha256(raw_manifest).hexdigest() != cursor
                    or manifest.get("operationsVersion") != record.get("operationsVersion")
                    or record.get("applicationTargets") != manifest.get("applicationTargets")
                    or record.get("activeApplication") != {
                        "releaseManifestSha256": record["before"]["releaseManifestSha256"],
                        "candidateManifestSha256": record["before"]["candidateManifestSha256"],
                    }
                    or (predecessor == historical_digest and not operations.declares_application_target(
                        manifest, channel="DEVELOPMENT",
                        manifest_sha256=activation_record["target"]["manifestSha256"],
                        candidate_sha256=distribution["candidateManifestSha256"]))):
                raise DeploymentBlocked("Operations successor does not preserve the exact V109 target")
            signatures.append((archive_path, manifest, bundle_path))
        try:
            _, installed_manifest = operations.verify_directory(
                root / operations.VERSIONS_DIR / cursor, cursor,
            )
        except operations.OperationsError as error:
            raise DeploymentBlocked("current Operations inventory is incomplete") from error
        if installed_manifest != manifest or not any(
                item == {"kind": "operations", "operationsManifestSha256": predecessor}
                for item in manifest["predecessors"]):
            raise DeploymentBlocked("Operations predecessor relationship is not exact")
        chain.append(record)
        cursor = predecessor
    if (boundary_digest == historical_digest
            and chain[-1]["predecessorManifestSha256"] != historical_digest):
        raise DeploymentBlocked("authenticated Operations chain does not reach the activation manager")
    return chain


def require_selected_operations(root: Path, target_manifest_sha256: str | None = None, *,
                                channel: str = "STABLE",
                                candidate_sha256: str | None = None) -> dict:
    """The running manager must be the selected operations version that declares the target."""
    try:
        state = operations.classify(root)
    except operations.OperationsError as error:
        raise DeploymentBlocked(str(error)) from error
    if state.state != "SELECTED":
        raise DeploymentBlocked(
            "operations distribution is not installed; install a verified operations bundle first",
        )
    selected = (root / operations.VERSIONS_DIR / state.digest).resolve(strict=True)
    if Path(__file__).resolve().parent != selected:
        raise DeploymentBlocked("run the selected operations version, not another copy of the manager")
    if target_manifest_sha256 is not None and not operations.declares_application_target(
            state.manifest, channel=channel, manifest_sha256=target_manifest_sha256,
            candidate_sha256=candidate_sha256):
        raise DeploymentBlocked(
            "selected operations version does not declare this application target "
            f"as this exact {channel} identity",
        )
    return state.as_dict()


def assert_no_pending_operation(root: Path) -> None:
    record = maintenance.read_record(root)
    if record is None:
        return
    finished = record.get("outcome") in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}
    if not finished or record.get("lastProvenStage") == "DEPLOYMENT_VERIFIED":
        raise DeploymentBlocked("a maintenance operation is pending; run reconcile before changing operations")


def verify_operations_provenance(archive: Path, manifest: dict, bundle: Path | None = None) -> None:
    """The exact archive bytes must carry an attestation from the operations release workflow.

    With bundle, verification is offline against the attestation bundle that was downloaded with the
    release; without it, the attestation is looked up online.
    """
    if manifest["source"]["repository"] != REPOSITORY or \
            manifest["source"]["workflow"]["path"] != OPERATIONS_WORKFLOW:
        raise DeploymentBlocked("operations provenance requires the official release workflow")
    command = [
        "gh", "attestation", "verify", str(archive), "--repo", REPOSITORY,
        "--signer-workflow", f"{REPOSITORY}/{OPERATIONS_WORKFLOW}",
        "--signer-digest", manifest["source"]["workflow"]["sha"],
        "--source-ref", "refs/heads/main", "--source-digest", manifest["source"]["sha"],
        "--predicate-type", OPERATIONS_PREDICATE, "--deny-self-hosted-runners", "--format", "json",
    ]
    if bundle is not None:
        command += ["--bundle", str(bundle)]
    try:
        output = signature_checks.run(command, f"Operations {manifest.get('operationsVersion', '')}".strip())
    except development_candidate.SignatureFailure as error:
        raise DeploymentBlocked(f"operations provenance verification failed: {error}") from error
    try:
        statements = json.loads(output)
    except ValueError as error:
        raise DeploymentBlocked("operations provenance verification returned malformed evidence") from error
    if type(statements) is not list or not statements:
        raise DeploymentBlocked("operations provenance verification found no attestation")


def _baseline_chain_application_identity(root: Path, installation: str, maintenance_fd: int,
                                         environment: dict) -> tuple[str, str]:
    """Return the candidate and release recorded at the chain tip; Core verifies this value against its own chain."""
    if not re.fullmatch(r"devlog-[0-9a-f]{16}", installation):
        raise DeploymentBlocked("the installation identity is malformed")
    query = (
        "SELECT COALESCE((SELECT r.candidate_manifest_sha256 || ' ' || r.release_manifest_sha256 "
        "FROM prospective_installation_successor_receipts r "
        "JOIN prospective_installation_baselines b ON b.baseline_id = r.baseline_id "
        "WHERE b.installation_id = '" + installation + "' "
        "ORDER BY r.recorded_at DESC, r.receipt_id DESC LIMIT 1), "
        "(SELECT b.candidate_manifest_sha256 || ' ' || b.release_manifest_sha256 "
        "FROM prospective_installation_baselines b WHERE b.installation_id = '" + installation + "'), '')"
    )
    try:
        completed = subprocess.run(
            [str(root / "compose.sh"), "exec", "-T", "postgres", "psql", "-X", "-U", "devlog_bootstrap",
             "-d", "devlog_ai", "-v", "ON_ERROR_STOP=1", "-Atc", query],
            cwd=root, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
            pass_fds=(maintenance_fd,), timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DeploymentBlocked("the recorded application identity could not be read") from error
    parts = completed.stdout.decode("ascii", errors="strict").strip().split(" ")
    if completed.returncode or len(parts) != 2 or not all(re.fullmatch(r"[0-9a-f]{64}", part) for part in parts):
        raise DeploymentBlocked("the recorded application identity is unavailable or malformed")
    return parts[0], parts[1]


def record_baseline_successor(root: Path, maintenance_fd: int, predecessor: str, successor: str,
                              archive: Path, bundle: Path | None, manifest: dict) -> dict | None:
    """Ask Core to append continuity evidence after a verified manager transition."""
    if maintenance.historical_operation_pending(root):
        raise DeploymentBlocked("an unresolved operational outcome prevents baseline succession")
    prior_operation = maintenance.read_record(root)
    if maintenance.is_recoverable_pre_boundary_failure(prior_operation):
        # Recovery-safe tool activation must not inspect or start the stopped
        # application; consume baseline continuity after that outcome is
        # reconciled by its protected workflow.
        return {"deferred": "unresolved failed pre-boundary outcome"}
    fresh = maintenance._fresh_cutover_module()
    cutover_journal = fresh.read_journal(root)
    if (cutover_journal and cutover_journal.get("outcome") == "FAILED_PRE_BOUNDARY"
            and not fresh.source_failure_resolved(root, cutover_journal)):
        return {"deferred": "unresolved failed cutover outcome"}
    if not maintenance.has_runtime_binding(root):
        # Only a released installation can hold a baseline. A source whose failed cutover was reconciled
        # before fencing also keeps Compose commands blocked, so do not ask its database.
        return None
    environment = dict(os.environ, DEVLOG_MAINTENANCE_FD=str(maintenance_fd))
    try:
        migration = subprocess.run(
            [str(root / "compose.sh"), "exec", "-T", "postgres", "psql", "-X", "-U",
             "devlog_bootstrap", "-d", "devlog_ai", "-v", "ON_ERROR_STOP=1", "-Atc",
             # V111 is the forward transition-persistence capability; V110 alone is insufficient.
             "SELECT (SELECT count(*) FROM flyway_schema_history "
             "WHERE version IN ('110', '111') AND success) = 2"],
            cwd=root, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
            pass_fds=(maintenance_fd,), timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DeploymentBlocked("Core migration state could not be checked before succession") from error
    if migration.returncode:
        raise DeploymentBlocked("Core migration state is unavailable before succession")
    if migration.stdout.strip() == b"f":
        return None
    if migration.stdout.strip() != b"t":
        raise DeploymentBlocked("Core returned malformed baseline migration evidence")
    installation = maintenance.installation_identity(root)
    if not fresh._prospective_baseline_recorded(root, installation, maintenance_fd):
        # Nothing to continue: a corrected manager must stay installable when the baseline could not be established.
        return None
    active = fresh._baseline_runtime_observations(root, installation)
    if active["operationsDigest"] != successor:
        raise DeploymentBlocked("Core baseline consumer did not observe the selected successor manager")
    selected_target = active_development_target(root, active["releaseDigest"])
    if selected_target is None or not operations.declares_application_target(
            manifest, channel="DEVELOPMENT", manifest_sha256=active["releaseDigest"],
            candidate_sha256=active["candidateDigest"]):
        raise DeploymentBlocked("successor does not declare the exact active authenticated application")

    secret = fresh._baseline_secret(root)
    observation = fresh._baseline_configuration_observation(root, active["rows"], secret)
    configuration_sha = hashlib.sha256(observation.encode("utf-8")).hexdigest()
    attestation_sha = hashlib.sha256(bundle.read_bytes()).hexdigest() if bundle is not None else None
    # ADR-093 D5: the chain tip's recorded application identity is the source of the transition.
    source_identity = _baseline_chain_application_identity(root, installation, maintenance_fd, environment)
    transition = {
        "schemaVersion": 2,
        "installationId": installation,
        "predecessorOperationsManifestSha256": predecessor,
        "successorOperationsManifestSha256": successor,
        "archiveSha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "attestationBundleSha256": attestation_sha,
        "source": manifest["source"],
        "candidateManifestSha256": active["candidateDigest"],
        "releaseManifestSha256": active["releaseDigest"],
        "configurationObservationSha256": configuration_sha,
        "runtimeObservationSha256": active["runtimeSha256"],
        "stateObservationSha256": active["stateSha256"],
        "migrationFingerprint": active["migrationFingerprint"],
        "applicationTransition": {
            "fromCandidateManifestSha256": source_identity[0],
            "fromReleaseManifestSha256": source_identity[1],
            "toCandidateManifestSha256": active["candidateDigest"],
            "toReleaseManifestSha256": active["releaseDigest"],
        },
    }
    transition_body = json.dumps(transition, sort_keys=True, separators=(",", ":"))
    transition_sha = hashlib.sha256(transition_body.encode("utf-8")).hexdigest()
    local_mac = fresh._baseline_successor_evidence_mac(
        installation, predecessor, successor, active["candidateDigest"], active["releaseDigest"],
        configuration_sha, active["runtimeSha256"], active["stateSha256"], transition_sha, secret,
        application_transition=transition_sha,
    )
    arguments = [
        "successor", predecessor, successor, active["candidateDigest"], active["releaseDigest"],
        fresh.BASELINE_CONFIG_SCHEMA, configuration_sha, active["runtimeSha256"],
        active["stateSha256"], transition_sha, local_mac, transition_sha,
    ]
    command = [str(root / "compose.sh"), "personal-installation-baseline", *arguments]
    try:
        completed = subprocess.run(
            command, cwd=root, env=environment,
            input=(observation + "\n" + transition_body + "\n").encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(maintenance_fd,),
            timeout=120, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DeploymentBlocked("Core baseline succession could not be reconciled") from error
    if completed.returncode:
        # The typed Core operation is idempotent for the exact transition
        # evidence, so a lost response is reconciled by one identical call.
        try:
            completed = subprocess.run(
                command, cwd=root, env=environment,
                input=(observation + "\n" + transition_body + "\n").encode("utf-8"),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(maintenance_fd,),
                timeout=120, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise DeploymentBlocked("Core baseline succession outcome remains uncertain") from error
    if completed.returncode:
        raise DeploymentBlocked("Core refused or could not reconcile baseline successor evidence")
    output = completed.stdout.decode("utf-8", errors="strict").strip()
    if output.startswith("NO_BASELINE "):
        return None
    if not output.startswith(("Recorded baseline=", "Reconciled baseline=")):
        raise DeploymentBlocked("Core returned malformed baseline successor reconciliation evidence")
    return {"coreReconciliation": output, "transitionEvidenceSha256": transition_sha}


def install_operations(root_value: str, archive_value: str, *, bundle_value: str | None = None,
                       verify_provenance=verify_operations_provenance) -> dict:
    """Install an attested operations bundle as a versioned, atomically selected directory."""
    root = maintenance.canonical_root(root_value)
    archive = Path(archive_value).absolute()
    if archive.is_symlink() or not archive.is_file():
        raise DeploymentBlocked("operations archive is missing or unsafe")
    with tempfile.TemporaryDirectory(prefix="devlog-operations-") as temporary:
        staged = Path(temporary) / "bundle"
        try:
            manifest_bytes = operations.extract_archive(archive, staged)
            manifest = operations.read_manifest_bytes(manifest_bytes)
        except operations.OperationsError as error:
            raise DeploymentBlocked(str(error)) from error
        bundle = Path(bundle_value).absolute() if bundle_value else None
        if bundle is not None and (bundle.is_symlink() or not bundle.is_file()):
            raise DeploymentBlocked("operations attestation bundle is missing or unsafe")
        verify_provenance(archive, manifest, bundle)
        fd = acquire_lock(root, timeout=3.0)
        try:
            maintenance.assert_available(root, fd)
            assert_no_pending_operation(root)
            runtime = maintenance.released_runtime(root, verify_volumes=True)
            if runtime is not None:
                if "runtime_identity.py" not in manifest["files"]:
                    raise DeploymentBlocked("this Operations bundle does not support the released Compose runtime")
                project = run_command(
                    [sys.executable, "-I", "-B", str(staged / "maintenance.py"), "runtime-project", str(root)],
                    cwd=root, timeout=60,
                )
                if project != runtime["project"]:
                    raise DeploymentBlocked("incoming Operations does not resolve the released Compose runtime")
            continuity_record = None
            active_release = operations.read_regular(root / ".active-release").decode("ascii").strip() \
                if (root / ".active-release").is_file() else None
            active_target = active_development_target(root, active_release) if active_release else None
            active_candidate = (
                active_target.candidate_manifest_sha256.removeprefix("sha256:")
                if active_target else None
            )
            establishes_active_target = bool(
                active_target and operations.declares_application_target(
                    manifest, channel="DEVELOPMENT", manifest_sha256=active_release,
                    candidate_sha256=active_candidate,
                )
            )
            if establishes_active_target:
                if bundle is None:
                    raise DeploymentBlocked(
                        "an Operations successor for the active Development application requires its offline attestation bundle",
                    )
                current = operations.classify(root)
                successor_digest = hashlib.sha256(manifest_bytes).hexdigest()
                existing_directory, _, _ = _operations_transition_paths(root, successor_digest)
                existing_path = existing_directory / "transition.json"
                if os.path.lexists(existing_path):
                    try:
                        existing = json.loads(
                            _private_transition_file(existing_path), object_pairs_hook=unique_json_pairs,
                        )
                    except (json.JSONDecodeError, TypeError, ValueError) as error:
                        raise DeploymentBlocked("Operations transition is uncertain; reconcile before retry") from error
                    if (existing.get("state") == "SUCCEEDED"
                            and current.state == "SELECTED" and current.digest == successor_digest
                            and existing.get("archiveSha256") == _file_sha256(archive)
                            and existing.get("attestationBundleSha256") == _file_sha256(bundle)):
                        result = {"result": "ALREADY_SELECTED",
                                  "operationsManifestSha256": successor_digest}
                        result["installationId"] = maintenance.installation_identity(root)
                        return result
                    predecessor = existing.get("predecessorManifestSha256")
                    if predecessor != current.digest and current.digest != successor_digest:
                        raise DeploymentBlocked("Operations transition intent no longer matches the selected predecessor")
                    before = existing.get("before")
                else:
                    if current.state != "SELECTED":
                        raise DeploymentBlocked("active Development successor requires a selected Operations predecessor")
                    predecessor = current.digest
                    before = _operations_runtime_snapshot(root)
                if not any(item == {"kind": "operations", "operationsManifestSha256": predecessor}
                           for item in manifest["predecessors"]):
                    raise DeploymentBlocked("active Development successor must name the exact installed Operations predecessor")
                continuity_record = _begin_operations_transition(
                    root, predecessor, successor_digest, archive, bundle, manifest, before,
                )
            try:
                result = operations.install(root, staged, manifest_bytes, manifest)
            except operations.OperationsError as error:
                raise DeploymentBlocked(str(error)) from error
            if continuity_record is not None:
                after = _operations_runtime_snapshot(root)
                baseline_reconciliation = record_baseline_successor(
                    root, fd, predecessor, successor_digest, archive, bundle, manifest,
                )
                if baseline_reconciliation is not None:
                    result["prospectiveBaselineSuccessor"] = baseline_reconciliation
                _complete_operations_transition(
                    root, continuity_record, after,
                    "INSTALLED" if result.get("result") == "INSTALLED" else "RECONCILED_INSTALLED",
                )
        finally:
            os.close(fd)
    result["installationId"] = maintenance.installation_identity(root)
    return result


def protected_configuration(root: Path) -> dict[str, str]:
    names = (".env", ".project", "keycloak/devlog-realm.json",
              *(f"secrets/{name}" for name in SECRET_CONTRACT["secrets"]))
    if os.path.lexists(root / DEVELOPMENT_POLICY):
        names += (DEVELOPMENT_POLICY,)
    if maintenance.has_runtime_binding(root):
        names += (".compose-project", ".fresh-cutover-target.json")
    hashes = {}
    for name in names:
        path = root / name
        if path.is_symlink() or not path.is_file() or path.parent.is_symlink():
            raise DeploymentBlocked("protected installation configuration is missing or unsafe")
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def database_fingerprint(root: Path, *, maintenance_fd=None) -> str:
    failed = maintenance.read_fresh_cutover_record(root)
    if failed is None:
        return _read_fingerprint(root)
    fresh = maintenance._fresh_cutover_module()
    fd = None
    try:
        if maintenance_fd is None:
            fd = maintenance.acquire_observation_lock(root)
        else:
            maintenance.validate_inherited(root, maintenance_fd)
        if (fresh.read_journal(root) != failed
                or failed["binding"]["installationId"] != maintenance.installation_identity(root)
                or maintenance.has_runtime_binding(root) or maintenance.historical_operation_pending(root)
                or not fresh.source_failure_resolved(root, failed)):
            raise DeploymentBlocked("migration observation requires a reconciled original source")
        observed = fresh.resolved_source_observation(root, failed)
        record = maintenance.read_record(root)
        if not record or record["lastProvenStage"] not in {"VERIFIED", "TARGET_STARTED", "DEPLOYMENT_VERIFIED"}:
            raise DeploymentBlocked("migration observation lacks an active deployment identity")
        identity = record["target"]
        distribution = identity.get("distribution", {})
        candidate = distribution.get("candidateManifestSha256")
        require_selected_operations(root, identity["manifestSha256"],
                                    channel=distribution.get("channel", "STABLE"), candidate_sha256=candidate)
        runtime, _ = target_from_operation_record(root, identity)
        installation = record["installationId"]
        historical = fresh.sibling("historical_migration")

        def verified_ids():
            rows = observe_target(root, runtime, identity["manifestSha256"],
                                  candidate_manifest_sha256=candidate, distribution=distribution)
            containers = historical._target_service_rows(installation)
            fresh.verify_no_storage_users(historical, containers, original_services_allowed=True)
            if (fresh.sibling("runtime_identity").volume_inventory(installation) != observed["volumeIdentities"]
                    or (not candidate and (fresh.container_identity(containers) != observed["sourceContainersSha256"]
                                           or "runningIdentitySha256" in observed
                                           and fresh.running_identity(containers) != observed["runningIdentitySha256"]))):
                raise DeploymentBlocked("migration observation source or storage changed")
            ids = {row["Config"]["Labels"]["com.docker.compose.service"]: row["Id"] for row in containers}
            if (len(containers) != len(rows) or ids.keys() != rows.keys()
                    or any(not re.fullmatch(r"[a-f0-9]{64}", value)
                           or not value.startswith(rows[name]["ID"]) for name, value in ids.items())):
                raise DeploymentBlocked("migration observation container identities differ from Compose")
            return ids

        ids = verified_ids()
        fingerprint = _read_fingerprint(root, ids)
        if ids != verified_ids():
            raise DeploymentBlocked("runtime changed during migration observation")
        return fingerprint
    except fresh.CutoverBlocked as error:
        raise DeploymentBlocked(str(error)) from error
    finally:
        if fd is not None:
            os.close(fd)


def _read_fingerprint(root: Path, ids=None) -> str:
    def prefix(service):
        if ids is None:
            return [str(root / "compose.sh"), "exec", "-T", service]
        # Fixed argv only, pinned to observed containers. No Compose exec permission.
        return ["docker", "exec", ids[service]]

    flyway_sql = (
        "SELECT COALESCE(string_agg(COALESCE(version,'') || ':' || "
        "COALESCE(checksum::text,'') || ':' || success::text, E'\\n' "
        "ORDER BY installed_rank), '') FROM flyway_schema_history"
    )
    try:
        flyway = subprocess.run(
            [*prefix("postgres"), "psql", "-X", "-U", "devlog_bootstrap",
             "-d", "devlog_ai", "-v", "ON_ERROR_STOP=1", "-Atc", flyway_sql],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        observed = subprocess.run(
            [*prefix("ai-engine"), "python", "-I", "-B", "-c",
             schema_contract.OBSERVER_SOURCE, "/data"],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DeploymentBlocked("database migration state could not be read") from error
    if flyway.returncode or observed.returncode:
        raise DeploymentBlocked("database migration history or AI Engine schema is unavailable")
    try:
        observation = json.loads(observed.stdout)
    except ValueError as error:
        raise DeploymentBlocked("AI Engine schema observation is malformed") from error
    history = flyway.stdout.decode("utf-8", errors="strict").strip().splitlines()
    if not history or any(not row.endswith(":true") for row in history):
        raise DeploymentBlocked("Flyway history is empty or contains unsuccessful migrations")
    try:
        sqlite_state = schema_contract.normalize(observation, schema_contract.load_contract())
    except schema_contract.SchemaContractError as error:
        raise DeploymentBlocked(str(error)) from error
    return schema_contract.state_digest(history, sqlite_state)


def preflight(root_value: str, target_dir_value: str,
              maintenance_fd: int | None = None, *,
              verified_target: VerifiedTarget | None = None,
              allow_source_transition: bool = False) -> dict:
    root = maintenance.canonical_root(root_value)
    maintenance.assert_available(root, maintenance_fd)
    installation_id = maintenance.installation_identity(root)
    values = check_installation(root)
    # Fail fast, before any Docker or network work: the selected operations
    # version must be this manager and must declare the target release.
    target_dir = Path(target_dir_value).resolve(strict=True)
    target_path = target_dir / "release-manifest.json"
    if target_path.is_symlink() or not target_path.is_file():
        raise DeploymentBlocked("target release manifest is missing or unsafe")
    if verified_target is None:
        # This branch is intentionally Stable-only. Development attestations
        # never fall through to the official release verifier.
        verified_target = resolve_stable_target(target_dir, artifacts=True)
    if (target_path.read_bytes() != verified_target.manifest_bytes
            or hashlib.sha256(verified_target.manifest_bytes).hexdigest()
            != verified_target.release_manifest_sha256):
        raise DeploymentBlocked("resolved target manifest bytes changed before preflight")
    target = verified_target.manifest
    channel_candidate = verified_target.candidate_manifest_sha256
    selected_operations = require_selected_operations(
        root, verified_target.release_manifest_sha256,
        channel=verified_target.channel,
        candidate_sha256=(channel_candidate.removeprefix("sha256:")
                          if channel_candidate else None),
    )
    target_policy = None
    if verified_target.channel == "DEVELOPMENT":
        if allow_source_transition:
            target_policy = {"scope": "ONE_TIME_SOURCE_UPDATE"}
        else:
            target_policy = development_policy(root)
        if (not channel_candidate or not verified_target.candidate_directory
                or not verified_target.payload_digest or not verified_target.verification_evidence):
            raise DeploymentBlocked("Development target proof is incomplete")
        try:
            candidate_manifest, current_candidate_id = development_candidate.verify_candidate(
                verified_target.candidate_directory,
            )
        except development_candidate.CandidateError as error:
            raise DeploymentBlocked("Development candidate failed operational re-verification") from error
        if (current_candidate_id != channel_candidate
                or candidate_manifest["payload"]["digest"] != verified_target.payload_digest
                or hashlib.sha256(
                    (verified_target.candidate_directory / "releaseManifest.artifact").read_bytes()
                ).hexdigest() != verified_target.release_manifest_sha256):
            raise DeploymentBlocked("Development candidate identity changed after resolution")
    elif verified_target.channel != "STABLE":
        raise DeploymentBlocked("deployment target channel is unknown")
    if target.get("manifestSchemaVersion") != 3:
        raise DeploymentBlocked("target release does not provide the strict v3 compatibility contract")
    contract = target.get("upgradeCompatibility", {})
    if type(contract) is not dict or type(contract.get("pairs")) is not list:
        raise DeploymentBlocked("target release compatibility declarations are invalid")
    active_digest = None
    configured = component_refs(values)
    source_verified_target = None
    selector = root / ".active-release"
    if selector.is_symlink():
        raise DeploymentBlocked("active release selector is unsafe")
    if selector.exists():
        active_digest = selector.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", active_digest):
            raise DeploymentBlocked("active release selector is malformed")
        active_manifest_path = root / "releases" / active_digest / "release-manifest.json"
        if (active_manifest_path.is_symlink() or not active_manifest_path.is_file()
                or hashlib.sha256(active_manifest_path.read_bytes()).hexdigest() != active_digest):
            raise DeploymentBlocked("active verified release evidence is missing or changed")
        source_verified_target = active_development_target(root, active_digest)
        active_manifest = (
            source_verified_target.manifest
            if source_verified_target is not None
            else verify_manifest_with_release_tool(active_manifest_path, artifacts=False)
        )
        source_claim = identity_from_manifest(active_manifest, active_manifest_path.read_bytes())["components"]
    else:
        # A legacy v2 installation may not retain its manifest. These local
        # references only narrow the candidates; the candidate's signed
        # manifest and observed containers below establish identity.
        source_claim = configured
    if (source_verified_target is not None
            and verified_target.channel != "DEVELOPMENT"):
        raise DeploymentBlocked("automatic Development-to-Stable channel switching is not supported")
    if allow_source_transition and source_verified_target is not None:
        raise DeploymentBlocked(
            "one-time source-update permit is available only from a non-Development predecessor",
        )
    if allow_source_transition and (verified_target.channel != "DEVELOPMENT"
            or transition_source(root, channel_candidate)["releaseManifestSha256"]
            != verified_target.release_manifest_sha256):
        raise DeploymentBlocked("one-time transition target differs from selected Operations")
    if verified_target.channel == "DEVELOPMENT":
        candidate_manifest, _ = development_candidate.verify_candidate(
            verified_target.candidate_directory,
        )
        if candidate_manifest["compatibility"]["predecessorManifestSha256"] != (
                "sha256:" + (active_digest or "")):
            raise DeploymentBlocked("Development target does not name this exact active predecessor")
    matching = []
    for pair in contract["pairs"]:
        source = pair.get("source", {})
        artifacts = source.get("artifacts", {})
        if (all(artifacts.get(component) == source_claim.get(component) for component in source_claim)
                and (active_digest is None or source.get("manifestSha256") == active_digest)):
            matching.append(pair)
    if len(matching) != 1:
        raise DeploymentBlocked("no unique exact source-to-target compatibility pair matches this installation")
    pair = matching[0]
    if pair["configuration"]["sourceSha256"] != pair["configuration"]["targetSha256"]:
        raise DeploymentBlocked("configuration contract changes require an unsupported operator transformation")
    local_secret_contract = hashlib.sha256(
        json.dumps(SECRET_CONTRACT, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if pair["secretContractSha256"] != local_secret_contract:
        raise DeploymentBlocked("target secret contract differs from the supported unchanged secret contract")
    source_version = pair["source"]["releaseVersion"]
    if source_verified_target is not None:
        source_bytes = source_verified_target.manifest_bytes
        if hashlib.sha256(source_bytes).hexdigest() != pair["source"]["manifestSha256"]:
            raise DeploymentBlocked("retained Development predecessor differs from compatibility evidence")
    else:
        source_bytes = source_asset(source_version, "release-manifest.json", 2 * 1024**2)
        if hashlib.sha256(source_bytes).hexdigest() != pair["source"]["manifestSha256"]:
            raise DeploymentBlocked("official source manifest digest does not match compatibility declaration")
    with tempfile.TemporaryDirectory(prefix="devlog-source-manifest-") as temporary:
        source_path = Path(temporary) / "release-manifest.json"
        source_path.write_bytes(source_bytes)
        source_manifest_value = (
            source_verified_target.manifest
            if source_verified_target is not None
            else verify_manifest_with_release_tool(source_path, artifacts=False)
        )
        if source_manifest_value["manifestSchemaVersion"] not in (2, 3):
            raise DeploymentBlocked("source is not a supported standalone release")
        bundle = source_manifest_value["artifacts"]["standalone"]["asset"]
        source_bundle = Path(temporary) / "source-bundle"
        target_bundle = Path(temporary) / "target-bundle"
        if source_verified_target is not None:
            verified_bundle(
                root / "releases" / active_digest, source_manifest_value, source_bundle,
            )
        else:
            (Path(temporary) / bundle).write_bytes(
                source_asset(source_version, bundle, bundle_validator.MAX_BUNDLE_BYTES),
            )
            verified_bundle(Path(temporary), source_manifest_value, source_bundle)
        verified_bundle(target_dir, target, target_bundle)
        if (configuration_digest(source_bundle) != pair["configuration"]["sourceSha256"]
                or configuration_digest(target_bundle) != pair["configuration"]["targetSha256"]):
            raise DeploymentBlocked("compatibility declaration does not match the signed configuration contracts")
        if (root / "compose.yaml").is_symlink() or not (root / "compose.yaml").is_file():
            raise DeploymentBlocked("installation Compose template is missing or unsafe")
        if active_digest is None and (root / "compose.yaml").read_bytes() != (source_bundle / "compose.yaml").read_bytes():
            raise DeploymentBlocked("installed Compose template differs from the verified legacy bundle")
    source_identity = identity_from_manifest(source_manifest_value, source_bytes)
    if (source_identity["releaseVersion"] != pair["source"]["releaseVersion"]
            or source_manifest_value["source"]["sha"] != pair["source"]["sourceSha"]
            or source_identity["components"] != pair["source"]["artifacts"]):
        raise DeploymentBlocked("official source release manifest does not match the exact declared pair")
    if source_verified_target is not None:
        previous_record = maintenance.read_record(root) or released_transition(root)
        previous_identity = active_release_identity(previous_record)
        if not previous_identity or previous_identity["manifestSha256"] != active_digest:
            raise DeploymentBlocked("Development predecessor operation identity is unavailable")
        source_identity["distribution"] = previous_identity["distribution"]
    if active_digest is not None and source_identity["manifestSha256"] != active_digest:
        raise DeploymentBlocked("selected active release and verified source identity differ")

    observed_source_manifest = (
        runtime_manifest(source_manifest_value, source_verified_target)
        if source_verified_target is not None else source_manifest_value
    )
    by_service = observe_runtime(root, observed_source_manifest)
    current_migration = database_fingerprint(root, maintenance_fd=maintenance_fd)
    if current_migration != pair["migration"]["sourceFingerprint"]:
        raise DeploymentBlocked("observed database migration fingerprint is not the declared source state")
    require_free_space(root)
    target_identity = identity_for_target(verified_target, selected_operations, target_policy)
    if (target_identity["manifestSha256"] == source_identity["manifestSha256"]
            or target_identity["releaseVersion"] == source_identity["releaseVersion"]):
        raise DeploymentBlocked("target must be a different verified release")
    return {
        "result": "COMPATIBLE",
        "installationId": installation_id,
        "operations": selected_operations,
        "source": source_identity,
        "target": target_identity,
        "targetChannel": verified_target.channel,
        "verifiedTarget": verified_target,
        "targetPolicy": target_policy,
        "installedSource": source_identity,
        "selectedTarget": target_identity,
        "configured": configured,
        "compatibilityPair": {
            "sourceManifestSha256": pair["source"]["manifestSha256"],
            "migration": pair["migration"],
            "configuration": pair["configuration"],
            "observedSourceFingerprint": current_migration,
        },
        "runtime": {name: by_service[name]["Image"] for name in SERVICES},
        "sourceManifest": source_manifest_value,
        "sourceManifestBytes": source_bytes,
        "sourceRuntimeManifest": observed_source_manifest,
        "protectedConfiguration": protected_configuration(root),
    }


def require_free_space(root: Path) -> None:
    if shutil.disk_usage(root).free < 5 * 1024**3:
        raise DeploymentBlocked("at least 5 GiB free disk space is required for verified staging and backup")


DIAGNOSTIC_LIMIT = 1500
# Secret-shaped values never reach an error message, whatever the child printed.
SECRET_SHAPES = (
    re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]+"),
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+"),
    re.compile(r"(?i)(?:password|passwd|secret|token|authorization|api[_-]?key)\s*[=:]\s*\S+"),
    re.compile(r"://[^\s/@:]+:[^\s/@]+@"),
)


def operation_name(argv: list[str]) -> str:
    """Name the failed operation without its arguments, which may carry sensitive values."""
    name = Path(argv[0]).name
    words = [argument for argument in argv[1:] if not argument.startswith("-")]
    if name in {"compose.sh", "docker"} and words:
        return f"{name} {words[0]}"
    if name.startswith("python") and words and re.fullmatch(r"[\w./-]+\.py", words[0]):
        # Only a named script is reported; inline code (python -c) may carry sensitive text.
        script = Path(words[0]).name
        subcommand = words[1] if len(words) > 1 and re.fullmatch(r"[a-z][a-z-]*", words[1]) else ""
        return f"{name} {script} {subcommand}".rstrip()
    return name


def redacted_tail(output: bytes | None, environment: dict | None = None) -> str:
    """Bounded last lines of a child's stderr with secret-shaped and secret-named values removed."""
    text = (output or b"").decode("utf-8", errors="replace")
    values = {value for key, value in (environment or os.environ).items()
              if re.search(r"PASSWORD|SECRET|KEY|TOKEN", key) and len(value) >= 8}
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "<redacted>")
    for shape in SECRET_SHAPES:
        text = shape.sub("<redacted>", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return " | ".join(lines)[-DIAGNOSTIC_LIMIT:] or "no diagnostic output"


def run_command(argv: list[str], *, cwd: Path, env: dict | None = None,
                pass_fds: tuple[int, ...] = (), timeout: int = 300) -> str:
    operation = operation_name(argv)
    try:
        result = subprocess.run(
            argv, cwd=cwd, env=env, pass_fds=pass_fds,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise DeploymentBlocked(f"required operation timed out: {operation} (limit {timeout}s)") from error
    except OSError as error:
        raise DeploymentBlocked(
            f"required operation could not start: {operation} ({error.strerror or type(error).__name__})"
        ) from error
    if result.returncode:
        raise DeploymentBlocked(
            f"required operation failed: {operation} exited with status {result.returncode}; "
            f"diagnostic: {redacted_tail(result.stderr or result.stdout, env)}"
        )
    return result.stdout.decode("utf-8", errors="strict").strip()


def durable_stage(root: Path, record: dict, stage: str) -> None:
    record["lastProvenStage"] = stage
    maintenance.write_record(root, record)


def make_release_compose(template: Path, output: Path, release_dir: Path,
                         manifest: dict) -> None:
    text = template.read_text(encoding="utf-8")
    images = {
        "CORE_IMAGE": manifest["artifacts"]["images"]["core"],
        "AI_ENGINE_IMAGE": manifest["artifacts"]["images"]["ai-engine"],
        "FRONTEND_IMAGE": manifest["artifacts"]["images"]["frontend"],
        "POSTGRES_IMAGE": manifest["infrastructure"]["images"]["postgres"]["image"],
        "KEYCLOAK_IMAGE": manifest["infrastructure"]["images"]["keycloak"]["image"],
    }
    for key, image in images.items():
        message = (
            "verified release image required"
            if key in {"CORE_IMAGE", "AI_ENGINE_IMAGE", "FRONTEND_IMAGE"}
            else "verified infrastructure image required"
        )
        token = "${" + key + ":?" + message + "}"
        if text.count(token) != 1:
            raise DeploymentBlocked("verified Compose template has an unexpected image contract")
        text = text.replace(token, image)
    # The realm import is installation-owned: bootstrap has already rendered
    # its origin. Keep that configuration and mount only release-owned scripts.
    for name in ("keycloak-secrets.sh", "postgres-init.sh"):
        old = f"${{INSTALL_ROOT}}/{name}"
        new = f"${{INSTALL_ROOT}}/releases/{release_dir.name}/{name}"
        if text.count(old) != 1:
            raise DeploymentBlocked("verified Compose template has an unexpected installation-control mount")
        text = text.replace(old, new)
    output.write_text(text, encoding="utf-8")
    output.chmod(0o600)
    with output.open("rb") as stream:
        os.fsync(stream.fileno())
    if text.count("restart: unless-stopped") != len(SERVICES):
        raise DeploymentBlocked("Compose services do not declare the reviewed restart policy")
    maintenance_text = text.replace("restart: unless-stopped", 'restart: "no"')
    maintenance_output = output.with_name("compose-maintenance.yaml")
    maintenance_output.write_text(maintenance_text, encoding="utf-8")
    maintenance_output.chmod(0o600)
    with maintenance_output.open("rb") as stream:
        os.fsync(stream.fileno())


def install_release(root: Path, target_dir: Path, target: dict, manifest_digest: str,
                   verified_target: VerifiedTarget | None = None) -> None:
    releases = root / "releases"
    if releases.is_symlink():
        raise DeploymentBlocked("release directory must not be a symlink")
    releases.mkdir(mode=0o700, exist_ok=True)
    release_dir = releases / manifest_digest
    if release_dir.is_symlink():
        raise DeploymentBlocked("target release directory is unsafe")
    temporary = Path(tempfile.mkdtemp(prefix=f".{manifest_digest}.staging-", dir=releases))
    try:
        assets = {"release-manifest.json": manifest_digest}
        for key in ("standalone", "deploymentManager", "compatibilityReport"):
            asset = target["artifacts"][key]
            assets[asset["asset"]] = asset["sha256"]
        for name, digest in assets.items():
            source = target_dir / name
            if source.is_symlink() or not source.is_file():
                raise DeploymentBlocked("verified target release asset is missing or unsafe")
            destination = temporary / name
            shutil.copyfile(source, destination)
            with destination.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise DeploymentBlocked("verified release input changed before staging")
                os.fsync(stream.fileno())
        extracted = temporary / "install-files"
        verified_bundle(temporary, target, extracted)
        compose_path = temporary / "compose.yaml"
        compose_manifest = (
            runtime_manifest(target, verified_target)
            if verified_target is not None else target
        )
        make_release_compose(
            extracted / "compose.yaml", compose_path, release_dir, compose_manifest,
        )
        for name in ("keycloak-secrets.sh", "postgres-init.sh"):
            shutil.copyfile(extracted / name, temporary / name)
            with (temporary / name).open("rb") as stream:
                os.fsync(stream.fileno())
        shutil.rmtree(extracted)
        sync_directory(temporary)
        if release_dir.exists():
            if not release_dir.is_dir() or {
                path.name for path in release_dir.iterdir()
            } != {path.name for path in temporary.iterdir()}:
                raise DeploymentBlocked("staged release inventory differs from the verified release")
            for expected in temporary.iterdir():
                installed = release_dir / expected.name
                if installed.is_symlink() or not installed.is_file() or installed.read_bytes() != expected.read_bytes():
                    raise DeploymentBlocked("staged release bytes differ from the verified release")
        else:
            os.replace(temporary, release_dir)
        if verified_target is not None and verified_target.channel == "DEVELOPMENT":
            retain_development_candidate(root, verified_target)
        sync_directory(releases)
        sync_directory(root)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def retain_development_candidate(root: Path, target: VerifiedTarget) -> Path:
    if target.channel != "DEVELOPMENT" or not target.candidate_manifest_sha256:
        raise DeploymentBlocked("Development retention requires a verified candidate identity")
    digest = target.candidate_manifest_sha256.removeprefix("sha256:")
    objects = root / "development-candidates"
    if objects.is_symlink():
        raise DeploymentBlocked("Development recovery directory is unsafe")
    objects.mkdir(mode=0o700, exist_ok=True)
    if objects.stat().st_mode & 0o077:
        raise DeploymentBlocked("Development recovery directory permissions are unsafe")
    destination = objects / digest
    if destination.is_symlink():
        raise DeploymentBlocked("retained Development candidate path is unsafe")
    if destination.exists():
        try:
            existing, existing_id = development_candidate.verify_candidate(destination)
        except development_candidate.CandidateError as error:
            raise DeploymentBlocked("existing retained Development material is invalid") from error
        if existing_id != target.candidate_manifest_sha256:
            raise DeploymentBlocked("existing retained Development identity conflicts")
        for source in target.candidate_directory.iterdir():
            saved = destination / source.name
            if source.is_symlink() or not source.is_file() or saved.is_symlink() or not saved.is_file():
                raise DeploymentBlocked("retained Development material inventory is incomplete")
            if source.read_bytes() != saved.read_bytes():
                raise DeploymentBlocked("retained Development material differs from the verified candidate")
        return destination
    temporary = Path(tempfile.mkdtemp(prefix=f".{digest}.staging-", dir=objects))
    try:
        for source in target.candidate_directory.iterdir():
            if source.is_symlink() or not source.is_file():
                raise DeploymentBlocked("Development recovery material is unsafe")
            saved = temporary / source.name
            shutil.copyfile(source, saved)
            with saved.open("rb") as stream:
                os.fsync(stream.fileno())
        os.chmod(temporary, 0o700)
        try:
            candidate, retained_id = development_candidate.verify_candidate(temporary)
        except development_candidate.CandidateError as error:
            raise DeploymentBlocked("staged Development recovery material failed verification") from error
        if (retained_id != target.candidate_manifest_sha256
                or candidate["payload"]["digest"] != target.payload_digest):
            raise DeploymentBlocked("staged Development recovery material identity differs")
        sync_directory(temporary)
        os.rename(temporary, destination)
        sync_directory(objects)
        sync_directory(root)
        return destination
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def activate_release(root: Path, manifest_digest: str,
                     verified_target: VerifiedTarget | None = None,
                     operations_state: dict | None = None,
                     policy: dict | None = None) -> None:
    marker = root / ".active-development-target.json"
    if verified_target is not None and verified_target.channel == "DEVELOPMENT":
        if not operations_state or not policy or not verified_target.candidate_manifest_sha256:
            raise DeploymentBlocked("Development activation proof is incomplete")
        marker_data = {
            "schemaVersion": 1,
            "channel": "DEVELOPMENT",
            "candidateManifestSha256": verified_target.candidate_manifest_sha256.removeprefix("sha256:"),
            "releaseManifestSha256": manifest_digest,
            "operationsManifestSha256": operations_state["operationsManifestSha256"],
            "installationScope": policy["scope"],
        }
        temporary_marker = root / f".active-development-target.{os.getpid()}.tmp"
        if temporary_marker.exists() or temporary_marker.is_symlink() or marker.is_symlink():
            raise DeploymentBlocked("Development selector path is unsafe or already in use")
        with temporary_marker.open("x", encoding="utf-8") as stream:
            json.dump(marker_data, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_marker, marker)
        sync_directory(root)
    elif marker.exists() or marker.is_symlink():
        if marker.is_symlink() or not marker.is_file():
            raise DeploymentBlocked("active Development selector is unsafe")
        marker.unlink()
        sync_directory(root)
    temporary = root / f".active-release.{os.getpid()}.tmp"
    if temporary.exists() or temporary.is_symlink():
        raise DeploymentBlocked("temporary release selector path already exists")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(manifest_digest + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, root / ".active-release")
    sync_directory(root)


def sync_directory(path: Path) -> None:
    directory_fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def observe_target(root: Path, target: dict, expected_manifest_digest: str, *,
                  identity_only=False, candidate_manifest_sha256: str | None = None,
                  distribution: dict | None = None) -> dict:
    selector = root / ".active-release"
    if selector.is_symlink() or not selector.is_file():
        raise DeploymentBlocked("active target selector is unavailable or unsafe")
    if selector.read_text(encoding="ascii").strip() != expected_manifest_digest:
        raise DeploymentBlocked("active release selector does not name the exact target manifest")
    marker = root / ".active-development-target.json"
    if candidate_manifest_sha256 is not None:
        try:
            active = json_file(marker)
        except DeploymentBlocked as error:
            raise DeploymentBlocked("active Development runtime identity is unavailable") from error
        if (active.get("channel") != "DEVELOPMENT"
                or active.get("candidateManifestSha256") != candidate_manifest_sha256
                or active.get("releaseManifestSha256") != expected_manifest_digest
                or distribution is not None
                and (active.get("operationsManifestSha256")
                     != distribution["operationsManifestSha256"]
                     or active.get("installationScope") != distribution["installationScope"])):
            raise DeploymentBlocked("active Development candidate differs from the exact operation target")
    elif marker.exists() or marker.is_symlink():
        raise DeploymentBlocked("Stable target observation refuses a Development selector")
    if identity_only:
        return observe_runtime(root, target, stopped=None)
    return observe_runtime(root, target)


def target_from_operation_record(root: Path, identity: dict) -> tuple[dict, VerifiedTarget]:
    """Re-establish channel-specific authority from the operation's retained material."""
    digest = identity["manifestSha256"]
    directory = root / "releases" / digest
    path = directory / "release-manifest.json"
    if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise DeploymentBlocked("journal target manifest is missing or changed")
    distribution = identity.get("distribution")
    if distribution is None:
        manifest = verify_manifest_with_release_tool(path, artifacts=False)
        target = VerifiedTarget("STABLE", manifest, path.read_bytes(), digest, None, None, None, None)
        if identity_from_manifest(manifest, target.manifest_bytes) != identity:
            raise DeploymentBlocked("Stable operation target differs from its verified journal identity")
        return manifest, target
    if distribution.get("channel") != "DEVELOPMENT":
        raise DeploymentBlocked("journal target distribution policy is unknown")
    record = maintenance.read_record(root)
    if distribution["installationScope"] == "ONE_TIME_SOURCE_UPDATE":
        if record is None:
            record = released_transition(root)
        permit = record.get("sourceUpdatePermit") if record else None
        if (not permit or permit.get("state") != "CONSUMED"
                or permit.get("permitSha256") != distribution.get("sourceUpdatePermitSha256")
                or source_update_permit_digest(permit) != permit.get("permitSha256")):
            raise DeploymentBlocked("one-time Development transition permit is unavailable")
        policy = {"scope": "ONE_TIME_SOURCE_UPDATE"}
        source_update_permit_sha256 = permit["permitSha256"]
    else:
        policy = development_policy(root)
        if policy["scope"] != distribution["installationScope"]:
            raise DeploymentBlocked("Development installation policy differs from the original operation")
        source_update_permit_sha256 = None
    candidate_dir = root / "development-candidates" / distribution["candidateManifestSha256"]
    try:
        candidate, candidate_id = development_candidate.verify_candidate(candidate_dir)
    except development_candidate.CandidateError as error:
        raise DeploymentBlocked("retained Development target cannot be reverified") from error
    raw = path.read_bytes()
    evidence_path = candidate_dir / "verification-evidence.json"
    if (candidate_id != "sha256:" + distribution["candidateManifestSha256"]
            or candidate["payload"]["digest"] != distribution["payloadDigest"]
            or hashlib.sha256(raw).hexdigest() != digest
            or raw != (candidate_dir / "releaseManifest.artifact").read_bytes()
            or not evidence_path.is_file()
            or hashlib.sha256(development_candidate.canonical_bytes(
                json.loads(evidence_path.read_text(encoding="utf-8")),
            )).hexdigest() != distribution["verificationEvidenceSha256"]):
        raise DeploymentBlocked("retained Development target identity differs from its journal")
    operations_digest = distribution["operationsManifestSha256"]
    try:
        _, operations_manifest = operations.verify_directory(
            root / operations.VERSIONS_DIR / operations_digest, operations_digest,
        )
    except operations.OperationsError as error:
        raise DeploymentBlocked("original Development Operations authorization is unavailable") from error
    if not operations.declares_application_target(
            operations_manifest, channel="DEVELOPMENT", manifest_sha256=digest,
            candidate_sha256=candidate_id.removeprefix("sha256:")):
        raise DeploymentBlocked("retained Operations bundle does not authorize this Development target")
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    verified = VerifiedTarget(
        "DEVELOPMENT", json_file(candidate_dir / "releaseManifest.artifact"),
        raw, digest, candidate_id, candidate_dir, candidate["payload"]["digest"], evidence,
        candidate,
    )
    rebuilt = identity_for_target(verified, {
        "operationsManifestSha256": operations_digest,
    }, policy, source_update_permit_sha256)
    if rebuilt != identity:
        raise DeploymentBlocked("Development operation identity does not match retained evidence")
    return runtime_manifest(verified.manifest, verified), verified


def restore_verified_restart_policy(root: Path, target: dict, fd: int, *, healthy: bool) -> dict:
    maintenance.validate_inherited(root, fd)
    record = maintenance.read_record(root)
    if not record or record["outcome"] != "SUCCEEDED" or record["migration"] != "SUCCEEDED":
        raise DeploymentBlocked("restart policy requires a verified successful deployment")
    digest = record["target"]["manifestSha256"]
    path = root / "releases" / digest / "release-manifest.json"
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise DeploymentBlocked("verified target manifest path is unsafe")
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise DeploymentBlocked("verified target manifest has changed")
    candidate_id = record["target"].get("distribution", {}).get("candidateManifestSha256")
    rows = observe_target(
        root, target, digest, identity_only=not healthy,
        candidate_manifest_sha256=candidate_id,
        distribution=record["target"].get("distribution"),
    )
    ids = {name: row["ID"] for name, row in rows.items()}
    if record.get("verifiedContainers", ids) != ids:
        raise DeploymentBlocked("running installation no longer matches the verified target containers")
    pending = [row["ID"] for row in rows.values() if row["RestartPolicy"] != "unless-stopped"]
    if record["lastProvenStage"] == "VERIFIED" and pending:
        raise DeploymentBlocked("restart policies changed after the recorded operation")
    if pending:
        # A previous process may have replaced the record but died before
        # syncing its directory. Reestablish durability before any Docker write.
        maintenance.write_record(root, record)
        # The deployment proof must already be durable. Docker can update a
        # subset before returning an error or losing the client connection.
        run_command(["docker", "update", "--restart", "unless-stopped", *pending],
                    cwd=root, pass_fds=(fd,), timeout=30)
        rows = observe_target(
            root, target, digest, identity_only=not healthy,
            candidate_manifest_sha256=candidate_id,
            distribution=record["target"].get("distribution"),
        )
    if ({name: row["ID"] for name, row in rows.items()} != ids
            or any(row["RestartPolicy"] != "unless-stopped" for row in rows.values())):
        raise DeploymentBlocked("restart policies could not be proven for the same target containers")
    if record["lastProvenStage"] != "VERIFIED":
        durable_stage(root, record, "VERIFIED")
    if record.get("sourceUpdatePermit"):
        # Backups deliberately omit the mutable deployment journal. Retain the
        # completed, consumed operation as evidence, never as a new authorization.
        receipt = root / ".source-update-receipt.json"
        data = operations.read_regular(root / maintenance.RECORD_NAME)
        if not os.path.lexists(receipt):
            maintenance._fresh_cutover_module().write_new_evidence(receipt, data)
        if operations.read_regular(receipt) != data:
            raise DeploymentBlocked("source transition receipt conflicts with verified deployment")
    return rows


def restore_restart_policy(root_value: str) -> dict:
    root = maintenance.canonical_root(root_value)
    check_installation(root)
    require_selected_operations(root)
    fd = acquire_lock(root)
    try:
        record = maintenance.read_record(root)
        if not record or record["outcome"] != "SUCCEEDED":
            raise DeploymentBlocked("restart policy requires a verified successful deployment")
        target, _verified_target = target_from_operation_record(root, record["target"])
        rows = restore_verified_restart_policy(root, target, fd, healthy=False)
        return {"result": "RESTART_POLICY_RESTORED", "deploymentOutcome": "SUCCEEDED",
                "restartPolicy": "RESTORED", "installationId": record["installationId"],
                "observedServices": {name: {"state": row.get("State", "UNKNOWN"),
                                           "health": row.get("Health") or "UNKNOWN"}
                                     for name, row in rows.items()}}
    finally:
        os.close(fd)


def abandon_update(root_value: str, *, input_stream=None, output_stream=None) -> dict:
    """Close an update that was killed before its migration, and start the original services again (Story 0324).

    The lock excludes a running update and its child processes, which inherit it. An interruption leaves the
    operation open, so the same command resumes it.
    """
    root = maintenance.canonical_root(root_value)
    check_installation(root)
    require_selected_operations(root)
    fd = acquire_lock(root)
    try:
        record = maintenance.read_record(root)
        if record is None or record["outcome"] in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}:
            raise DeploymentBlocked("there is no open update to abandon; nothing was changed")
        if not maintenance.can_abandon(record):
            raise DeploymentBlocked(
                "the update may have started its migration and cannot be abandoned; nothing was changed. "
                "Run reconcile and consult Story 0295 isolated recovery",
            )
        installed = record["source"]
        source, _verified = target_from_operation_record(root, installed)
        distribution = installed.get("distribution")

        def observe() -> dict[str, str]:
            rows = observe_target(
                root, source, installed["manifestSha256"], identity_only=True,
                candidate_manifest_sha256=(distribution or {}).get("candidateManifestSha256"),
                distribution=distribution,
            )
            return {name: row["ID"] for name, row in rows.items()}

        containers = observe()
        print(
            f"The update {installed['releaseVersion']} -> {record['target']['releaseVersion']} of "
            f"{record['installationId']} stopped at {record['lastProvenStage']}, before any migration.\n"
            "Abandoning it starts the original services again. No data is changed. Proceed? [y/N] ",
            file=output_stream or sys.stderr, end="", flush=True,
        )
        if (input_stream or sys.stdin).readline().strip().lower() not in {"y", "yes"}:
            raise DeploymentBlocked("operator kept the update open; nothing was changed")
        durable_stage(root, record, "RESTORING_SOURCE")
        for service in SERVICES:
            run_command([str(root / "compose.sh"), "start", service], cwd=root,
                        env={**os.environ, "DEVLOG_MAINTENANCE_FD": str(fd)}, pass_fds=(fd,), timeout=60)
        wait_source_healthy(root, source)
        if observe() != containers:
            raise DeploymentBlocked("original source containers changed while they were started")
        # What the active release declares for its own database. A release without declarations has nothing to compare.
        declared = {pair["migration"]["targetFingerprint"]
                    for pair in source.get("upgradeCompatibility", {}).get("pairs", [])}
        if declared and database_fingerprint(root, maintenance_fd=fd) not in declared:
            raise DeploymentBlocked("observed database migration fingerprint is not the declared source state")
        record["outcome"] = "FAILED_PRE_MIGRATION"
        maintenance.write_record(root, record)
        return {"result": "UPDATE_ABANDONED", "installationId": record["installationId"],
                "operationId": record["operationId"], "activeRelease": installed["releaseVersion"],
                "migration": "NOT_ATTEMPTED",
                "migrationFingerprint": "VERIFIED" if declared else "NOT_DECLARED"}
    finally:
        os.close(fd)


def wait_source_healthy(root: Path, source: dict) -> None:
    deadline = time.monotonic() + 300
    while True:
        rows = compose_status(root)
        if all((row.get("State"), row.get("Health")) == ("running", "healthy")
               for row in rows.values()):
            observe_runtime(root, source)
            return
        if time.monotonic() >= deadline:
            raise DeploymentBlocked("source service health was not restored")
        time.sleep(2)


def retain_source_manifest(root: Path, plan: dict) -> None:
    releases = root / "releases"
    release_dir = releases / plan["source"]["manifestSha256"]
    if releases.is_symlink() or release_dir.is_symlink():
        raise DeploymentBlocked("source release evidence directory is unsafe")
    release_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = release_dir / "release-manifest.json"
    if path.is_symlink():
        raise DeploymentBlocked("source release manifest path is unsafe")
    raw = plan["sourceManifestBytes"]
    if path.exists():
        if not path.is_file() or path.read_bytes() != raw:
            raise DeploymentBlocked("retained source manifest differs from verified release")
        return
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    for directory in (release_dir, releases, root):
        sync_directory(directory)


def validate_backup_prerequisites(root: Path, backup: Path, identity: Path) -> None:
    recovery = root / "recovery.py"
    run_command(
        [sys.executable, "-I", "-B", str(recovery), "preflight",
         "--installation", str(root), "--output", str(backup), "--identity", str(identity)],
        cwd=root,
    )


def assert_no_legacy_backup_process(root: Path) -> None:
    names = {b"backup.sh", b"recover.sh", b"recovery.py"}
    absolute_names = {os.fsencode(root / os.fsdecode(name)) for name in names}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = entry.joinpath("cmdline").read_bytes().split(b"\0")
            current_directory = entry.joinpath("cwd").readlink()
        except OSError:
            continue
        if any(token in absolute_names or (current_directory == root and token.removeprefix(b"./") in names)
               for token in command):
            raise DeploymentBlocked(
                "legacy backup/recovery process is present; finish its maintenance window before bootstrapping"
            )


def check_legacy_installation(root: Path, manifest: dict, bundle: Path) -> None:
    values = check_installation(root)
    if (root / ".active-release").exists() or (root / ".active-release").is_symlink():
        raise DeploymentBlocked("control bootstrap is only for legacy installations")
    if (root / operations.SELECTOR).exists() or (root / operations.SELECTOR).is_symlink():
        raise DeploymentBlocked("control bootstrap is only for installations without operations distribution")
    if any(values.get(f"{service.upper().replace('-', '_')}_IMAGE") != image
           for service, image in release_images(manifest).items()):
        raise DeploymentBlocked("configured legacy images differ from the verified source release")
    assert_controls(root, legacy_bundle=bundle)
    for name in ("compose.yaml", "bootstrap.sh", "keycloak-secrets.sh", "postgres-init.sh"):
        path = root / name
        if path.is_symlink() or not path.is_file() or path.read_bytes() != (bundle / name).read_bytes():
            raise DeploymentBlocked("legacy installation files differ from the verified standalone bundle")
    observe_runtime(root, manifest, stopped=True)
    assert_no_legacy_backup_process(root)


def bootstrap_controls(root_value: str, source_dir_value: str, *, input_stream=None, output_stream=None) -> dict:
    """Install lock-aware stable controls as a separate, explicitly authorized migration."""
    root = maintenance.canonical_root(root_value)
    source_dir = Path(source_dir_value).resolve(strict=True)
    temporary = tempfile.TemporaryDirectory(prefix="devlog-legacy-controls-")
    with temporary:
        manifest = verify_manifest_with_release_tool(source_dir / "release-manifest.json", artifacts=False)
        if manifest["manifestSchemaVersion"] != 2:
            raise DeploymentBlocked("control bootstrap requires a verified schema-v2 standalone release")
        bundle = Path(temporary.name) / "bundle"
        verified_bundle(source_dir, manifest, bundle)
        return install_legacy_controls(root, manifest, bundle, input_stream, output_stream)


def install_legacy_controls(root: Path, manifest: dict, bundle: Path, input_stream, output_stream) -> dict:
    maintenance.assert_available(root)
    check_legacy_installation(root, manifest, bundle)
    ask = input_stream or sys.stdin
    tell = output_stream or sys.stderr
    print(
        "Install shared-lock-aware backup, Compose, recovery and maintenance controls. "
        "All services must remain stopped; this does not update application images or data. "
        "Proceed? [y/N] ",
        file=tell, end="", flush=True,
    )
    if ask.readline().strip().lower() not in {"y", "yes"}:
        raise DeploymentBlocked("operator declined the control bootstrap")
    fd = acquire_lock(root, timeout=3.0)
    staged = []
    try:
        maintenance.assert_available(root, fd)
        check_legacy_installation(root, manifest, bundle)
        manager_dir = Path(__file__).resolve().parent
        for name in CONTROL_FILES:
            destination = root / name
            with tempfile.NamedTemporaryFile(dir=root, prefix=f".{name}.bootstrap-", delete=False) as outgoing:
                staged.append((Path(outgoing.name), destination))
                outgoing.write((manager_dir / name).read_bytes())
                os.fchmod(outgoing.fileno(), 0o755 if name.endswith(".sh") else 0o600)
                outgoing.flush()
                os.fsync(outgoing.fileno())
        check_legacy_installation(root, manifest, bundle)
        for path, destination in staged:
            os.replace(path, destination)
            sync_directory(root)
        return {
            "result": "CONTROLS_INSTALLED",
            "installationId": maintenance.installation_identity(root),
            "controls": list(CONTROL_FILES),
            "servicesRemainStopped": True,
        }
    finally:
        for path, _ in staged:
            path.unlink(missing_ok=True)
        os.close(fd)


def update(root_value: str, target_dir_value: str, backup_value: str,
           identity_value: str, *, input_stream=None, output_stream=None,
           verified_target: VerifiedTarget | None = None,
           source_update_permit: bool = False) -> dict:
    root = maintenance.canonical_root(root_value)
    target_dir = Path(target_dir_value).resolve(strict=True)
    backup = Path(backup_value).absolute()
    identity = Path(identity_value).absolute()
    if backup.is_symlink() or identity.is_symlink():
        raise DeploymentBlocked("backup destination and recovery identity must not be symlinks")
    plan = preflight(
        str(root), str(target_dir), verified_target=verified_target,
        allow_source_transition=source_update_permit,
    )
    validate_backup_prerequisites(root, backup, identity)
    ask = input_stream or sys.stdin
    tell = output_stream or sys.stderr
    requested_target = (
        f"Development candidate {verified_target.candidate_manifest_sha256} "
        f"(embedded {verified_target.release_manifest_sha256})"
        if verified_target is not None and verified_target.channel == "DEVELOPMENT"
        else plan["target"]["releaseVersion"]
    )
    confirmation_sha256 = None
    if source_update_permit:
        confirmation = (
            f"AUTHORIZE ONE-TIME SOURCE UPDATE {plan['installationId']} "
            f"{plan['source']['manifestSha256']} "
            f"{plan['target']['distribution']['candidateManifestSha256']} "
            f"{plan['target']['manifestSha256']} "
            f"{plan['operations']['operationsManifestSha256']}"
        )
        print(
            f"Update {plan['source']['releaseVersion']} -> {requested_target} "
            f"for {plan['installationId']} will stop all services and create a verified backup.\n"
            "This is a one-time exact-candidate transition; it does not enable future Development "
            "updates. No automatic data rollback is possible.\n"
            f"Type exactly: {confirmation}\n> ",
            file=tell, end="", flush=True,
        )
        if ask.readline().rstrip("\r\n") != confirmation:
            raise DeploymentBlocked("operator did not provide the exact source-update confirmation")
        confirmation_sha256 = hashlib.sha256(confirmation.encode("ascii")).hexdigest()
    else:
        print(
            f"Update {plan['source']['releaseVersion']} -> {requested_target} "
            f"for {plan['installationId']} will stop all services and create a verified backup. "
            "No automatic data rollback is possible. Proceed? [y/N] ",
            file=tell, end="", flush=True,
        )
        if ask.readline().strip().lower() not in {"y", "yes"}:
            raise DeploymentBlocked("operator declined the update")

    fd = acquire_lock(root, timeout=3.0)
    try:
        current = preflight(
            str(root), str(target_dir), fd, verified_target=verified_target,
            allow_source_transition=source_update_permit,
        )
        if current != plan:
            raise DeploymentBlocked("installation or release evidence changed after confirmation")
        validate_backup_prerequisites(root, backup, identity)
        if source_update_permit:
            return deploy_under_lock(
                root, target_dir, backup, identity, plan, fd,
                source_update_confirmation_sha256=confirmation_sha256,
            )
        return deploy_under_lock(root, target_dir, backup, identity, plan, fd)
    finally:
        os.close(fd)


def image_present(root: Path, image: str) -> bool:
    """Local check only: no registry is contacted."""
    try:
        run_command(["docker", "image", "inspect", "--format", "{{.Id}}", image], cwd=root, timeout=20)
    except DeploymentBlocked:
        return False
    return True


def download_images(root: Path, target: dict) -> None:
    for image in release_images(target).values():
        if not image_present(root, image):
            run_command(["docker", "pull", "--quiet", "--platform", "linux/amd64", image], cwd=root, timeout=1800)
            if not image_present(root, image):
                raise DeploymentBlocked("a target image is not available after its download")


def verify_backup(root: Path, backup: Path, identity: Path, plan: dict, fd: int) -> dict:
    run_command(
        [str(root / "backup.sh"), str(backup), str(identity)],
        cwd=root, env={**os.environ, "DEVLOG_MAINTENANCE_FD": str(fd)},
        pass_fds=(fd,), timeout=1800,
    )
    verified = json.loads(run_command(
        [sys.executable, "-I", "-B", str(root / "recovery.py"), "verify",
         "--backup", str(backup), "--identity", str(identity)],
        cwd=root, timeout=1800,
    ))
    expected_release = {
        f"{service.upper().replace('-', '_')}_IMAGE": image
        for service, image in plan["runtime"].items()
    }
    if (verified.get("result") != "VERIFIED"
            or verified.get("installationId") != plan["installationId"]
            or verified.get("release") != expected_release
            or plan["source"]["manifestSha256"] not in verified.get("retainedReleaseManifests", [])):
        raise DeploymentBlocked("verified backup does not match the installation and exact source release")
    return verified


def deploy_under_lock(root: Path, target_dir: Path, backup: Path, identity: Path,
                      plan: dict, fd: int, *,
                      source_update_confirmation_sha256: str | None = None) -> dict:
    source = plan.get("sourceRuntimeManifest", plan["sourceManifest"])
    target_digest = plan["target"]["manifestSha256"]
    target_path = target_dir / "release-manifest.json"
    target = json_file(target_path)
    if hashlib.sha256(target_path.read_bytes()).hexdigest() != target_digest:
        raise DeploymentBlocked("target manifest changed after verification")
    verified_target = plan["verifiedTarget"]
    if verified_target.release_manifest_sha256 != target_digest:
        raise DeploymentBlocked("deployment plan target channel identity changed")
    if verified_target.channel == "DEVELOPMENT":
        if plan.get("targetPolicy", {}).get("scope") == "ONE_TIME_SOURCE_UPDATE":
            policy_path = root / DEVELOPMENT_POLICY
            if policy_path.exists() or policy_path.is_symlink():
                raise DeploymentBlocked(
                    "permanent Development policy appeared after one-time transition authorization",
                )
        else:
            development_policy(root)
        try:
            candidate_manifest, candidate_id = development_candidate.verify_candidate(
                verified_target.candidate_directory,
            )
        except development_candidate.CandidateError as error:
            raise DeploymentBlocked("Development target failed verification before staging") from error
        if (candidate_id != verified_target.candidate_manifest_sha256
                or candidate_manifest["payload"]["digest"] != verified_target.payload_digest):
            raise DeploymentBlocked("Development candidate changed before staging")
    runtime_target = runtime_manifest(target, verified_target)
    # Nothing is stopped or recorded yet: a failed or interrupted download leaves the installation as it was.
    download_images(root, runtime_target)
    require_free_space(root)
    original_rows = observe_runtime(root, source)
    original_ids = {name: row["ID"] for name, row in original_rows.items()}
    record = maintenance.new_record(root, plan["source"], plan["target"])
    env = {**os.environ, "DEVLOG_MAINTENANCE_FD": str(fd)}
    target_env = {**env, "DEVLOG_COMPOSE_RELEASE_DIGEST": target_digest}
    compose = root / "compose.sh"
    stopping = False
    try:
        durable_stage(root, record, "CONFIRMED")
        retain_source_manifest(root, plan)
        durable_stage(root, record, "QUIESCING")
        stopping = True
        for service in reversed(SERVICES):
            run_command([str(compose), "stop", service], cwd=root, env=env, pass_fds=(fd,))
        observe_runtime(root, source, stopped=True)
        durable_stage(root, record, "WRITERS_STOPPED")
        backup_verified = verify_backup(root, backup, identity, plan, fd)
        observe_runtime(root, source, stopped=True)
        record["backupSetId"] = backup_verified["backupSetId"]
        durable_stage(root, record, "BACKUP_VERIFIED")
        if plan.get("targetChannel") == "DEVELOPMENT" and (
                plan.get("targetPolicy", {}).get("scope") == "ONE_TIME_SOURCE_UPDATE"):
            if (source_update_confirmation_sha256 is None
                    or not re.fullmatch(r"[0-9a-f]{64}", source_update_confirmation_sha256)):
                raise DeploymentBlocked("one-time source-update confirmation proof is unavailable")
            permit = make_source_update_permit(
                plan, record, backup_verified, source_update_confirmation_sha256,
            )
            record["sourceUpdatePermit"] = permit
            distribution = record["target"]["distribution"]
            distribution["installationScope"] = "ONE_TIME_SOURCE_UPDATE"
            distribution["sourceUpdatePermitSha256"] = permit["permitSha256"]
            durable_stage(root, record, "BACKUP_VERIFIED")
            permit["state"] = "CONSUMED"
            permit["permitSha256"] = source_update_permit_digest(permit)
            distribution["sourceUpdatePermitSha256"] = permit["permitSha256"]
        durable_stage(root, record, "STAGING_TARGET")
        install_release(root, target_dir, target, target_digest, verified_target)
        durable_stage(root, record, "TARGET_STAGED")
        for image in release_images(runtime_target).values():
            if not image_present(root, image):
                raise DeploymentBlocked("a downloaded target image is no longer present")
        durable_stage(root, record, "TARGET_IMAGES_READY")
        observe_runtime(root, source, stopped=True)
        if protected_configuration(root) != plan["protectedConfiguration"]:
            raise DeploymentBlocked("protected installation configuration changed before activation")

        # Set the conservative in-memory boundary first. Even a failed
        # directory sync may already have published the POSSIBLE marker.
        record["migration"] = "POSSIBLE"
        durable_stage(root, record, "MIGRATION_POSSIBLE")
        activate_release(
            root, target_digest, verified_target,
            plan["operations"], plan["targetPolicy"],
        )
        durable_stage(root, record, "TARGET_SELECTED")
        run_command(
            [str(compose), "create", "--force-recreate", "--pull", "never"],
            cwd=root, env=target_env, pass_fds=(fd,), timeout=300,
        )
        created = observe_runtime(root, runtime_target, stopped=True)
        if any(row["State"] != "created" or row["RestartPolicy"] != "no"
               or row["ID"] in original_ids.values() for row in created.values()):
            raise DeploymentBlocked("target containers were not newly created with restart disabled")
        durable_stage(root, record, "TARGET_CREATED")
        run_command(
            [str(compose), "up", "-d", "--no-recreate", "--pull", "never", "--wait", "--wait-timeout", "300"],
            cwd=root, env=target_env, pass_fds=(fd,), timeout=360,
        )
        durable_stage(root, record, "TARGET_STARTED")
        candidate_id = plan["target"].get("distribution", {}).get("candidateManifestSha256")
        rows = observe_target(
            root, runtime_target, target_digest,
            candidate_manifest_sha256=candidate_id,
            distribution=plan["target"].get("distribution"),
        )
        if plan.get("targetChannel") == "DEVELOPMENT":
            selected_operations_after = operations.classify(root).as_dict()
            if selected_operations_after != plan["operations"]:
                raise DeploymentBlocked("selected Operations identity changed during application update")
            source_path = root / "releases" / plan["source"]["manifestSha256"] / "release-manifest.json"
            if (source_path.is_symlink() or not source_path.is_file()
                    or hashlib.sha256(source_path.read_bytes()).hexdigest()
                    != plan["source"]["manifestSha256"]):
                raise DeploymentBlocked("source release identity changed during application update")
        if any(row["RestartPolicy"] != "no" or row["ID"] != created[name]["ID"]
               for name, row in rows.items()):
            raise DeploymentBlocked("running target services differ from the inspected restart-disabled containers")
        if plan["compatibilityPair"]["migration"]["targetFingerprint"] != database_fingerprint(root, maintenance_fd=fd):
            raise DeploymentBlocked("post-deployment migration fingerprint does not match target evidence")
        if protected_configuration(root) != plan["protectedConfiguration"]:
            raise DeploymentBlocked("protected installation configuration changed during activation")
        record["migration"] = "SUCCEEDED"
    except Exception as error:
        if record["migration"] == "NOT_ATTEMPTED":
            try:
                if stopping:
                    rows = compose_status(root)
                    if ({name: row["ID"] for name, row in rows.items()} != original_ids
                            or protected_configuration(root) != plan["protectedConfiguration"]):
                        raise DeploymentBlocked("original source containers or configuration changed")
                    durable_stage(root, record, "RESTORING_SOURCE")
                    for service in SERVICES:
                        run_command([str(compose), "start", service],
                                    cwd=root, env=env, pass_fds=(fd,), timeout=60)
                    wait_source_healthy(root, source)
                record["outcome"] = "FAILED_PRE_MIGRATION"
                maintenance.write_record(root, record)
            except Exception as recovery_error:
                raise DeploymentBlocked(
                    "source service restoration could not be proven; run reconcile",
                ) from recovery_error
        else:
            try:
                record["outcome"] = "UNKNOWN"
                if record["migration"] != "SUCCEEDED":
                    record["migration"] = "UNKNOWN"
                maintenance.write_record(root, record)
            except Exception:
                pass
            try:
                run_command([str(compose), "stop"], cwd=root, env=env, pass_fds=(fd,), timeout=300)
            except Exception:
                pass
            raise DeploymentBlocked(
                "target activation is unresolved; run reconcile and consult Story 0295 isolated recovery",
            ) from error
        raise

    # Keep the successful deployment proof even if restart-policy restoration
    # fails. Before this write returns, no target restart policy is enabled.
    record["outcome"] = "SUCCEEDED"
    record["verifiedContainers"] = {name: row["ID"] for name, row in rows.items()}
    durable_stage(root, record, "DEPLOYMENT_VERIFIED")
    try:
        rows = restore_verified_restart_policy(root, runtime_target, fd, healthy=True)
    except (DeploymentBlocked, maintenance.MaintenanceError, OSError, ValueError, KeyError, TypeError) as error:
        raise DeploymentBlocked(
            "deployment and migration verified; restart policy incomplete, run restore-restart-policy",
        ) from error
    return {
        "result": "SUCCEEDED",
        "installationId": plan["installationId"],
        "sourceRelease": plan["source"]["releaseVersion"],
        "targetRelease": plan["target"]["releaseVersion"],
        "installedRelease": plan["target"],
        "selectedRelease": plan["target"],
        "configuredRelease": plan["configured"],
        "backupSetId": backup_verified["backupSetId"],
        "migration": "SUCCEEDED",
        "restartPolicy": "RESTORED",
        "activeRelease": {name: rows[name]["Image"] for name in SERVICES},
        "targetLifecycle": {
            "requested": plan["target"],
            "verified": plan["target"],
            "staged": plan["target"],
            "selected": plan["target"],
            "activated": plan["target"],
            "observedRuntimeImages": {name: rows[name]["Image"] for name in SERVICES},
        },
        "mcpEffectiveClientState": "UNKNOWN",
    }


def reconcile(root_value: str) -> dict:
    root = maintenance.canonical_root(root_value)
    installation = maintenance.installation_identity(root)
    project = maintenance.runtime_project(root)
    if maintenance.read_record(root) is None:
        return {"result": "NO_PENDING_OPERATION", "installationId": installation, "composeProject": project}
    fd = maintenance.acquire_observation_lock(root)
    try:
        record = maintenance.read_record(root)
        if record is None:
            return {"result": "NO_PENDING_OPERATION", "installationId": installation, "composeProject": project}
        try:
            observed_operations = operations.classify(root).as_dict()
        except operations.OperationsError as error:
            observed_operations = {"state": "UNKNOWN", "reason": str(error)}
        try:
            runtime = compose_status(root)
            if maintenance.runtime_project(root, verify_volumes=True) != project or (
                    maintenance.has_runtime_binding(root) and any(row.get("Project") != project for row in runtime.values())):
                raise DeploymentBlocked("runtime differs from the verified Compose binding")
            observed = {
                name: {
                    "state": row.get("State", "UNKNOWN"),
                    "health": row.get("Health") or "UNKNOWN",
                    "exitCode": row.get("ExitCode", "UNKNOWN"),
                    "image": row.get("Image", "UNKNOWN"),
                }
                for name, row in runtime.items()
            }
        except Exception:
            observed = "UNKNOWN"
        try:
            migration_fingerprint = database_fingerprint(root)
        except Exception:
            migration_fingerprint = "UNKNOWN"
        selected = root / ".active-release"
        selected_digest = "UNKNOWN"
        if not selected.exists() and not selected.is_symlink():
            selected_digest = "LEGACY"
        elif not selected.is_symlink() and selected.is_file():
            digest = selected.read_text(encoding="ascii").strip()
            if re.fullmatch(r"[a-f0-9]{64}", digest):
                manifest = root / "releases" / digest / "release-manifest.json"
                if manifest.is_file() and not manifest.is_symlink() and hashlib.sha256(manifest.read_bytes()).hexdigest() == digest:
                    selected_digest = digest
        target_evidence = "NOT_REQUIRED_FOR_STABLE"
        observed_candidate = None
        runtime_identity_match = None
        target_identity = record.get("target", {})
        distribution = target_identity.get("distribution")
        if distribution is not None:
            if record["lastProvenStage"] in {
                "TARGET_STAGED", "TARGET_IMAGES_READY", "MIGRATION_POSSIBLE",
                "TARGET_SELECTED", "TARGET_CREATED", "TARGET_STARTED",
                "MIGRATION_VERIFIED", "DEPLOYMENT_VERIFIED", "VERIFIED",
            }:
                try:
                    runtime_target, _verified_target = target_from_operation_record(
                        root, target_identity,
                    )
                    target_evidence = "VERIFIED"
                    if selected_digest == target_identity["manifestSha256"]:
                        marker = json_file(root / ".active-development-target.json")
                        observed_candidate = marker["candidateManifestSha256"]
                        rows = observe_target(
                            root, runtime_target, target_identity["manifestSha256"],
                            identity_only=True,
                            candidate_manifest_sha256=distribution["candidateManifestSha256"],
                            distribution=distribution,
                        )
                        runtime_identity_match = (
                            marker.get("channel") == "DEVELOPMENT"
                            and observed_candidate == distribution["candidateManifestSha256"]
                            and all(
                                rows[name]["Image"]
                                == runtime_target["artifacts"]["images"][name]
                                for name in COMPONENTS
                            )
                        )
                except (DeploymentBlocked, OSError, ValueError, KeyError, TypeError):
                    target_evidence = "REFUSED"
        return {
            "result": ("RESTART_POLICY_PENDING" if record["lastProvenStage"] == "DEPLOYMENT_VERIFIED"
                       else "LAST_OPERATION" if record["outcome"] in {"SUCCEEDED", "FAILED_PRE_MIGRATION"}
                       else "READ_ONLY_RECONCILIATION_REQUIRED"),
            "operationId": record.get("operationId"),
            "installationId": record.get("installationId"),
            "composeProject": project,
            "lastProvenStage": record.get("lastProvenStage"),
            "migration": record.get("migration"),
            "outcome": record.get("outcome"),
            "restartPolicy": {"DEPLOYMENT_VERIFIED": "PENDING", "VERIFIED": "RESTORED"}.get(
                record["lastProvenStage"], "NOT_RESTORED",
            ),
            "source": record["source"],
            "target": record["target"],
            "backupSetId": record["backupSetId"],
            "observedServices": observed,
            "observedSelectedManifestSha256": selected_digest,
            "observedMigrationFingerprint": migration_fingerprint,
            "observedOperations": observed_operations,
            "targetEvidence": target_evidence,
            "observedDevelopmentCandidateManifestSha256": observed_candidate,
            "runtimeIdentityMatchesJournal": runtime_identity_match,
            "nextCommand": "abandon-update" if maintenance.can_abandon(record) else None,
        }
    finally:
        os.close(fd)


_identity_spec = importlib.util.spec_from_file_location(
    "devlog_installation_identity", Path(__file__).with_name("installation_identity.py"),
)
if _identity_spec is None or _identity_spec.loader is None:
    raise RuntimeError("verified installation identity helper is unavailable")
installation_identity = importlib.util.module_from_spec(_identity_spec)
_identity_spec.loader.exec_module(installation_identity)


def identity_assess(root_value: str) -> dict:
    """Read-only: reports the installation identity action (NOOP or CONVERGE) without changing anything."""
    root = maintenance.canonical_root(root_value)
    check_installation(root)
    require_selected_operations(root)
    installation = maintenance.installation_identity(root)
    project = maintenance.runtime_project(root, verify_volumes=True)
    container = installation_identity.postgres_container(project)
    installation_identity.verify_container_identity(installation, installation_identity.ISSUER,
                                                    compose_project=project)
    run_sql = installation_identity.psql_runner(
        root, container, installation_identity.read_bootstrap_password(root))
    observed = installation_identity.plan(run_sql, installation, installation_identity.ISSUER)
    return {"result": "ASSESSED", "installationId": installation, "action": observed["action"]}


def identity_converge(root_value: str, backup_value: str, identity_value: str, *,
                      input_stream=None, output_stream=None) -> dict:
    """Converge a migrated installation's identity. Mutating: the operator confirms the exact identity and
    intended change first (same [y/N] contract as the update), then a fresh verified encrypted backup is
    taken under the maintenance lock. Refusal or cancellation changes nothing. An installation already
    converged is reported without any prompt, backup or mutation."""
    root = maintenance.canonical_root(root_value)
    check_installation(root)
    require_selected_operations(root)
    installation = maintenance.installation_identity(root)
    backup = Path(backup_value).absolute()
    identity_file = Path(identity_value).absolute()
    if backup.is_symlink() or identity_file.is_symlink():
        raise DeploymentBlocked("backup destination and recovery identity must not be symlinks")
    fd = acquire_lock(root)
    try:
        first = _identity_observe(root, installation)
        if first["before"]["action"] == "NOOP":
            return _identity_evidence(root, installation, first, "ALREADY_CONVERGED")
    finally:
        os.close(fd)
    _confirm_identity_convergence(installation, first, input_stream, output_stream)
    fd = acquire_lock(root)
    try:
        current = _identity_observe(root, installation)
        if current["before"] != first["before"] or current["runtime"] != first["runtime"]:
            raise DeploymentBlocked("identity or runtime evidence changed after confirmation")
        validate_backup_prerequisites(root, backup, identity_file)
        verified = verify_backup(root, backup, identity_file, {
            "installationId": installation, "runtime": current["runtime"],
            "source": {"manifestSha256": current["manifestSha256"]},
        }, fd)
        outcome = installation_identity.converge(current["run_sql"], installation, installation_identity.ISSUER)
        return _identity_evidence(root, installation, current, outcome["result"], verified, outcome)
    finally:
        os.close(fd)


def harden_roles(root_value: str, backup_value: str, identity_value: str, *,
                 input_stream=None, output_stream=None) -> dict:
    """Apply the least-privilege role model (application role NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOBYPASSRLS, keycloak database closed to PUBLIC). Same contract as identity-converge: operator
    confirmation first, a fresh verified encrypted backup under the maintenance lock, and no mutation on
    refusal. An installation already at the model is reported without prompt, backup or mutation."""
    root = maintenance.canonical_root(root_value)
    check_installation(root)
    require_selected_operations(root)
    installation = maintenance.installation_identity(root)
    backup = Path(backup_value).absolute()
    identity_file = Path(identity_value).absolute()
    if backup.is_symlink() or identity_file.is_symlink():
        raise DeploymentBlocked("backup destination and recovery identity must not be symlinks")
    fd = acquire_lock(root)
    try:
        first = _roles_observe(root, installation)
        if first["before"]["action"] == "NOOP":
            return _roles_evidence(root, installation, first, "ALREADY_HARDENED")
    finally:
        os.close(fd)
    _confirm_role_hardening(installation, first, input_stream, output_stream)
    fd = acquire_lock(root)
    try:
        current = _roles_observe(root, installation)
        if current["before"] != first["before"] or current["runtime"] != first["runtime"]:
            raise DeploymentBlocked("role or runtime evidence changed after confirmation")
        validate_backup_prerequisites(root, backup, identity_file)
        verified = verify_backup(root, backup, identity_file, {
            "installationId": installation, "runtime": current["runtime"],
            "source": {"manifestSha256": current["manifestSha256"]},
        }, fd)
        outcome = installation_identity.harden_roles(current["run_sql"])
        return _roles_evidence(root, installation, current, outcome["result"], verified, outcome)
    finally:
        os.close(fd)


def _identity_observe(root: Path, installation: str) -> dict:
    """Read-only observation of the identity state. Requires the maintenance lock."""
    observed = _observe(root, installation)
    observed["before"] = installation_identity.plan(observed["run_sql"], installation, installation_identity.ISSUER)
    return observed


def _roles_observe(root: Path, installation: str) -> dict:
    """Read-only observation of the role model. Requires the maintenance lock."""
    observed = _observe(root, installation)
    assessed = installation_identity.assess_roles(observed["run_sql"])
    observed["before"] = {"action": installation_identity.decide_roles(assessed["fields"]), "observed": assessed}
    return observed


def _observe(root: Path, installation: str) -> dict:
    """Verified deployment record, runtime images and a bootstrap SQL runner. Requires the maintenance lock."""
    record = maintenance.read_record(root)
    released = maintenance.released_runtime(root)
    identity = active_release_identity(record)
    if identity is not None:
        manifest_sha256 = identity["manifestSha256"]
    elif record is None and released is not None:
        manifest_sha256 = released["releaseManifestSha256"]
    else:
        raise DeploymentBlocked("database convergence requires a verified successful deployment")
    if identity is not None and identity.get("distribution") is not None:
        target, verified_target = target_from_operation_record(root, identity)
        observed_release = identity
    else:
        path = root / "releases" / manifest_sha256 / "release-manifest.json"
        target = verify_manifest_with_release_tool(path, artifacts=False)
        verified_target = VerifiedTarget(
            "STABLE", target, path.read_bytes(), manifest_sha256, None, None, None, None,
        )
        observed_release = identity_from_manifest(target, path.read_bytes())
    if (observed_release["manifestSha256"] != manifest_sha256
            or identity is not None and observed_release != identity
            or released is not None and (root / ".active-release").read_text().strip() != manifest_sha256):
        raise DeploymentBlocked("selected target identity differs from the verified deployment record")
    target = runtime_manifest(target, verified_target)
    rows = observe_runtime(root, target, stopped=False)
    runtime = {name: rows[name]["Image"] for name in SERVICES}
    project = maintenance.runtime_project(root)
    container = installation_identity.postgres_container(project)
    installation_identity.verify_container_identity(installation, installation_identity.ISSUER,
                                                    compose_project=project)
    run_sql = installation_identity.psql_runner(
        root, container, installation_identity.read_bootstrap_password(root))
    return {"manifestSha256": manifest_sha256, "runtime": runtime, "run_sql": run_sql}


def _confirm_role_hardening(installation: str, observed: dict, input_stream, output_stream) -> None:
    """Show the exact installation and intended role change; decline or EOF blocks with no change."""
    ask = input_stream or sys.stdin
    tell = output_stream or sys.stderr
    print(
        f"Role hardening for installation {installation}.\n"
        "Intended change: application role devlog becomes NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS; "
        "the keycloak database is closed to PUBLIC; the postgres maintenance database is owned by "
        "devlog_bootstrap.\n"
        f"Observed state: {json.dumps(observed['before']['observed']['fields'], sort_keys=True)}\n"
        "A fresh verified encrypted backup is taken first. No automatic data rollback is possible.\n"
        "Proceed? [y/N] ",
        file=tell, end="", flush=True,
    )
    if ask.readline().strip().lower() not in {"y", "yes"}:
        raise DeploymentBlocked("operator declined the role hardening; nothing was changed")


def _roles_evidence(root: Path, installation: str, observed: dict, result: str,
                    verified: dict | None = None, outcome: dict | None = None) -> dict:
    evidence = {"installationId": installation, "issuer": installation_identity.ISSUER,
                "recordedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "action": "HARDEN_ROLES", "before": observed["before"]["observed"]["fields"], "result": result}
    if verified is not None:
        evidence["backupSetId"] = verified.get("backupSetId", "")
    if outcome is not None:
        evidence["after"] = outcome["after"]["observed"]["fields"] if outcome["after"] else None
    evidence_path = installation_identity.write_evidence(root, evidence)
    return {"result": result, "installationId": installation, "evidence": evidence_path.name}


def _confirm_identity_convergence(installation: str, observed: dict, input_stream, output_stream) -> None:
    """Show the exact installation identity and intended change; decline or EOF blocks with no change."""
    ask = input_stream or sys.stdin
    tell = output_stream or sys.stderr
    print(
        f"Identity convergence for installation {installation} (issuer {installation_identity.ISSUER}).\n"
        "Intended change: record this installation identity in devlog_installation.identity and close the "
        "V106 first-project reservation if it is still open.\n"
        f"Observed state: {json.dumps(observed['before']['observed']['fields'], sort_keys=True)}\n"
        "A fresh verified encrypted backup is taken first. No automatic data rollback is possible.\n"
        "Proceed? [y/N] ",
        file=tell, end="", flush=True,
    )
    if ask.readline().strip().lower() not in {"y", "yes"}:
        raise DeploymentBlocked("operator declined the identity convergence; nothing was changed")


def _identity_evidence(root: Path, installation: str, observed: dict, result: str,
                       verified: dict | None = None, outcome: dict | None = None) -> dict:
    evidence = {"installationId": installation, "issuer": installation_identity.ISSUER,
                "recordedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "action": observed["before"]["action"],
                "before": observed["before"]["observed"]["fields"], "result": result}
    if verified is not None:
        evidence["backupSetId"] = verified.get("backupSetId", "")
    if outcome is not None:
        evidence["after"] = outcome["after"]["observed"]["fields"] if outcome["after"] else None
    evidence_path = installation_identity.write_evidence(root, evidence)
    return {"result": result, "installationId": evidence["installationId"], "evidence": evidence_path.name}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    cutover_parser = subparsers.add_parser(
        "fresh-cutover",
        help="run or read-only reconcile the separately journaled fresh-cluster cutover",
    )
    cutover_parser.add_argument("cutover_args", nargs=argparse.REMAINDER)
    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("root")
    preflight_parser.add_argument("target_directory")
    preflight_parser.add_argument("backup_path", nargs="?")
    preflight_parser.add_argument("recovery_identity", nargs="?")
    update_parser = subparsers.add_parser("update")
    update_parser.add_argument("root")
    update_parser.add_argument("target_directory")
    update_parser.add_argument("backup_path")
    update_parser.add_argument("recovery_identity")
    reconcile_parser = subparsers.add_parser("reconcile")
    reconcile_parser.add_argument("root")
    restart_parser = subparsers.add_parser("restore-restart-policy")
    restart_parser.add_argument("root")
    abandon_parser = subparsers.add_parser(
        "abandon-update",
        help="close an update killed before its migration and start the original services again",
    )
    abandon_parser.add_argument("root")
    identity_assess_parser = subparsers.add_parser("identity-assess")
    identity_assess_parser.add_argument("root")
    identity_converge_parser = subparsers.add_parser("identity-converge")
    identity_converge_parser.add_argument("root")
    identity_converge_parser.add_argument("backup_path")
    identity_converge_parser.add_argument("recovery_identity")
    harden_roles_parser = subparsers.add_parser("harden-roles")
    harden_roles_parser.add_argument("root")
    harden_roles_parser.add_argument("backup_path")
    harden_roles_parser.add_argument("recovery_identity")
    bootstrap_parser = subparsers.add_parser("bootstrap-controls")
    bootstrap_parser.add_argument("root")
    bootstrap_parser.add_argument("source_directory")
    operations_parser = subparsers.add_parser("install-operations")
    operations_parser.add_argument("root")
    operations_parser.add_argument("archive")
    operations_parser.add_argument("--bundle", default=None,
                                   help="attestation bundle for offline provenance verification")
    retrospective_parser = subparsers.add_parser(
        "reconcile-first-operations-transition",
        help="retrospectively reconcile only the authenticated HD-IL-13 ops-15→ops-16 first edge",
    )
    retrospective_parser.add_argument("root")
    retrospective_parser.add_argument("ops15_archive")
    retrospective_parser.add_argument("ops15_bundle")
    retrospective_parser.add_argument("ops16_archive")
    retrospective_parser.add_argument("ops16_bundle")
    development_inspect_parser = subparsers.add_parser(
        "development-inspect",
        help="acquire and verify an exact Development candidate without selecting or activating it",
    )
    development_inspect_parser.add_argument("root")
    development_inspect_parser.add_argument("candidate_manifest_sha256")
    development_preflight_parser = subparsers.add_parser(
        "development-preflight",
        help="run the existing protected update preflight for an exact Development candidate",
    )
    development_preflight_parser.add_argument("root")
    development_preflight_parser.add_argument("candidate_manifest_sha256")
    development_preflight_parser.add_argument("backup_path", nargs="?")
    development_preflight_parser.add_argument("recovery_identity", nargs="?")
    development_update_parser = subparsers.add_parser(
        "development-update",
        help="execute a confirmed, backed-up Development update through the shared lifecycle",
    )
    development_update_parser.add_argument("root")
    development_update_parser.add_argument("candidate_manifest_sha256")
    development_update_parser.add_argument("backup_path")
    development_update_parser.add_argument("recovery_identity")
    args = parser.parse_args()
    if args.command == "fresh-cutover":
        path = Path(__file__).with_name("fresh_cutover.py")
        spec = importlib.util.spec_from_file_location("devlog_fresh_cutover", path)
        if spec is None or spec.loader is None:
            raise DeploymentBlocked("fresh cutover operations are unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            status = module.main(args.cutover_args)
        except module.CutoverBlocked as error:
            raise DeploymentBlocked(str(error)) from error
        except (Exception, KeyboardInterrupt) as error:
            # A preflight or diagnostic can fail before the operation journal exists.
            # Keep raw child process arguments and exception payloads out of the CLI.
            detail = module.failure_diagnostic("PREFLIGHT_PASSED", error)["detail"]
            raise DeploymentBlocked(f"fresh cutover command failed: {detail}") from error
        if status:
            raise DeploymentBlocked("fresh cutover did not complete")
        return
    if args.command == "preflight":
        result = preflight(args.root, args.target_directory)
        if bool(args.backup_path) != bool(args.recovery_identity):
            parser.error("provide both backup path and recovery identity for backup readiness")
        if args.backup_path:
            validate_backup_prerequisites(Path(args.root).resolve(), Path(args.backup_path).absolute(),
                                          Path(args.recovery_identity).absolute())
        result["backupReadiness"] = "VERIFIED" if args.backup_path else "NOT_CHECKED"
        del (result["sourceManifest"], result["sourceManifestBytes"],
             result["sourceRuntimeManifest"], result["protectedConfiguration"],
             result["verifiedTarget"], result["targetPolicy"])
    elif args.command == "update":
        result = update(args.root, args.target_directory, args.backup_path, args.recovery_identity)
    elif args.command == "bootstrap-controls":
        result = bootstrap_controls(args.root, args.source_directory)
    elif args.command == "install-operations":
        result = install_operations(args.root, args.archive, bundle_value=args.bundle)
    elif args.command == "reconcile-first-operations-transition":
        result = reconcile_first_operations_transition(
            args.root, args.ops15_archive, args.ops15_bundle, args.ops16_archive, args.ops16_bundle,
        )
    elif args.command == "development-inspect":
        result = inspect_development_candidate(args.root, args.candidate_manifest_sha256)
    elif args.command in {"development-preflight", "development-update"}:
        root = maintenance.canonical_root(args.root)
        one_time_transition = not os.path.lexists(root / DEVELOPMENT_POLICY)
        with tempfile.TemporaryDirectory(prefix="devlog-development-target-") as directory:
            target_directory = Path(directory) / "target"
            verified_target = materialize_development_target(
                root, args.candidate_manifest_sha256, target_directory,
                source_transition=one_time_transition,
            )
            if args.command == "development-preflight":
                result = preflight(
                    str(root), str(target_directory), verified_target=verified_target,
                    allow_source_transition=one_time_transition,
                )
                if one_time_transition:
                    result["sourceUpdatePermit"] = "REQUIRED_AFTER_CONFIRMATION_AND_VERIFIED_BACKUP"
                if bool(args.backup_path) != bool(args.recovery_identity):
                    parser.error("provide both backup path and recovery identity for backup readiness")
                if args.backup_path:
                    validate_backup_prerequisites(
                        root, Path(args.backup_path).absolute(),
                        Path(args.recovery_identity).absolute(),
                    )
                result["backupReadiness"] = "VERIFIED" if args.backup_path else "NOT_CHECKED"
                del result["sourceManifest"], result["sourceManifestBytes"]
                del result["sourceRuntimeManifest"], result["verifiedTarget"]
                del result["targetPolicy"], result["protectedConfiguration"]
            else:
                result = update(
                    str(root), str(target_directory), args.backup_path,
                    args.recovery_identity, verified_target=verified_target,
                    source_update_permit=one_time_transition,
                )
    elif args.command == "restore-restart-policy":
        result = restore_restart_policy(args.root)
    elif args.command == "abandon-update":
        result = abandon_update(args.root)
    elif args.command == "identity-assess":
        result = identity_assess(args.root)
    elif args.command == "identity-converge":
        result = identity_converge(args.root, args.backup_path, args.recovery_identity)
    elif args.command == "harden-roles":
        result = harden_roles(args.root, args.backup_path, args.recovery_identity)
    else:
        result = reconcile(args.root)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    signature_checks.begin()
    try:
        main()
    except (DeploymentBlocked, maintenance.MaintenanceError) as error:
        sys.exit(f"Deployment blocked: {explained(error, str(error))}")
    except KeyboardInterrupt:
        sys.exit("Deployment interrupted: run reconcile to see whether an operation is still open")
    except installation_identity.IdentityBlocked as error:
        sys.exit(f"Deployment blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit("Deployment blocked: " + explained(
            error, "required installation or release evidence is incomplete or invalid"))
