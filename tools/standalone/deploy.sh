#!/usr/bin/env bash
set -euo pipefail
set +x
root=$(cd "$(dirname "$0")/../.." && pwd)
exec python3 -I "$root/tools/standalone/deploy.py" "$@"
