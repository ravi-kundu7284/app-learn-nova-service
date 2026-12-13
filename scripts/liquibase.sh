#!/usr/bin/env bash
set -euo pipefail

# Run Liquibase migrations against PostgreSQL.
# Usage: ./scripts/liquibase.sh <update|status|validate|history|rollback-count> [count]

CMD="${1:-update}"
COUNT="${2:-1}"
DEFAULTS_FILE="${LIQUIBASE_PROPERTIES:-liquibase/liquibase.properties}"

if [[ ! -f "${DEFAULTS_FILE}" ]]; then
  echo "Missing ${DEFAULTS_FILE}. Copy liquibase/liquibase.properties.example first." >&2
  exit 1
fi

if command -v python3 >/dev/null 2>&1; then
  python3 - "${DEFAULTS_FILE}" <<'PY' || true
import re, sys
from pathlib import Path
from urllib.parse import quote_plus
try:
    import psycopg
except ImportError:
    sys.exit(0)

props = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or (":" not in line and "=" not in line):
        continue
    sep = ":" if ":" in line and (line.find("=") == -1 or line.find(":") < line.find("=")) else "="
    k, v = line.split(sep, 1)
    props[k.strip()] = v.strip()

schema = props.get("liquibaseSchemaName", "").strip()
jdbc_url = props.get("url", "")
if schema and schema != "public" and jdbc_url.startswith("jdbc:postgresql://"):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
        raise ValueError(f"Invalid liquibaseSchemaName: {schema!r}")
    host_db = jdbc_url.removeprefix("jdbc:postgresql://").split("?", 1)[0]
    user = quote_plus(props.get("username", "postgres"))
    pwd = quote_plus(props.get("password", ""))
    with psycopg.connect(f"postgresql://{user}:{pwd}@{host_db}", autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
PY
fi

ARGS=("--defaults-file=${DEFAULTS_FILE}" "${CMD}")
if [[ "${CMD}" == "rollback-count" ]]; then
  ARGS+=("${COUNT}")
fi

if command -v liquibase >/dev/null 2>&1; then
  liquibase "${ARGS[@]}"
elif command -v docker >/dev/null 2>&1; then
  docker run --rm --network host -v "${PWD}:/liquibase/workspace" -w /liquibase/workspace \
    liquibase/liquibase:4.29-alpine "${ARGS[@]}"
else
  echo "Neither 'liquibase' CLI nor 'docker' is installed." >&2
  exit 1
fi
