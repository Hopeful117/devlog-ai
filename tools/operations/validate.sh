#!/usr/bin/env bash
# Local composition of the validation that CI runs, each part once:
#   1. tools/release/fast-validation.sh: every Python suite for release and standalone tooling.
#   2. tools/operations/integrity.sh: workflow lint and deterministic bundle.
# CI's Fast Validation Gate runs part 1; the operations job runs part 2.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
bash "$repo/tools/release/fast-validation.sh"
bash "$repo/tools/operations/integrity.sh"
