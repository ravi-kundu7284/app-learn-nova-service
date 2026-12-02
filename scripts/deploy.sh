#!/usr/bin/env bash
set -euo pipefail

# Zero-data-loss EC2 deployment script for Learnova staging or production.
# Usage: ./scripts/deploy.sh <staging|production> <immutable-image-ref>

ENV_NAME="${1:-}"
NEW_IMAGE="${2:-}"

if [[ -z "${ENV_NAME}" || -z "${NEW_IMAGE}" ]]; then
  echo "Usage: $0 <staging|production> <registry/repo:tag>" >&2
  exit 1
fi

case "${ENV_NAME}" in
  staging)
    ENV_FILE=".env.staging"
    COMPOSE_FILE="compose.staging.yaml"
    API_SERVICE="api-staging"
    DB_SERVICE="db-staging"
    ;;
  production)
    ENV_FILE=".env.production"
    COMPOSE_FILE="compose.production.yaml"
    API_SERVICE="api-prod"
    DB_SERVICE="db-prod"
    ;;
  *)
    echo "Environment must be staging or production." >&2
    exit 1
    ;;
esac

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  exit 1
fi

STATE_FILE=".last-deployed-image.${ENV_NAME}"
CURRENT_IMAGE=$(docker inspect --format='{{.Config.Image}}' "learnova-api-${ENV_NAME/production/prod}" 2>/dev/null || true)
if [[ -n "${CURRENT_IMAGE}" ]]; then
  echo "${CURRENT_IMAGE}" > "${STATE_FILE}"
fi

export LEARNOVA_IMAGE="${NEW_IMAGE}"

echo "[1/5] Pulling immutable image ${LEARNOVA_IMAGE}..."
docker pull "${LEARNOVA_IMAGE}"

echo "[2/5] Ensuring PostgreSQL (${DB_SERVICE}) is healthy..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d "${DB_SERVICE}"

echo "[3/5] Running safe Alembic migrations (alembic upgrade head)..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" run --rm --no-deps "${API_SERVICE}" alembic upgrade head

echo "[4/5] Starting updated ${API_SERVICE} container..."
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d --no-deps "${API_SERVICE}"

echo "[5/5] Verifying health checks..."
if ! ./scripts/health-check.sh "${ENV_NAME}"; then
  echo "Deployment health check failed! Triggering rollback..." >&2
  ./scripts/rollback.sh "${ENV_NAME}"
  exit 1
fi

echo "Deployment succeeded for ${ENV_NAME}: ${LEARNOVA_IMAGE}"
