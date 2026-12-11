#!/usr/bin/env bash
# Operations-only validation: the tooling that changes here, nothing from the application build.
# Runs locally in seconds to minutes and in the operations workflow before any artifact is attested.
# The full disposable transition is a separate, Docker-backed rehearsal (rehearse_update.py), run
# when the change reaches runtime behaviour.
set -euo pipefail

repo=$(cd "$(dirname "$0")/../.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

echo "== standalone suite (includes operations layout, manager and shims)"
(cd "$repo/tools/standalone" && python3 -m unittest discover -s . -p 'test_*.py')

echo "== candidate harness wiring (fixture, operations install, installed manager update)"
(cd "$repo/tools/release" && python3 -m unittest test_candidate_source test_discard_and_wrapper test_candidate_prerequisites test_artifact_store)

echo "== CI impact classification and gate behaviour"
(cd "$repo/tools/release" && python3 -m unittest test_impact test_ci_gate)

echo "== workflow lint (fail closed: a missing linter is not a pass)"
command -v actionlint >/dev/null || {
  echo "actionlint is required: install a pinned release, for example python3 -m venv /tmp/lint && /tmp/lint/bin/pip install actionlint-py==1.7.12.25" >&2
  exit 1
}
(cd "$repo" && actionlint)  # every workflow under .github/workflows

echo "== deterministic operations bundle"
sha=$(git -C "$repo" rev-parse HEAD)
target=334d4724cbd533d6bc27c1b2c480a67d4cf320b7b218d7c6ad1b7529b6c4f4eb
digests=()
for run in first second; do
  python3 "$repo/tools/operations/build_operations_bundle.py" --output "$scratch/$run" --version ops-1 \
    --source-sha "$sha" --workflow-sha "$sha" --application-target "$target" >"$scratch/$run.json"
  digests+=("$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["archiveSha256"], d["operationsManifestSha256"])' "$scratch/$run.json")")
done
if [[ "${digests[0]}" != "${digests[1]}" ]]; then
  echo "operations bundle is not deterministic: ${digests[0]} vs ${digests[1]}" >&2
  exit 1
fi
echo "bundle deterministic: archive and manifest digests ${digests[0]}"
echo "operations validation passed"
