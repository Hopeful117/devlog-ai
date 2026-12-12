#!/usr/bin/env bash
# Repeatable logical reconstruction check (Story 0297): can a restored installation's PostgreSQL data be
# reconstructed in a genuinely fresh PostgreSQL 17 cluster built with the current release bootstrap?
#
# Source protection:
#   * The source must be a positively identified disposable recovery volume: a Docker volume whose Compose
#     project label is dlrestore-<16 hex> and whose volume name is <project>_postgres-data. Any other volume,
#     including every production volume, is refused before anything runs.
#   * The source is never started. It is copied with a read-only mount into a new disposable volume, and
#     only the copy is started. PostgreSQL needs writable storage, so the copy is the only thing it touches.
# Sensitive data:
#   * Dumps are streamed from the copy into the fresh cluster with pg_dump | pg_restore. Nothing is written
#     to the host filesystem or to a container filesystem. Logs keep only error text.
#   * Passwords are generated per run and are never printed.
# Every check is an assertion. Any mismatch exits non-zero and names the failed check.
#
# Not covered, deliberately: Flyway validation (history rows are compared, Flyway itself is not run),
# Keycloak realm user authentication (only database-role login is tested), and AI Engine SQLite state
# (ai-data volume; outside this script). See the Story 0297 handoff for the stated limits.
set -euo pipefail

usage() {
  cat >&2 <<'USAGE'
usage: validate_fresh_cluster_restore.sh --source-volume NAME --image IMAGE@sha256:DIGEST --installation-id devlog-XXXXXXXXXXXXXXXX [--keep]

  --source-volume    Disposable recovery volume: dlrestore-<16 hex>_postgres-data (never a production volume)
  --image            Pinned PostgreSQL image (POSTGRES_IMAGE from the restored destination's .env)
  --installation-id  Installation identity expected in the restored data
  --keep             Keep the report and error logs; the copy volume and containers are always removed
USAGE
  exit 2
}

SOURCE_VOLUME=""
IMAGE=""
INSTALLATION_ID=""
KEEP=0
while (($#)); do
  case "$1" in
    --source-volume) SOURCE_VOLUME=${2:?}; shift 2 ;;
    --image) IMAGE=${2:?}; shift 2 ;;
    --installation-id) INSTALLATION_ID=${2:?}; shift 2 ;;
    --keep) KEEP=1; shift ;;
    -h|--help) usage ;;
    *) usage ;;
  esac
done
[[ -n "$SOURCE_VOLUME" && -n "$IMAGE" && -n "$INSTALLATION_ID" ]] || usage
[[ "$INSTALLATION_ID" =~ ^devlog-[0-9a-f]{16}$ ]] || { echo "refused: invalid installation id" >&2; exit 2; }
[[ "$IMAGE" =~ @sha256:[0-9a-f]{64}$ ]] || { echo "refused: image must be pinned by digest" >&2; exit 2; }

# Positive identification of a disposable recovery source (runs before any container starts).
if [[ ! "$SOURCE_VOLUME" =~ ^dlrestore-[0-9a-f]{16}_postgres-data$ ]]; then
  echo "refused: source volume is not a disposable recovery volume (expected dlrestore-<16 hex>_postgres-data)" >&2
  exit 2
fi
PROJECT=${SOURCE_VOLUME%_postgres-data}
if ! docker volume inspect "$SOURCE_VOLUME" >/dev/null 2>&1; then
  echo "refused: source volume not found" >&2
  exit 2
fi
LABEL_PROJECT=$(docker volume inspect --format '{{index .Labels "com.docker.compose.project"}}' "$SOURCE_VOLUME")
LABEL_VOLUME=$(docker volume inspect --format '{{index .Labels "com.docker.compose.volume"}}' "$SOURCE_VOLUME")
if [[ "$LABEL_PROJECT" != "$PROJECT" || "$LABEL_VOLUME" != "postgres-data" ]]; then
  echo "refused: source volume labels do not identify a disposable recovery project" >&2
  exit 2
fi
if [[ -n "$(docker ps -q --filter "volume=$SOURCE_VOLUME")" ]]; then
  echo "refused: a running container mounts the source volume" >&2
  exit 2
fi

HERE=$(cd "$(dirname "$0")" && pwd)
INIT_SCRIPT="$HERE/postgres-init.sh"
[[ -f "$INIT_SCRIPT" ]] || { echo "postgres-init.sh not found beside this script" >&2; exit 2; }
ISSUER=http://devlog.localhost:18084/realms/devlog
TAG=$(openssl rand -hex 4)
SRC="lf-src-$TAG"
FRESH="lf-fresh-$TAG"
COPY_VOL="lf-copy-$TAG"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/fresh-cluster-restore-$TAG.XXXX")
chmod 700 "$WORK"
DEVLOG_PW=$(openssl rand -hex 24)
KEYCLOAK_PW=$(openssl rand -hex 24)
BOOTSTRAP_PW=$(openssl rand -hex 24)
FAILURES=0
REPORT="$WORK/report.txt"

cleanup() {
  docker rm -f -v "$SRC" "$FRESH" >/dev/null 2>&1 || true
  docker volume rm -f "$COPY_VOL" >/dev/null 2>&1 || true
  if [[ "$KEEP" -eq 0 ]]; then rm -rf -- "$WORK"; else echo "kept report and logs: $WORK"; fi
}
trap cleanup EXIT

pass() { printf 'PASS  %s\n' "$1" | tee -a "$REPORT"; }
fail() { printf 'FAIL  %s\n' "$1" | tee -a "$REPORT"; FAILURES=$((FAILURES + 1)); }
check() { # name, expected, actual
  if [[ "$2" == "$3" ]]; then pass "$1"; else fail "$1 (expected: $2; observed: $3)"; fi
}
info() { printf 'INFO  %s\n' "$1" | tee -a "$REPORT"; }

wait_ready() {
  local container=$1 user=$2
  for _ in $(seq 1 120); do
    docker exec "$container" pg_isready -U "$user" >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "PostgreSQL did not become ready in $container" >&2
  return 1
}
# sql CONTAINER DATABASE STATEMENT -> unaligned tuples; errors fail the step
sql() {
  docker exec -u postgres "$1" psql -X -Atq -v ON_ERROR_STOP=1 -U devlog_bootstrap -d "$2" -c "$3"
}

# Catalog fingerprint of application objects, excluding extension members (their owner follows the
# extension owner, reported separately).
fingerprint() {
  sql "$1" devlog_ai "
    SELECT 'rel|'||n.nspname||'|'||c.relname||'|'||c.relkind::text||'|'||pg_get_userbyid(c.relowner)||'|'||coalesce(c.relacl::text,'')
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname NOT IN ('pg_catalog','information_schema','pg_toast')
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass AND d.objid=c.oid AND d.deptype='e')
    UNION ALL
    SELECT 'fn|'||n.nspname||'|'||p.proname||'|'||pg_get_userbyid(p.proowner)||'|'||p.prosecdef::text||'|'||coalesce(p.proacl::text,'')
    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname NOT IN ('pg_catalog','information_schema')
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_proc'::regclass AND d.objid=p.oid AND d.deptype='e')
    UNION ALL
    SELECT 'ns|'||nspname||'|'||pg_get_userbyid(nspowner)||'|'||coalesce(nspacl::text,'') FROM pg_namespace
    WHERE nspname NOT LIKE 'pg_%' AND nspname<>'information_schema'
    UNION ALL
    SELECT 'trg|'||tgname||'|'||tgrelid::regclass::text FROM pg_trigger WHERE NOT tgisinternal
    ORDER BY 1" | sort
}

rowcounts() {
  sql "$1" devlog_ai "
    SELECT table_schema||'.'||table_name||'|'||(xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
    FROM information_schema.tables WHERE table_schema IN ('public','devlog_installation') AND table_type='BASE TABLE' ORDER BY 1" | sort
}

echo "== 1. disposable copy of the recovery volume (source mounted read-only, never started)" | tee -a "$REPORT"
docker volume create "$COPY_VOL" >/dev/null
docker run --rm --network none --user 0:0 --entrypoint sh \
  -v "$SOURCE_VOLUME":/from:ro -v "$COPY_VOL":/to "$IMAGE" \
  -c 'set -e; cd /from; tar -cpf - . | (cd /to && tar -xpf -)'
pass "source copied read-only into a disposable volume"

docker run -d --name "$SRC" --network none -e POSTGRES_PASSWORD=unused \
  -v "$COPY_VOL":/var/lib/postgresql/data "$IMAGE" >/dev/null
wait_ready "$SRC" devlog_bootstrap
check "copied identity row matches the requested installation" \
  "$INSTALLATION_ID http://devlog.localhost:18084/realms/devlog" \
  "$(sql "$SRC" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")"

fingerprint "$SRC" > "$WORK/fingerprint-source.txt"
rowcounts "$SRC" > "$WORK/rowcounts-source.txt"
sql "$SRC" devlog_ai "SELECT installed_rank||'|'||version||'|'||coalesce(checksum::text,'')||'|'||success FROM flyway_schema_history ORDER BY 1" > "$WORK/flyway-source.txt"

echo "== 2. fresh cluster from the current release bootstrap" | tee -a "$REPORT"
docker run -d --name "$FRESH" --network none -e POSTGRES_USER=devlog_bootstrap \
  -e POSTGRES_PASSWORD="$BOOTSTRAP_PW" -e POSTGRES_DB=postgres "$IMAGE" >/dev/null
wait_ready "$FRESH" devlog_bootstrap
docker cp "$INIT_SCRIPT" "$FRESH":/tmp/postgres-init.sh
docker exec -u postgres -e POSTGRES_USER=devlog_bootstrap -e POSTGRES_DB=postgres \
  -e DEVLOG_STANDALONE_INSTALLATION_ID="$INSTALLATION_ID" -e KEYCLOAK_ISSUER_URI="$ISSUER" \
  -e DEVLOG_DB_PASSWORD="$DEVLOG_PW" -e KEYCLOAK_DB_PASSWORD="$KEYCLOAK_PW" \
  "$FRESH" bash /tmp/postgres-init.sh >/dev/null

echo "== 3. stream dumps into the fresh cluster (no dump file on any disk)" | tee -a "$REPORT"
docker exec -u postgres "$SRC" pg_dump -Fc -U devlog_bootstrap -d devlog_ai \
  | docker exec -i -u postgres "$FRESH" pg_restore --clean --if-exists -U devlog_bootstrap -d devlog_ai 2>"$WORK/restore-devlog_ai.err"
PS_A=("${PIPESTATUS[@]}"); DUMP_A=${PS_A[0]}; RESTORE_A=${PS_A[1]}
docker exec -u postgres "$SRC" pg_dump -Fc -U devlog_bootstrap -d keycloak \
  | docker exec -i -u postgres "$FRESH" pg_restore --clean --if-exists -U devlog_bootstrap -d keycloak 2>"$WORK/restore-keycloak.err"
PS_B=("${PIPESTATUS[@]}"); DUMP_B=${PS_B[0]}; RESTORE_B=${PS_B[1]}
check "stream dump devlog_ai exits 0" "0" "$DUMP_A"
check "stream restore devlog_ai exits 0" "0" "$RESTORE_A"
check "stream dump keycloak exits 0" "0" "$DUMP_B"
check "stream restore keycloak exits 0" "0" "$RESTORE_B"

echo "== 4. checks" | tee -a "$REPORT"
DEVLOG_ROLE=$(sql "$FRESH" postgres "SELECT (oid<>10)::text||' '||rolsuper::text||' '||rolcreatedb::text||' '||rolcreaterole::text||' '||rolbypassrls::text||' '||rolreplication::text FROM pg_roles WHERE rolname='devlog'")
check "fresh devlog is not OID 10 and has no superuser or elevated attributes" "true false false false false false" "$DEVLOG_ROLE"
check "fresh cluster has exactly one superuser (devlog_bootstrap)" "devlog_bootstrap" \
  "$(sql "$FRESH" postgres "SELECT string_agg(rolname, ',' ORDER BY rolname) FROM pg_roles WHERE rolsuper AND rolname NOT LIKE 'pg\\_%'")"

fingerprint "$FRESH" > "$WORK/fingerprint-fresh.txt"
if diff -q "$WORK/fingerprint-source.txt" "$WORK/fingerprint-fresh.txt" >/dev/null; then
  pass "catalog fingerprint identical (relations, functions, schemas, triggers, owners, ACLs; extension members excluded)"
else
  fail "catalog fingerprint differs"
fi
info "extension owners source=[$(sql "$SRC" devlog_ai "SELECT string_agg(extname||':'||pg_get_userbyid(extowner), ',' ORDER BY extname) FROM pg_extension")] fresh=[$(sql "$FRESH" devlog_ai "SELECT string_agg(extname||':'||pg_get_userbyid(extowner), ',' ORDER BY extname) FROM pg_extension")]"

rowcounts "$FRESH" > "$WORK/rowcounts-fresh.txt"
if diff -q "$WORK/rowcounts-source.txt" "$WORK/rowcounts-fresh.txt" >/dev/null; then
  pass "row count of every application table identical ($(wc -l < "$WORK/rowcounts-fresh.txt") tables, AI-related PostgreSQL tables included)"
else
  fail "row counts differ"
fi

sql "$FRESH" devlog_ai "SELECT installed_rank||'|'||version||'|'||coalesce(checksum::text,'')||'|'||success FROM flyway_schema_history ORDER BY 1" > "$WORK/flyway-fresh.txt"
if diff -q "$WORK/flyway-source.txt" "$WORK/flyway-fresh.txt" >/dev/null; then
  pass "Flyway history rows identical to the source ($(wc -l < "$WORK/flyway-fresh.txt") rows; Flyway itself was not run)"
else
  fail "Flyway history rows differ from the source"
fi
check "latest successful Flyway version equals the source" \
  "$(sql "$SRC" devlog_ai "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1")" \
  "$(sql "$FRESH" devlog_ai "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1")"
check "failed Flyway history rows in the fresh cluster" "0" \
  "$(sql "$FRESH" devlog_ai "SELECT count(*) FROM flyway_schema_history WHERE NOT success")"
check "identity row identical" \
  "$(sql "$SRC" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")" \
  "$(sql "$FRESH" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")"

# Reservation as the application role (not the bootstrap superuser), inside a rolled-back transaction.
RES_BEFORE=$(sql "$FRESH" devlog_ai "SELECT count(*) FROM standalone_first_project")
PROBE="BEGIN; INSERT INTO projects (id,name,slug,description,status,created_at,updated_at) VALUES (gen_random_uuid(),'probe-$TAG','probe-$TAG','synthetic','ACTIVE',now(),now()); SELECT 'in=' || (SELECT count(*) FROM standalone_first_project); ROLLBACK;"
PROBE_OUT=$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -v ON_ERROR_STOP=1 -h 127.0.0.1 -U devlog -d devlog_ai -c "$PROBE" 2>&1 || true)
check "application role can insert a project and the reservation trigger runs" "in=$((RES_BEFORE == 0 ? 1 : RES_BEFORE))" "$PROBE_OUT"
check "reservation rows unchanged after rollback" "$RES_BEFORE" "$(sql "$FRESH" devlog_ai "SELECT count(*) FROM standalone_first_project")"
check "reservation trigger present" "1" \
  "$(sql "$FRESH" devlog_ai "SELECT count(*) FROM pg_trigger WHERE tgname='reserve_standalone_first_project' AND NOT tgisinternal")"
check "pgvector operator works" "1" \
  "$(sql "$FRESH" devlog_ai "SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector" | awk '{printf "%d", $1+0.5}')"

echo "== 5. explicit steps in the disposable cluster: Keycloak hardening and collation refresh" | tee -a "$REPORT"
sql "$FRESH" postgres "REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;" >/dev/null
sql "$FRESH" postgres "ALTER DATABASE postgres REFRESH COLLATION VERSION;" >/dev/null
check "application role cannot connect to the keycloak database after REVOKE" "denied" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d keycloak -c "SELECT 1" >/dev/null 2>&1 && echo allowed || echo denied)"
check "application role still connects to devlog_ai" "ok" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d devlog_ai -c "SELECT 1" >/dev/null 2>&1 && echo ok || echo failed)"
check "keycloak database role logs in with its password (database authentication only)" "ok" \
  "$(docker exec -u postgres -e PGPASSWORD="$KEYCLOAK_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U keycloak -d keycloak -c "SELECT 1" >/dev/null 2>&1 && echo ok || echo failed)"
check "keycloak database owner unchanged" "keycloak" \
  "$(sql "$FRESH" postgres "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='keycloak'")"
check "application role reads application data over TCP after hardening" "$(sql "$SRC" devlog_ai "SELECT count(*) FROM projects")" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d devlog_ai -c "SELECT count(*) FROM projects")"

# No dump may exist on disk: the stream design writes none. Checked on the work directory.
check "no dump files on the host work directory" "0" "$(find "$WORK" -name '*.dump' | wc -l | tr -d ' ')"

echo "" | tee -a "$REPORT"
if ((FAILURES == 0)); then
  echo "RESULT: PASSED (all checks)" | tee -a "$REPORT"
  exit 0
fi
echo "RESULT: FAILED ($FAILURES check(s))" | tee -a "$REPORT"
exit 1
