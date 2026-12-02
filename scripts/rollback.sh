#!/usr/bin/env bash
set -euo pipefail

# Roll back Learnova API container to the previous deployed immutable image tag.
# Usage: ./scripts/rollback.sh <staging|production> [explicit-image-ref]

ENV_NAME="${1:-}"
EXPLICIT_IMAGE="${2:-}"

if [[ -z "${ENV_NAME}" ]]; then
  echo "Usage: $0 <staging|production> [explicit-image-ref]" >&2
  exit 1
fi

case "${ENV_NAME}" in
  staging)
    ENV_FILE=".env.staging"
    COMPOSE_FILE="compose.staging.yaml"
    API_SERVICE="api-staging"
    ;;
  production)
    ENV_FILE=".env.production"
    COMPOSE_FILE="compose.production.yaml"
    API_SERVICE="api-prod"
    ;;
  *)
    echo "Environment must be staging or production." >&2
    exit 1
    ;;
esac

STATE_FILE=".last-deployed-image.${ENV_NAME}"
if [[ -n "${EXPLICIT_IMAGE}" ]]; then
  TARGET_IMAGE="${EXPLICIT_IMAGE}"
elif [[ -f "${STATE_FILE}" ]]; then
  TARGET_IMAGE="$(cat "${STATE_FILE}")"
else
  echo "No previous image recorded in ${STATE_FILE} and no explicit image provided." >&2
  exit 1
fi

echo "Rolling back ${ENV_NAME} to ${TARGET_IMAGE}..."
export LEARNOVA_IMAGE="${TARGET_IMAGE}"
docker pull "${LEARNOVA_IMAGE}"
docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d --no-deps "${API_SERVICE}"

./scripts/health-check.sh "${ENV_NAME}"
echo "Rollback completed for ${ENV_NAME}: ${TARGET_IMAGE}"
