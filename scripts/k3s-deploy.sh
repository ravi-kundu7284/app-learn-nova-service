#!/usr/bin/env bash
set -euo pipefail

# Deploy Learnova PostgreSQL (PVC) + FastAPI (private ClusterIP Service) onto EC2 K3s.
# Deployment order:
#   1. Ensure namespace & verify secrets exist
#   2. Deploy PostgreSQL with persistent storage and wait until ready
#   3. Run safe Alembic migrations (alembic upgrade head)
#   4. Deploy FastAPI with private ClusterIP Service and update image
#   5. Verify DB connectivity, API health (/health & /health/ready), and application logs
#
# Usage: ./scripts/k3s-deploy.sh <staging|production> <registry/image:tag>

ENV_NAME="${1:-}"
IMAGE_REF="${2:-}"

if [[ -z "${ENV_NAME}" || -z "${IMAGE_REF}" ]]; then
  echo "Usage: $0 <staging|production> <registry/image:tag>" >&2
  exit 1
fi

case "${ENV_NAME}" in
  staging)
    NAMESPACE="learnova-staging"
    OVERLAY_DIR="k8s/overlays/staging"
    ;;
  production)
    NAMESPACE="learnova-prod"
    OVERLAY_DIR="k8s/overlays/production"
    ;;
  *)
    echo "Environment must be staging or production." >&2
    exit 1
    ;;
esac

export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"

echo "[1/5] Ensuring namespace '${NAMESPACE}' and verifying secrets..."
kubectl get namespace "${NAMESPACE}" >/dev/null 2>&1 || kubectl create namespace "${NAMESPACE}"

if ! kubectl -n "${NAMESPACE}" get secret learnova-api-secrets >/dev/null 2>&1; then
  echo "ERROR: Secret 'learnova-api-secrets' is missing in namespace '${NAMESPACE}'." >&2
  echo "Create it once from k8s/base/secret.example.yaml before deploying." >&2
  exit 1
fi

if [[ -n "${REGISTRY_SERVER:-}" && -n "${REGISTRY_USER:-}" && -n "${REGISTRY_PASSWORD:-}" ]]; then
  kubectl -n "${NAMESPACE}" create secret docker-registry regcred \
    --docker-server="${REGISTRY_SERVER}" \
    --docker-username="${REGISTRY_USER}" \
    --docker-password="${REGISTRY_PASSWORD}" \
    --dry-run=client -o yaml | kubectl apply -f -
fi

echo "[2/5] Applying Kustomize manifests (${OVERLAY_DIR}) & waiting for PostgreSQL PVC..."
kubectl apply -k "${OVERLAY_DIR}"
kubectl -n "${NAMESPACE}" rollout status deployment/postgres --timeout=180s

echo "[3/5] Running safe Alembic migrations (alembic upgrade head)..."
MIGRATE_JOB="learnova-migrate-$(date -u +%s)"
kubectl -n "${NAMESPACE}" delete job -l app=learnova-migrate --ignore-not-found=true >/dev/null 2>&1 || true

cat <<EOF | kubectl -n "${NAMESPACE}" apply -f -
apiVersion: batch/v1
kind: Job
metadata:
  name: ${MIGRATE_JOB}
  labels:
    app: learnova-migrate
spec:
  backoffLimit: 1
  ttlSecondsAfterFinished: 300
  template:
    spec:
      restartPolicy: Never
      imagePullSecrets:
        - name: regcred
      securityContext:
        runAsNonRoot: true
        runAsUser: 1001
        runAsGroup: 1001
      containers:
        - name: migrate
          image: ${IMAGE_REF}
          command: ["alembic", "upgrade", "head"]
          envFrom:
            - configMapRef:
                name: learnova-api-config
            - secretRef:
                name: learnova-api-secrets
EOF

if ! kubectl -n "${NAMESPACE}" wait --for=condition=complete --timeout=180s "job/${MIGRATE_JOB}"; then
  echo "ERROR: Alembic migration job failed. Logs:" >&2
  kubectl -n "${NAMESPACE}" logs "job/${MIGRATE_JOB}" >&2 || true
  exit 1
fi

echo "[4/5] Deploying FastAPI (${IMAGE_REF}) behind private ClusterIP Service..."
kubectl -n "${NAMESPACE}" set image deployment/learnova-api "learnova-api=${IMAGE_REF}"
if ! kubectl -n "${NAMESPACE}" rollout status deployment/learnova-api --timeout=180s; then
  echo "FastAPI rollout failed; rolling back deployment..." >&2
  kubectl -n "${NAMESPACE}" rollout undo deployment/learnova-api || true
  exit 1
fi

echo "[5/5] Verifying DB connectivity, API health, and logs..."
kubectl -n "${NAMESPACE}" get pods,svc,pvc

kubectl -n "${NAMESPACE}" exec deployment/learnova-api -- \
  python -c "import urllib.request, json; print('HEALTH:', urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=5).read().decode()); print('READY:', urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=5).read().decode())"

echo "--- Recent FastAPI logs ---"
kubectl -n "${NAMESPACE}" logs deployment/learnova-api --tail=30
echo "--- Recent PostgreSQL logs ---"
kubectl -n "${NAMESPACE}" logs deployment/postgres --tail=15

echo "K3s deployment verified for ${ENV_NAME}: ${IMAGE_REF}"
