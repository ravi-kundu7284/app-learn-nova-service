#!/usr/bin/env bash
set -euo pipefail

# Daily compressed PostgreSQL backup + S3 upload + verification.
# Usage: ./scripts/backup-db.sh <staging|production>

ENV_NAME="${1:-production}"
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
    echo "Usage: $0 <staging|production>" >&2
    exit 1
    ;;
esac

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

BACKUP_BUCKET="${BACKUP_S3_BUCKET:-${S3_BUCKET_NAME:-}}"
if [[ -z "${BACKUP_BUCKET}" ]]; then
  echo "Set BACKUP_S3_BUCKET or S3_BUCKET_NAME before running backup." >&2
  exit 1
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="/tmp/learnova-backups/${ENV_NAME}"
mkdir -p "${BACKUP_DIR}"
LOCAL_FILE="${BACKUP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.sql.gz"
S3_KEY="backups/${ENV_NAME}/${POSTGRES_DB}_${TIMESTAMP}.sql.gz"

notify_failure() {
  local msg="Learnova ${ENV_NAME} backup FAILED at $(date -u +%FT%TZ)"
  echo "${msg}" >&2
  if [[ -n "${BACKUP_ALERT_SNS_ARN:-}" ]]; then
    aws sns publish --region "${S3_REGION:-ap-south-1}" \
      --topic-arn "${BACKUP_ALERT_SNS_ARN}" \
      --subject "Learnova Backup Failure (${ENV_NAME})" \
      --message "${msg}" >/dev/null 2>&1 || true
  fi
}
trap notify_failure ERR

echo "[1/4] Dumping PostgreSQL (${DB_SERVICE})..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T "${DB_SERVICE}" \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --no-owner --no-acl \
  | gzip -9 > "${LOCAL_FILE}"

echo "[2/4] Verifying compressed archive integrity..."
gzip -t "${LOCAL_FILE}"
if [[ ! -s "${LOCAL_FILE}" ]]; then
  echo "Backup archive is empty: ${LOCAL_FILE}" >&2
  exit 1
fi

echo "[3/4] Uploading to s3://${BACKUP_BUCKET}/${S3_KEY}..."
aws s3 cp "${LOCAL_FILE}" "s3://${BACKUP_BUCKET}/${S3_KEY}" \
  --region "${S3_REGION:-ap-south-1}" \
  --sse AES256 \
  --only-show-errors

echo "[4/4] Verifying S3 object presence and size..."
REMOTE_BYTES=$(aws s3api head-object \
  --region "${S3_REGION:-ap-south-1}" \
  --bucket "${BACKUP_BUCKET}" \
  --key "${S3_KEY}" \
  --query "ContentLength" --output text)

if [[ -z "${REMOTE_BYTES}" || "${REMOTE_BYTES}" -le 0 ]]; then
  echo "S3 object verification failed for ${S3_KEY}" >&2
  exit 1
fi

rm -f "${LOCAL_FILE}"
echo "Backup verified successfully: s3://${BACKUP_BUCKET}/${S3_KEY} (${REMOTE_BYTES} bytes)"
