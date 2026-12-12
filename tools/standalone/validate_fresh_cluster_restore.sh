#!/usr/bin/env bash
# Repeatable logical validation (Story 0297): does a restored installation's data survive a move into a
# genuinely fresh PostgreSQL cluster built with the current release bootstrap?
#
# Input: a restored PostgreSQL data volume (the output of the supported recovery restore, read-only use).
# Steps, all in disposable containers with no network and no published ports:
#   1. Start the source volume and dump devlog_ai and keycloak with data and owners. Cluster roles are
#      never dumped, so the source bootstrap-superuser identity cannot be recreated.
#   2. Build a fresh cluster with POSTGRES_USER=devlog_bootstrap and the repository's postgres-init.sh.
#   3. Restore both dumps and compare the source and the fresh cluster.
#   4. Apply the Keycloak database hardening (REVOKE CONNECT FROM PUBLIC) and refresh the postgres
#      database collation version, then verify both. These run only in the disposable cluster.
# Every check is an assertion. Any mismatch exits non-zero and names the failed check.
#
# Never touches a production installation: no compose project, no production volume name is accepted
# except as the explicit --source-volume, which is opened read-only through a disposable container.
set -euo pipefail

usage() {
  cat >&2 <<'USAGE'
usage: validate_fresh_cluster_restore.sh --source-volume NAME --image IMAGE@DIGEST --installation-id devlog-XXXXXXXXXXXXXXXX [--keep]

  --source-volume    Docker volume holding the restored postgres-data (the restored copy, not production)
  --image            Pinned PostgreSQL image (POSTGRES_IMAGE from the restored destination's .env)
  --installation-id  Installation identity of the restored data (must match the identity row)
  --keep             Keep the dumps and report directory; by default they are removed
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
[[ "$INSTALLATION_ID" =~ ^devlog-[0-9a-f]{16}$ ]] || { echo "invalid installation id" >&2; exit 2; }
[[ "$IMAGE" =~ @sha256:[0-9a-f]{64}$ ]] || { echo "image must be pinned by digest" >&2; exit 2; }
docker volume inspect "$SOURCE_VOLUME" >/dev/null 2>&1 || { echo "source volume not found: $SOURCE_VOLUME" >&2; exit 2; }

HERE=$(cd "$(dirname "$0")" && pwd)
INIT_SCRIPT="$HERE/postgres-init.sh"
[[ -f "$INIT_SCRIPT" ]] || { echo "postgres-init.sh not found beside this script" >&2; exit 2; }
ISSUER=http://devlog.localhost:18084/realms/devlog
TAG=$(openssl rand -hex 4)
SRC="lf-src-$TAG"
FRESH="lf-fresh-$TAG"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/fresh-cluster-restore-$TAG.XXXX")
DEVLOG_PW=$(openssl rand -hex 24)
KEYCLOAK_PW=$(openssl rand -hex 24)
BOOTSTRAP_PW=$(openssl rand -hex 24)
FAILURES=0
REPORT="$WORK/report.txt"

cleanup() {
  docker rm -f -v "$SRC" "$FRESH" >/dev/null 2>&1 || true
  if [[ "$KEEP" -eq 0 ]]; then rm -rf -- "$WORK"; else echo "kept: $WORK"; fi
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
# sql CONTAINER DATABASE STATEMENT -> unaligned tuples, errors fail the step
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

echo "== 1. source volume (read-only use, isolated)" | tee -a "$REPORT"
docker run -d --name "$SRC" --network none -e POSTGRES_PASSWORD=unused \
  -v "$SOURCE_VOLUME":/var/lib/postgresql/data "$IMAGE" >/dev/null
wait_ready "$SRC" devlog_bootstrap

check "source identity row matches the requested installation" \
  "$INSTALLATION_ID $ISSUER" \
  "$(sql "$SRC" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")"

echo "== 2. dump application and keycloak data (owners kept, no cluster roles)" | tee -a "$REPORT"
docker exec -u postgres "$SRC" pg_dump -Fc -U devlog_bootstrap -d devlog_ai -f /tmp/devlog_ai.dump
docker exec -u postgres "$SRC" pg_dump -Fc -U devlog_bootstrap -d keycloak -f /tmp/keycloak.dump
docker cp "$SRC":/tmp/devlog_ai.dump "$WORK/devlog_ai.dump"
docker cp "$SRC":/tmp/keycloak.dump "$WORK/keycloak.dump"
fingerprint "$SRC" > "$WORK/fingerprint-source.txt"
rowcounts "$SRC" > "$WORK/rowcounts-source.txt"
sql "$SRC" devlog_ai "SELECT installed_rank||'|'||version||'|'||coalesce(checksum::text,'')||'|'||success FROM flyway_schema_history ORDER BY 1" > "$WORK/flyway-source.txt"

echo "== 3. fresh cluster from the current release bootstrap" | tee -a "$REPORT"
docker run -d --name "$FRESH" --network none -e POSTGRES_USER=devlog_bootstrap \
  -e POSTGRES_PASSWORD="$BOOTSTRAP_PW" -e POSTGRES_DB=postgres "$IMAGE" >/dev/null
wait_ready "$FRESH" devlog_bootstrap
docker cp "$INIT_SCRIPT" "$FRESH":/tmp/postgres-init.sh
docker exec -u postgres -e POSTGRES_USER=devlog_bootstrap -e POSTGRES_DB=postgres \
  -e DEVLOG_STANDALONE_INSTALLATION_ID="$INSTALLATION_ID" -e KEYCLOAK_ISSUER_URI="$ISSUER" \
  -e DEVLOG_DB_PASSWORD="$DEVLOG_PW" -e KEYCLOAK_DB_PASSWORD="$KEYCLOAK_PW" \
  "$FRESH" bash /tmp/postgres-init.sh

echo "== 4. restore data into the fresh cluster" | tee -a "$REPORT"
docker cp "$WORK/devlog_ai.dump" "$FRESH":/tmp/devlog_ai.dump
docker cp "$WORK/keycloak.dump" "$FRESH":/tmp/keycloak.dump
set +e
docker exec -u postgres "$FRESH" pg_restore --clean --if-exists -U devlog_bootstrap -d devlog_ai /tmp/devlog_ai.dump 2>"$WORK/restore-devlog_ai.err"
RESTORE_A=$?
docker exec -u postgres "$FRESH" pg_restore --clean --if-exists -U devlog_bootstrap -d keycloak /tmp/keycloak.dump 2>"$WORK/restore-keycloak.err"
RESTORE_B=$?
set -e
check "pg_restore devlog_ai exits 0" "0" "$RESTORE_A"
check "pg_restore keycloak exits 0" "0" "$RESTORE_B"

echo "== 5. checks: roles, catalog, data, identity, Flyway, reservation, extension" | tee -a "$REPORT"
ROLES="SELECT rolname||' oid='||oid||' super='||rolsuper||' createdb='||rolcreatedb||' createrole='||rolcreaterole||' bypassrls='||rolbypassrls||' replication='||rolreplication FROM pg_roles WHERE rolname IN ('devlog','devlog_bootstrap','keycloak') ORDER BY 1"
DEVLOG_ROLE=$(sql "$FRESH" postgres "SELECT (oid<>10)::text||' '||rolsuper::text||' '||rolcreatedb::text||' '||rolcreaterole::text||' '||rolbypassrls::text||' '||rolreplication::text FROM pg_roles WHERE rolname='devlog'")
check "fresh devlog is not OID 10 and has no superuser or elevated attributes" "true false false false false false" "$DEVLOG_ROLE"
check "fresh devlog_bootstrap is the only superuser in the cluster" "devlog_bootstrap" \
  "$(sql "$FRESH" postgres "SELECT string_agg(rolname, ',' ORDER BY rolname) FROM pg_roles WHERE rolsuper AND rolname NOT LIKE 'pg\\_%'")"
info "source roles for comparison:"; sql "$SRC" postgres "$ROLES" | tee -a "$REPORT"

fingerprint "$FRESH" > "$WORK/fingerprint-fresh.txt"
if diff -q "$WORK/fingerprint-source.txt" "$WORK/fingerprint-fresh.txt" >/dev/null; then
  pass "catalog fingerprint identical (relations, functions, schemas, triggers, owners, ACLs; extension members excluded)"
else
  fail "catalog fingerprint differs"; diff "$WORK/fingerprint-source.txt" "$WORK/fingerprint-fresh.txt" | head -20 | tee -a "$REPORT"
fi
info "extension owners source=[$(sql "$SRC" devlog_ai "SELECT string_agg(extname||':'||pg_get_userbyid(extowner), ',' ORDER BY extname) FROM pg_extension")] fresh=[$(sql "$FRESH" devlog_ai "SELECT string_agg(extname||':'||pg_get_userbyid(extowner), ',' ORDER BY extname) FROM pg_extension")]"

rowcounts "$FRESH" > "$WORK/rowcounts-fresh.txt"
if diff -q "$WORK/rowcounts-source.txt" "$WORK/rowcounts-fresh.txt" >/dev/null; then
  pass "row count of every application table identical ($(wc -l < "$WORK/rowcounts-fresh.txt") tables, AI persistent state included)"
else
  fail "row counts differ"; diff "$WORK/rowcounts-source.txt" "$WORK/rowcounts-fresh.txt" | head -20 | tee -a "$REPORT"
fi

sql "$FRESH" devlog_ai "SELECT installed_rank||'|'||version||'|'||coalesce(checksum::text,'')||'|'||success FROM flyway_schema_history ORDER BY 1" > "$WORK/flyway-fresh.txt"
if diff -q "$WORK/flyway-source.txt" "$WORK/flyway-fresh.txt" >/dev/null; then
  pass "Flyway history identical to the source ($(wc -l < "$WORK/flyway-fresh.txt") rows, checksums included)"
else
  fail "Flyway history differs from the source"
fi
check "Flyway latest successful version equals the source" \
  "$(sql "$SRC" devlog_ai "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1")" \
  "$(sql "$FRESH" devlog_ai "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1")"
check "Flyway failed migrations in the fresh cluster" "0" \
  "$(sql "$FRESH" devlog_ai "SELECT count(*) FROM flyway_schema_history WHERE NOT success")"

check "identity row identical" \
  "$(sql "$SRC" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")" \
  "$(sql "$FRESH" devlog_ai "SELECT installation_id||' '||issuer FROM devlog_installation.identity")"

PROBE="BEGIN; INSERT INTO projects (id,name,slug,description,status,created_at,updated_at) VALUES (gen_random_uuid(),'probe','probe-$TAG','synthetic','ACTIVE',now(),now()); SELECT 'in=' || (SELECT count(*) FROM standalone_first_project); ROLLBACK; SELECT 'after=' || (SELECT count(*) FROM standalone_first_project);"
PROBE_SRC=$(docker exec -u postgres "$SRC" psql -X -Atq -v ON_ERROR_STOP=1 -U devlog_bootstrap -d devlog_ai -c "$PROBE" | tr '\n' ' ')
PROBE_FRESH=$(docker exec -u postgres "$FRESH" psql -X -Atq -v ON_ERROR_STOP=1 -U devlog_bootstrap -d devlog_ai -c "$PROBE" | tr '\n' ' ')
check "reservation trigger behaves identically inside a rolled-back insert" "$PROBE_SRC" "$PROBE_FRESH"
check "reservation trigger exists in the fresh cluster" "1" \
  "$(sql "$FRESH" devlog_ai "SELECT count(*) FROM pg_trigger WHERE tgname='reserve_standalone_first_project' AND NOT tgisinternal")"

check "pgvector operator works in the fresh cluster" "1" \
  "$(sql "$FRESH" devlog_ai "SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector" | awk '{printf "%d", $1+0.5}')"

echo "== 6. explicit steps in the disposable cluster: Keycloak hardening and collation refresh" | tee -a "$REPORT"
sql "$FRESH" postgres "REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;" >/dev/null
sql "$FRESH" postgres "ALTER DATABASE postgres REFRESH COLLATION VERSION;" >/dev/null
check "devlog cannot connect to the keycloak database after REVOKE" "denied" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d keycloak -c "SELECT 1" >/dev/null 2>&1 && echo allowed || echo denied)"
check "devlog can still connect to devlog_ai" "ok" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d devlog_ai -c "SELECT 1" >/dev/null 2>&1 && echo ok || echo failed)"
check "keycloak still logs in to its own database" "ok" \
  "$(docker exec -u postgres -e PGPASSWORD="$KEYCLOAK_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U keycloak -d keycloak -c "SELECT 1" >/dev/null 2>&1 && echo ok || echo failed)"
check "keycloak database owner unchanged" "keycloak" \
  "$(sql "$FRESH" postgres "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='keycloak'")"
check "devlog can read application data over TCP after hardening" "$(sql "$SRC" devlog_ai "SELECT count(*) FROM projects")" \
  "$(docker exec -u postgres -e PGPASSWORD="$DEVLOG_PW" "$FRESH" psql -X -Atq -h 127.0.0.1 -U devlog -d devlog_ai -c "SELECT count(*) FROM projects")"

echo "" | tee -a "$REPORT"
if ((FAILURES == 0)); then
  echo "RESULT: PASSED (all checks)" | tee -a "$REPORT"
  [[ "$KEEP" -eq 1 ]] && cp "$REPORT" "$WORK/report.txt" || true
  exit 0
fi
echo "RESULT: FAILED ($FAILURES check(s))" | tee -a "$REPORT"
exit 1
