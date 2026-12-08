#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"

echo "Checking release and standalone shell syntax."
for script in tools/release/*.sh tools/standalone/*.sh; do
    bash -n "$script"
done

echo "Compiling release and standalone Python sources."
pycache=$(mktemp -d)
trap 'rm -rf "$pycache"' EXIT
mapfile -d '' python_files < <(find tools/release tools/standalone -type f -name '*.py' -print0)
PYTHONPYCACHEPREFIX="$pycache" python3 -m py_compile "${python_files[@]}"

echo "Running complete release-tooling suite, including production bundle build and screening."
python3 -m unittest discover -s tools/release -v
