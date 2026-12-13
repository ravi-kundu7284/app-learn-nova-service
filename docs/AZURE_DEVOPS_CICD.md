# Azure DevOps CI/CD Guide

## 1. Pipeline Architecture
- [azure-pipelines.yml](../azure-pipelines.yml): Main entry pipeline triggered on `main` and PRs to `main`.
- [pipelines/ci.yml](../pipelines/ci.yml): Runs Ruff (`F, I, UP`), `compileall`, Alembic dry-run, Pytest (`JUnit` results), `pip-audit`, Docker build (immutable `$(Build.SourceVersion)` tag), Trivy vulnerability scan (`HIGH, CRITICAL`), and ECR push.
- [pipelines/deploy-staging.yml](../pipelines/deploy-staging.yml): Deploys to `learnova-staging` (`staging-api.learnova.in`) over restricted SSH, applies safe Alembic migrations, and runs health checks.
- [pipelines/deploy-production.yml](../pipelines/deploy-production.yml): Requires manual approval on Azure DevOps environment `learnova-production`, deploys `api.learnova.in`, verifies `/api/v1/health/ready`, and supports automated rollback.

## 2. Azure DevOps Setup Steps
1. Create Azure DevOps project **Learnova** and connect your GitHub repository (`ravi-kundu7284/app-learn-nova-service`).
2. Create **Environments** (`Pipelines → Environments`):
   - `learnova-staging`
   - `learnova-production` → **Approvals and checks → Approvals** → Add lead reviewer(s).
3. Upload restricted ED25519 SSH key as **Secure File** (`Pipelines → Library → Secure files`): `learnova-ec2-deploy-key`.
4. Create **Variable Groups** (`Pipelines → Library → Variable groups`):
   - `APP_NOVA_SERVICE` (backend service settings):
     - `AWS_REGION` (`ap-south-1`), `EC2_HOST`, `EC2_SSH_USER` (`deploy`), `EC2_APP_DIR` (`/opt/learnova/app-learn-nova-service`), and secret `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (restricted `LearnovaCIDeployer`, rotated every 90 days).
   - `APP_NOVA_UI` (frontend service settings):
     - `NEXT_PUBLIC_API_BASE_URL`, `azureSubscription`, `azureResourceGroup`, `devUiContainerAppName`, `prodUiContainerAppName`.
   - `Docker_Credentials` (common registry group linked by both `APP_NOVA_SERVICE` and `APP_NOVA_UI` pipelines):
     - `AWS_ECR_REGISTRY` (e.g. `123456789012.dkr.ecr.ap-south-1.amazonaws.com`), `containerRegistry`, `acrServiceConnection`.

> **AWS OIDC Note:** Prefer OIDC federation (`AWS IAM Identity Provider` for Azure DevOps / GitHub) if your Azure DevOps organization enables workload identity tokens for AWS STS `AssumeRoleWithWebIdentity`. Otherwise, use a dedicated IAM user scoped strictly to `ecr:*` on `learnova-api` (no EC2/S3/IAM admin rights) and rotate access keys every 90 days.

## 3. Required IAM Permissions for CI Pusher (`LearnovaCIDeployer`)
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecr:BatchCheckLayerAvailability",
        "ecr:CompleteLayerUpload",
        "ecr:InitiateLayerUpload",
        "ecr:PutImage",
        "ecr:UploadLayerPart"
      ],
      "Resource": "*"
    }
  ]
}
```
