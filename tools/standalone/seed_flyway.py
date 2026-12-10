"""Seed a synthetic source's Flyway history from the release Core image's own migrations.

A historical source is a Core deployment whose Flyway history exists. The
synthetic fixture never starts Core, so this seeder replays every SQL migration
from the image except the newest `hold_back`, recording official checksums in
flyway_schema_history. The held-back migration is then applied by the real
Flyway step during the rehearsal.

Usage: seed_flyway.py PROJECT CORE_IMAGE [HOLD_BACK]
The source stack must be stopped afterwards; this script restarts only its
PostgreSQL service, and stops it again.
"""

import io
import subprocess
import time
import sys
import tarfile
import zipfile
import re
from pathlib import Path

import historical_migration as m

DDL = """
CREATE TABLE IF NOT EXISTS flyway_schema_history (
  installed_rank INT NOT NULL,
  version VARCHAR(50),
  description VARCHAR(200) NOT NULL,
  type VARCHAR(20) NOT NULL,
  script VARCHAR(1000) NOT NULL,
  checksum INT,
  installed_by VARCHAR(100) NOT NULL,
  installed_on TIMESTAMP NOT NULL DEFAULT now(),
  execution_time INT NOT NULL,
  success BOOLEAN NOT NULL,
  CONSTRAINT flyway_schema_history_pk PRIMARY KEY (installed_rank));
CREATE INDEX IF NOT EXISTS flyway_schema_history_s_idx ON flyway_schema_history (success);
"""


def core_migrations(core_image: str) -> list[tuple[str, str, bytes]]:
    created = subprocess.run(["docker", "create", "--pull=never", core_image],
                             capture_output=True, check=True, timeout=60).stdout.decode().strip()
    try:
        copied = subprocess.run(["docker", "cp", f"{created}:/app/app.jar", "-"],
                                capture_output=True, check=True, timeout=300).stdout
    finally:
        subprocess.run(["docker", "rm", created], capture_output=True, timeout=60)
    with tarfile.open(fileobj=io.BytesIO(copied)) as archive:
        jar = archive.extractfile(archive.next()).read()
    found = []
    with zipfile.ZipFile(io.BytesIO(jar)) as application:
        for name in application.namelist():
            match = re.fullmatch(r"BOOT-INF/classes/db/migration/V([0-9]+(?:\.[0-9]+)*)__([^/]+)\.sql", name)
            if match:
                found.append((match.group(1), match.group(2), application.read(name)))
    found.sort(key=lambda item: tuple(int(p) for p in item[0].split(".")))
    return found


def psql(container: str, database: str, password: str, sql: str) -> None:
    script = (password + "\n" + sql).encode("utf-8")
    result = subprocess.run(
        ["docker", "exec", "-i", container, "bash", "-ec",
         'IFS= read -r PGPASSWORD; export PGPASSWORD; '
         'exec psql -X -h 127.0.0.1 -U devlog -d "$1" -v ON_ERROR_STOP=1 -q',
         "seed", database],
        input=script, capture_output=True, timeout=900, check=False)
    if result.returncode:
        raise SystemExit("seed SQL failed: " + result.stderr.decode(errors="replace")[-400:])


def main(argv: list[str]) -> None:
    project, core_image = argv[0], argv[1]
    hold_back = int(argv[2]) if len(argv) > 2 else 1
    container = subprocess.run(
        ["docker", "ps", "-a", "--filter", f"label=com.docker.compose.project={project}",
         "--filter", "label=com.docker.compose.service=postgres", "--format", "{{.Names}}"],
        capture_output=True, text=True, check=True).stdout.split()
    if len(container) != 1:
        raise SystemExit("expected exactly one postgres container for the synthetic source")
    container = container[0]
    env = subprocess.run(["docker", "inspect", container, "--format",
                          "{{range .Config.Env}}{{println .}}{{end}}"],
                         capture_output=True, text=True, check=True).stdout
    password = next(line.split("=", 1)[1] for line in env.splitlines() if line.startswith("POSTGRES_PASSWORD="))
    migrations = core_migrations(core_image)
    applied = migrations[:-hold_back] if hold_back else migrations
    subprocess.run(["docker", "start", container], capture_output=True, check=True, timeout=300)
    try:
        for _ in range(120):
            ready = subprocess.run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "devlog"],
                                   capture_output=True, timeout=30)
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise SystemExit("PostgreSQL did not become ready for the Flyway seed")
        psql(container, "devlog_ai", password, DDL)
        for rank, (version, description, sql) in enumerate(applied, start=1):
            psql(container, "devlog_ai", password, sql.decode("utf-8") + "\n")
            checksum = m.flyway_sql_bytes_checksum(sql)
            label = description.replace("_", " ").replace("'", "''")
            psql(container, "devlog_ai", password,
                 "INSERT INTO flyway_schema_history VALUES "
                 f"({rank}, '{version}', '{label}', 'SQL', 'V{version}__{description}.sql', "
                 f"{checksum}, 'devlog', now(), 0, true);\n")
        print({"seededVersions": [item[0] for item in applied],
               "heldBack": [item[0] for item in migrations[len(applied):]],
               "latestSeeded": applied[-1][0] if applied else None})
    finally:
        subprocess.run(["docker", "stop", container], capture_output=True, timeout=300)


if __name__ == "__main__":
    main(sys.argv[1:])
