#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
"$root/compose.sh" ps --format 'table {{.Service}}\t{{.State}}\t{{.Health}}'
printf '\nThe diagnostic intentionally omits environment values, secret files, and container logs.\n'
