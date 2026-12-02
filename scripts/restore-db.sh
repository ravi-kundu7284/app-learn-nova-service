#!/usr/bin/env bash
set -euo pipefail

# Safe PostgreSQL restore script: restores into a separate target database by default
# so live production data is never overwritten accidentally.
# Usage: ./scripts/restore-db.sh <staging|production> <s3-key> [target_db_name]

ENV_NAME="${1:-}"
S3_KEY="${2:-}"
TARGET_DB="${3:-learnova_restore_verify}"

if [[ -z "${ENV_NAME}" || -z "${S3_KEY}" ]]; then
  echo "Usage: $0 <staging|production> <s3-key> [target_db_name]" >&2
  exit 1
fi

case "${ENV_NAME}" in
  staging)
    ENV_FILE=".env.staging"
    DB_SERVICE="db-staging"
    COMPOSE_FILE="compose.staging.yaml"
    ;;
  production)
    ENV_FILE=".env.production"
    DB_SERVICE="db-prod"
    COMPOSE_FILE="compose.production.yaml"
    ;;
  *)
    echo "Environment must be staging or production." >&2
    exit 1
    ;;
esac

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

if [[ "${TARGET_DB}" == "${POSTGRES_DB}" && "${CONFIRM_OVERWRITE_LIVE:-no}" != "YES_OVERWRITE_LIVE" ]]; then
  echo "Refusing to restore directly over live database '${POSTGRES_DB}'." >&2
  echo "Restore to a verification DB (default: learnova_restore_verify) or set CONFIRM_OVERWRITE_LIVE=YES_OVERWRITE_LIVE." >&2
  exit 1
fi

BACKUP_BUCKET="${BACKUP_S3_BUCKET:-${S3_BUCKET_NAME:-}}"
LOCAL_RESTORE="/tmp/restore_$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
trap 'rm -f "${LOCAL_RESTORE}"' EXIT

echo "[1/4] Downloading s3://${BACKUP_BUCKET}/${S3_KEY}..."
aws s3 cp "s3://${BACKUP_BUCKET}/${S3_KEY}" "${LOCAL_RESTORE}" \
  --region "${S3_REGION:-ap-south-1}" \
  --only-show-errors

echo "[2/4] Verifying archive integrity..."
gzip -t "${LOCAL_RESTORE}"

echo "[3/4] Ensuring target database '${TARGET_DB}' exists..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T "${DB_SERVICE}" \
  psql -U "${POSTGRES_USER}" -d postgres -v ON_ERROR_STOP=1 -c \
  "SELECT 'CREATE DATABASE ${TARGET_DB}' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${TARGET_DB}')\\gexec"

echo "[4/4] Restoring into '${TARGET_DB}'..."
gunzip -c "${LOCAL_RESTORE}" | docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T "${DB_SERVICE}" \
  psql -U "${POSTGRES_USER}" -d "${TARGET_DB}" -v ON_ERROR_STOP=1

echo "Restore completed into database '${TARGET_DB}'."
