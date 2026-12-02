#!/usr/bin/env bash
set -euo pipefail

# Verify container status, API liveness, PostgreSQL readiness, and host disk space.
# Usage: ./scripts/health-check.sh <staging|production> [https://domain]

ENV_NAME="${1:-production}"
PUBLIC_URL="${2:-}"

case "${ENV_NAME}" in
  staging)
    PORT="8001"
    COMPOSE_FILE="compose.staging.yaml"
    ENV_FILE=".env.staging"
    ;;
  production)
    PORT="8000"
    COMPOSE_FILE="compose.production.yaml"
    ENV_FILE=".env.production"
    ;;
  *)
    echo "Usage: $0 <staging|production> [https://domain]" >&2
    exit 1
    ;;
esac

echo "[1/4] Checking Docker Compose services (${ENV_NAME})..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" ps

echo "[2/4] Checking API liveness on 127.0.0.1:${PORT}..."
curl -fsS --retry 6 --retry-delay 5 "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null

echo "[3/4] Checking API + PostgreSQL readiness on 127.0.0.1:${PORT}..."
curl -fsS --retry 6 --retry-delay 5 "http://127.0.0.1:${PORT}/api/v1/health/ready" >/dev/null

echo "[4/4] Checking host disk utilization..."
DISK_USED=$(df --output=pcent / | tail -n 1 | tr -dc '0-9')
if [[ "${DISK_USED}" -ge 85 ]]; then
  echo "WARNING: Root disk usage is ${DISK_USED}% (>= 85%)." >&2
  exit 1
fi

if [[ -n "${PUBLIC_URL}" ]]; then
  echo "[Optional] Checking public HTTPS endpoint ${PUBLIC_URL}..."
  curl -fsS --retry 3 --retry-delay 3 "${PUBLIC_URL}/api/v1/health/ready" >/dev/null
fi

echo "Health check passed for ${ENV_NAME} (disk ${DISK_USED}%)."
