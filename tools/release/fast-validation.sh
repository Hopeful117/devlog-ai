#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"

if [[ "${DEVLOG_CANDIDATE_EVIDENCE_CHILD:-}" != "1" ]]; then
    exec python3 tools/release/candidate_evidence.py run
fi

echo "Checking release and standalone shell syntax."
for script in tools/release/*.sh tools/standalone/*.sh; do
    bash -n "$script"
done

echo "Compiling release and standalone Python sources."
pycache=$(mktemp -d)
lint_venv=$(mktemp -d)
trap 'rm -rf "$pycache" "$lint_venv"' EXIT
mapfile -d '' python_files < <(find tools/release tools/standalone -type f -name '*.py' -print0)
PYTHONPYCACHEPREFIX="$pycache" python3 -m py_compile "${python_files[@]}"

echo "Checking operational Python sources for undefined names (pinned pyflakes)."
python3 -m venv "$lint_venv"
"$lint_venv/bin/pip" install --quiet --require-hashes -r tools/release/lint-requirements.txt
undefined_names=$("$lint_venv/bin/python" -m pyflakes tools/release tools/standalone 2>&1 | grep "undefined name" || true)
if [ -n "$undefined_names" ]; then
    printf '%s\n' "$undefined_names"
    echo "Undefined names found in operational tooling." >&2
    exit 1
fi

echo "Running complete release-tooling suite, including production bundle build and screening."
python3 -m unittest discover -s tools/release -v

echo "Running the standalone operational tooling suite."
python3 -m unittest discover -s tools/standalone -v
