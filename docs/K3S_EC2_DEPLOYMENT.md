# EC2 K3s Deployment Guide (Ordered 5-Step Runbook)

This guide matches the 5-step deployment order for running **Learnova FastAPI + PostgreSQL** on your EC2 K3s cluster while keeping the Next.js frontend on **Vercel** and CI/CD on **Azure DevOps**.

---

## Step 1 — Connect to the Existing GitHub Backend Repository
1. On the EC2 K3s host (Ubuntu):
   ```bash
   sudo mkdir -p /opt/learnova && sudo chown -R "$USER:$USER" /opt/learnova
   cd /opt/learnova
   git clone https://github.com/ravi-kundu7284/app-learn-nova-service.git
   cd app-learn-nova-service
   chmod +x scripts/*.sh
   ```
2. In **Azure DevOps**, connect the pipeline to `ravi-kundu7284/app-learn-nova-service` using [azure-pipelines.yml](../azure-pipelines.yml) with Variable Groups **`APP_NOVA_SERVICE`** and **`Docker_Credentials`**.

---

## Step 2 — Build and Publish the FastAPI Docker Image
Azure DevOps (`pipelines/ci.yml`) automatically runs Ruff, `compileall`, Alembic dry-run, Pytest, Trivy image scan, and pushes an immutable `<commit-sha>` image using `Docker_Credentials` (AWS ECR or Docker Hub).

To build and push manually from a workstation or EC2:
```bash
docker build -t <registry>/learnova-api:<commit-sha> .
docker push <registry>/learnova-api:<commit-sha>
```

---

## Step 3 — Deploy PostgreSQL with Persistent Storage
Manifests live in [k8s/base/](../k8s/base):
- [postgres-pvc.yaml](../k8s/base/postgres-pvc.yaml): `10Gi` `PersistentVolumeClaim` (`local-path` StorageClass)
- [postgres-deployment.yaml](../k8s/base/postgres-deployment.yaml): `postgres:16.6-alpine` (`Recreate` strategy, `pg_isready` probes)
- [postgres-service.yaml](../k8s/base/postgres-service.yaml): Private `ClusterIP` Service (`postgres:5432`)

Create namespace and secret once per environment (never commit real secrets):
```bash
kubectl create namespace learnova-prod
kubectl -n learnova-prod create secret generic learnova-api-secrets \
  --from-literal=POSTGRES_USER=learnova_prod_app \
  --from-literal=POSTGRES_PASSWORD='<STRONG_DB_PASSWORD>' \
  --from-literal=DATABASE_URL='postgresql+psycopg://learnova_prod_app:<STRONG_DB_PASSWORD>@postgres:5432/learnova_prod' \
  --from-literal=JWT_SECRET_KEY='<64_CHAR_RANDOM_SECRET>' \
  --from-literal=AI_API_KEY='<AI_API_KEY>' \
  --from-literal=AI_MODEL='gpt-4o-mini' \
  --from-literal=S3_BUCKET_NAME='learnova-prod-private'
```

---

## Step 4 — Deploy FastAPI with a Private Kubernetes Service
[api-service.yaml](../k8s/base/api-service.yaml) creates a private `ClusterIP` Service (`learnova-api:8000`) — never exposed as NodePort/LoadBalancer directly. External HTTPS traffic enters through K3s Traefik Ingress ([api-ingress.yaml](../k8s/base/api-ingress.yaml)) or host Nginx.

Run the automated 5-step K3s deployment script (applies PVC/Postgres, runs `alembic upgrade head` Job, rolls out FastAPI, and verifies health/logs):
```bash
REGISTRY_SERVER='<registry>' REGISTRY_USER='<user>' REGISTRY_PASSWORD='<password>' \
  ./scripts/k3s-deploy.sh production <registry>/learnova-api:<commit-sha>
```

---

## Step 5 — Verify Database Connectivity, API Health & Application Logs
```bash
# 1. Inspect pods, private services, and persistent volume claim
kubectl -n learnova-prod get pods,svc,pvc

# 2. Verify PostgreSQL readiness directly
kubectl -n learnova-prod exec deployment/postgres -- pg_isready -U learnova_prod_app -d learnova_prod

# 3. Verify FastAPI liveness and PostgreSQL connectivity (/health/ready runs SELECT 1)
kubectl -n learnova-prod exec deployment/learnova-api -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready').read().decode())"

# 4. Inspect live application & database logs
kubectl -n learnova-prod logs deployment/learnova-api --tail=50
kubectl -n learnova-prod logs deployment/postgres --tail=30
```

## K3s PostgreSQL Backup & Restore (PVC)
```bash
# Backup directly from the K3s postgres pod
kubectl -n learnova-prod exec deployment/postgres -- \
  pg_dump -U learnova_prod_app -d learnova_prod --no-owner --no-acl | gzip -9 > learnova_prod_$(date -u +%Y%m%d).sql.gz
```
