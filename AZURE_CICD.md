# Azure DevOps CI/CD Setup (Learnova)

Both repositories include ready-to-run Azure Pipelines definitions:
- Backend: `app-learn-nova-service/azure-pipelines.yml`
- Frontend: `app-learn-nova-ui/azure-pipelines.yml`

## 1. Azure Resources Required
1. **Azure Container Registry (ACR)** (e.g. `learnovaacr.azurecr.io`)
2. **Azure Database for PostgreSQL Flexible Server** (staging & production databases)
3. **Azure Container Apps Environment** with 4 Container Apps:
   - `learnova-api-staging` & `learnova-api-prod` (port `8000`, `/health` probe)
   - `learnova-ui-staging` & `learnova-ui-prod` (port `3000`)

## 2. Azure DevOps Configuration
1. **Service Connections** (Project Settings → Service connections):
   - **Azure Resource Manager** connection → set as `azureSubscription`
   - **Docker Registry (Azure Container Registry)** connection → set as `acrServiceConnection`
2. **Environments** (Pipelines → Environments):
   - `learnova-staging`
   - `learnova-production` *(recommended: add a manual Approval check before prod deploys)*
3. **Pipeline / Variable Group Values**:
   - `containerRegistry`: e.g. `learnovaacr.azurecr.io`
   - `azureResourceGroup`: e.g. `rg-learnova`
   - `stagingContainerAppName`: `learnova-api-staging`
   - `prodContainerAppName`: `learnova-api-prod`
   - `stagingUiContainerAppName`: `learnova-ui-staging`
   - `prodUiContainerAppName`: `learnova-ui-prod`
   - `NEXT_PUBLIC_API_BASE_URL`: public URL of your deployed API (e.g. `https://learnova-api-prod.../api/v1`)
   - *(Secret)* `stagingDatabaseUrl` and `prodDatabaseUrl` for automated `alembic upgrade head` migrations

## 3. Container Runtime Env Vars (Azure Container Apps)
Set these on the API Container Apps (never in the UI image):
- `ENVIRONMENT=production`
- `DATABASE_URL` (PostgreSQL connection string)
- `JWT_SECRET_KEY` (32+ random characters)
- `CORS_ORIGINS` (your UI Container App URL)
- `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`
