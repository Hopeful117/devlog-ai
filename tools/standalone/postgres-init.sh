#!/bin/bash
set -euo pipefail

if [[ ! "${DEVLOG_STANDALONE_INSTALLATION_ID:-}" =~ ^devlog-[0-9a-f]{16}$ ||
      "${KEYCLOAK_ISSUER_URI:-}" != http://devlog.localhost:18084/realms/devlog ]]; then
    printf 'PostgreSQL initialization blocked: standalone installation identity or issuer is invalid.\n' >&2
    exit 1
fi

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv devlog_password DEVLOG_DB_PASSWORD
\getenv keycloak_password KEYCLOAK_DB_PASSWORD
SELECT format('CREATE ROLE devlog LOGIN PASSWORD %L', :'devlog_password') \gexec
SELECT format('CREATE ROLE keycloak LOGIN PASSWORD %L', :'keycloak_password') \gexec
CREATE DATABASE devlog_ai OWNER devlog;
CREATE DATABASE keycloak OWNER keycloak;
REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;
\connect devlog_ai
CREATE EXTENSION IF NOT EXISTS vector;
\getenv installation_id DEVLOG_STANDALONE_INSTALLATION_ID
\getenv issuer KEYCLOAK_ISSUER_URI
CREATE SCHEMA devlog_installation;
CREATE TABLE devlog_installation.identity (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    installation_id TEXT NOT NULL,
    issuer TEXT NOT NULL
);
INSERT INTO devlog_installation.identity (installation_id, issuer)
VALUES (:'installation_id', :'issuer');
GRANT USAGE ON SCHEMA devlog_installation TO devlog;
GRANT SELECT ON devlog_installation.identity TO devlog;
SQL
