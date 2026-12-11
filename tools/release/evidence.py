"""Persistent release build evidence and continuation admission.

The build stage writes one immutable record (`build-evidence.json`) that binds
the exact source revision, the origin workflow run and attempt, the artifact
digests and the compatibility result. It is uploaded as a workflow artifact with
explicit retention. A continuation may only proceed when the origin run, the
record, the staged draft and the staged images agree with each other.

A stored record is never trusted on its own, and a digest in a mutable draft is
never sufficient either. Admission compares independent observations (GitHub run
and job state, draft asset digests, GHCR digests) against the record, and every
mismatch fails closed with a fixed, secret-free diagnostic.
"""

import argparse
import re
import sys
from pathlib import Path

import release
from ghcr import REPOSITORY

RECORD = "build-evidence.json"
KIND = "release-build-evidence"
SCHEMA_VERSION = 1
ORIGIN_RUN_NAME = "DevLog Release Candidate"
ORIGIN_WORKFLOW = release.WORKFLOW
CONTINUE_WORKFLOW = release.CONTINUE_WORKFLOW
CONTINUATION_PREDICATE = release.CONTINUATION_PREDICATE
RETENTION_DAYS = 30
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
BOT = "github-actions[bot]"
STAGE_JOB_PREFIX = "Reserve, validate candidate and stage"
# A release without a disposable upgrade has no compatibility pair to observe.
NOT_EVALUATED = {"result": "NOT_EVALUATED", "sourceVersion": None, "sourceManifestSha256": None}
RECORD_KEYS = {"schemaVersion", "kind", "releaseVersion", "source", "origin", "inventory", "assets", "compatibility"}


def image_names(inventory):
    return {reference.split("@sha256:")[0] for reference in inventory["images"].values()}


def draft_files(inventory):
    """Files that the draft must hold exactly: the file subjects plus the MCP checksum file."""
    names = set(release.subjects(inventory)) - image_names(inventory)
    return names | {release.CHECKSUM}


def build_record(identity, inventory, assets, compatibility):
    """Record one successful stage. `assets` maps each draft file to its SHA-256."""
    release.require(identity["workflow"]["attempt"] == 1, "Original build evidence requires attempt 1.")
    record = {
        "schemaVersion": SCHEMA_VERSION,
        "kind": KIND,
        "releaseVersion": identity["releaseVersion"],
        "source": {"repository": identity["source"]["repository"], "sha": identity["source"]["sha"]},
        "origin": {
            "workflow": {"path": ORIGIN_WORKFLOW, "sha": identity["workflow"]["sha"]},
            "runId": identity["workflow"]["runId"],
            "attempt": identity["workflow"]["attempt"],
        },
        "inventory": inventory,
        "assets": assets,
        "compatibility": compatibility,
    }
    validate_record(record)
    return record


def validate_record(record):
    """Strict shape, exact keys and exact digests. Anything else fails closed."""
    release.require(type(record) is dict and set(record) == RECORD_KEYS,
                    "Build evidence has an unexpected shape.")
    release.require(record["schemaVersion"] == SCHEMA_VERSION and record["kind"] == KIND,
                    "Build evidence schema or kind is unsupported.")
    release.validate_request(record["releaseVersion"], record["source"]["sha"])
    release.require(record["source"]["repository"] == REPOSITORY, "Build evidence repository mismatch.")
    origin = record["origin"]
    release.require(type(origin) is dict and set(origin) == {"workflow", "runId", "attempt"}
                    and origin["workflow"] == {"path": ORIGIN_WORKFLOW, "sha": origin["workflow"].get("sha")}
                    and SHA.fullmatch(origin["workflow"]["sha"] or "")
                    and type(origin["runId"]) is int and origin["runId"] > 0 and origin["attempt"] == 1,
                    "Build evidence origin identity is invalid.")
    inventory = record["inventory"]
    release.require(type(inventory) is dict and "images" in inventory and "mcp" in inventory,
                    "Build evidence inventory is missing.")
    assets = record["assets"]
    release.require(type(assets) is dict and set(assets) == draft_files(inventory) and all(
        type(value) is str and SHA256.fullmatch(value) for value in assets.values()),
        "Build evidence asset digests do not match the inventory.")
    compatibility = record["compatibility"]
    if compatibility == NOT_EVALUATED:
        return
    release.require(type(compatibility) is dict and set(compatibility) == {
        "sourceVersion", "sourceManifestSha256", "result"} and compatibility["result"] == "PASS"
        and type(compatibility["sourceVersion"]) is str
        and SHA256.fullmatch(compatibility["sourceManifestSha256"] or ""),
        "Build evidence compatibility result is invalid.")


def load_record(path):
    record = release.read_json(Path(path))
    validate_record(record)
    return record


def admit(record, run, jobs, draft, image_digests):
    """Fail closed unless every independent observation agrees with the record.

    run: GitHub API run object; jobs: its job list; draft: GitHub draft release
    object; image_digests: {component: digest} observed in GHCR for the staging tag.
    """
    release.require(run.get("name") == ORIGIN_RUN_NAME and run.get("path") == ORIGIN_WORKFLOW,
                    "Origin run is not the release workflow.")
    release.require(run.get("id") == record["origin"]["runId"], "Origin run identity mismatch.")
    release.require(run.get("run_attempt") == 1, "Origin run attempt must be 1.")
    release.require(run.get("head_sha") == record["origin"]["workflow"]["sha"],
                    "Origin run was not dispatched from the recorded workflow revision.")
    stage = [job for job in jobs if str(job.get("name", "")).startswith(STAGE_JOB_PREFIX)]
    release.require(len(stage) == 1 and stage[0].get("conclusion") == "success",
                    "Origin staging did not complete successfully.")
    release.require(not any(str(job.get("name", "")).startswith("Verify remote artifacts")
                            and job.get("conclusion") == "success" for job in jobs),
                    "Origin run already published; continuation is refused.")
    release.require(draft.get("draft") is True and draft.get("prerelease") is True,
                    "Draft release is not an unpublished prerelease.")
    release.require(draft.get("tag_name") == record["releaseVersion"]
                    and draft.get("target_commitish") == record["source"]["sha"],
                    "Draft release identity does not match the build evidence.")
    release.require(((draft.get("author") or {}).get("login")) == BOT,
                    "Draft release was not created by the release workflow.")
    observed = {asset.get("name"): asset.get("digest") for asset in draft.get("assets", [])}
    release.require(set(observed) == set(record["assets"]),
                    "Draft assets do not match the build evidence.")
    for name, digest in record["assets"].items():
        release.require(observed[name] == f"sha256:{digest}", f"Draft asset digest mismatch: {name}.")
    expected = {component: reference.split("@sha256:")[1]
                for component, reference in record["inventory"]["images"].items()}
    release.require(image_digests == expected, "Staged image digests do not match the build evidence.")
    return True


def continuation_predicate(record, continuation_run_id, continuation_attempt, continuation_sha):
    """What a continuation attests: the origin build and the continuation identity, kept separate."""
    return {
        "kind": "release-continuation",
        "origin": {"runId": record["origin"]["runId"], "attempt": record["origin"]["attempt"],
                   "workflowSha": record["origin"]["workflow"]["sha"]},
        "continuation": {"workflow": CONTINUE_WORKFLOW, "workflowSha": continuation_sha,
                         "runId": continuation_run_id, "attempt": continuation_attempt},
        "source": record["source"],
        "releaseVersion": record["releaseVersion"],
    }


def write_record(directory, identity):
    """Write the origin record next to the staged inventory, from observed bytes only."""
    inventory = release.read_json(directory / "inventory.json")
    assets = {name: release.file_sha256(directory / name) for name in sorted(draft_files(inventory))}
    report = release.read_json(directory / inventory["compatibilityReport"]["asset"])
    release.require(type(report) is dict and isinstance(report.get("pairs"), list)
                    and len(report["pairs"]) <= 1, "Compatibility report is malformed.")
    if not report["pairs"]:
        compatibility = dict(NOT_EVALUATED)
    else:
        pair = report["pairs"][0]
        release.require(pair.get("result") == "PASS", "Compatibility pair did not pass.")
        compatibility = {"sourceVersion": pair["sourceReleaseVersion"],
                         "sourceManifestSha256": pair["sourceManifestSha256"], "result": "PASS"}
    record = build_record(identity, inventory, assets, compatibility)
    release.write_json(directory / RECORD, record)
    return record


def plan(directory, identity):
    """Subjects without a verified origin attestation: only these may be attested by a continuation."""
    inventory = release.read_json(directory / "inventory.json")
    missing = []
    for name, digest in sorted(release.subjects(inventory).items()):
        if name in draft_files(inventory):
            artifact = directory / name
        else:
            artifact = f"oci://{name}@sha256:{digest}"
        try:
            release.verify_attestation(identity, name, digest, artifact)
        except release.ReleaseError:
            missing.append((name, digest))
    # An empty file must not exist: a continuation attests only when subjects are missing.
    target = directory / "missing-subjects.sha256"
    if missing:
        target.write_text("".join(f"{digest}  {name}\n" for name, digest in missing))
    else:
        target.unlink(missing_ok=True)
    return missing


def declare(record, out, run_id, attempt, workflow_sha):
    """The continuation's own identity, recorded separately from the origin build."""
    predicate = continuation_predicate(record, run_id, attempt, workflow_sha)
    release.write_json(out / "predicate.json", predicate)
    release.write_json(out / "declaration.json", {"predicate": predicate, "workflowSha": workflow_sha})
    return predicate


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    operations.add_parser("validate").add_argument("record", type=Path)
    operations.add_parser("write").add_argument("directory", type=Path)
    operations.add_parser("plan").add_argument("directory", type=Path)
    declare_parser = operations.add_parser("declare")
    declare_parser.add_argument("record", type=Path)
    declare_parser.add_argument("out", type=Path)
    admit_parser = operations.add_parser("admit")
    admit_parser.add_argument("record", type=Path)
    admit_parser.add_argument("--run", required=True, type=Path)
    admit_parser.add_argument("--jobs", required=True, type=Path)
    admit_parser.add_argument("--draft", required=True, type=Path)
    admit_parser.add_argument("--images", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.operation == "write":
        identity = release.release_identity()
        write_record(args.directory, identity)
        print(f"Build evidence written: {identity['releaseVersion']}")
        return 0
    if args.operation == "plan":
        identity = release.release_identity()
        missing = plan(args.directory, identity)
        print(f"Subjects needing continuation attestation: {len(missing)}")
        return 0
    record = load_record(args.record)
    if args.operation == "validate":
        print(f"Build evidence valid: {record['releaseVersion']} {record['source']['sha'][:12]}")
        return 0
    if args.operation == "declare":
        # The release identity env names the origin build; these name the continuation itself.
        declare(record, args.out, release.positive_integer(_env("CONTINUATION_RUN_ID")),
                release.positive_integer(_env("CONTINUATION_RUN_ATTEMPT")), _env("CONTINUATION_WORKFLOW_SHA"))
        print("Continuation declared.")
        return 0
    admit(record, release.read_json(args.run), release.read_json(args.jobs)["jobs"],
          release.read_json(args.draft), release.read_json(args.images))
    print("Origin admitted for continuation.")
    return 0


def _env(name):
    import os
    value = os.environ.get(name, "")
    release.require(value, f"Missing workflow identity: {name}.")
    return value


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except release.ReleaseError as error:
        sys.exit(f"Build evidence blocked: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Build evidence blocked: required evidence unavailable or malformed.")
