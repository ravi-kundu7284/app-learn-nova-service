# Learnova API — Sprint 2

FastAPI + PostgreSQL backend foundation. This sprint includes user registration,
JWT login, `/users/me`, SQLAlchemy models, Alembic migrations, Docker and tests.

## Requirements

- Python 3.11+
- Docker Desktop (recommended for PostgreSQL)
- Git

## Windows PowerShell setup

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

For local development with Docker PostgreSQL:

```powershell
docker compose up -d db
```

Apply migrations and start API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

Open:
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health
- API health: http://localhost:8000/api/v1/health

## API endpoints

- `POST /api/v1/auth/register` — create account
- `POST /api/v1/auth/login` — OAuth2 form login, returns access token
- `GET /api/v1/users/me` — authenticated user profile

Registration JSON:

```json
{
  "email": "learner@example.com",
  "password": "ChangeThisPassword123",
  "full_name": "A Learner"
}
```

Login uses form fields `username` (email) and `password`, compatible with
FastAPI OAuth2 password bearer flow. The frontend can send
`application/x-www-form-urlencoded`.

## Environment variables

Copy `.env.example` to `.env`. Replace `JWT_SECRET_KEY` with a cryptographically
random secret before any shared/staging/production deployment. Never commit `.env`.

## Tests and quality checks

```powershell
pytest
ruff check .
```

Tests use an isolated SQLite database and do not require PostgreSQL.

## Important production notes

This is a secure starting foundation, not a complete production deployment.
Before production: use HTTPS, a managed secret store, email verification,
password reset, refresh-token rotation/revocation, rate limiting, audit logging,
database backups, monitoring and a reviewed CORS allowlist. The password grant
is used here for a first-party local MVP; consider Authorization Code + PKCE
when adding third-party clients or mobile applications.

Do not expose internal exception details to clients. Do not put AI provider keys
in the frontend. Add role/ownership authorization before exposing learner data.


## Sprint 3 — Learner profile and onboarding

New authenticated endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/onboarding/status` | Check whether the signed-in learner completed onboarding |
| POST | `/api/v1/onboarding` | Create or replace the learner profile and preferences |
| GET | `/api/v1/profile` | Read the signed-in learner's profile |
| PATCH | `/api/v1/profile` | Update the signed-in learner's profile |

The API never accepts a `user_id` in these requests. It derives the owner from the verified access token.

### Onboarding example

```json
{
  "profile": {
    "education_level": "undergraduate",
    "degree": "B.Tech",
    "field_of_study": "Engineering",
    "branch": "Computer Science",
    "semester": 6,
    "experience_level": "beginner",
    "primary_goal": "Build strong DSA fundamentals",
    "career_goal": "Software Engineer",
    "interests": ["DSA", "Python", "AI"]
  },
  "preferences": {
    "preferred_language": "English",
    "explanation_style": "step_by_step",
    "daily_study_minutes": 45,
    "budget_preference": "free",
    "content_formats": ["text", "video", "practice"]
  }
}
```

Supported explanation styles: `step_by_step`, `simple_language`, `examples_first`, `visual`, `socratic`.

Supported budget preferences: `free`, `affordable`, `flexible`.

After updating the code, run the new migration:

```powershell
alembic upgrade head
pytest
```

`PATCH /api/v1/profile` currently accepts the same structured profile-and-preferences payload as onboarding; fields may be omitted, but the `profile` and `preferences` objects should be supplied. A future UI integration sprint will connect the onboarding form to these endpoints.


## Sprint 5 — AI learning foundation

The backend now has an AI provider adapter and two authenticated endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/ai/tutor` | Personalized explanation for a learner question |
| POST | `/api/v1/ai/generate` | Draft lessons, quizzes, practice sets or study plans |

Configure the provider in the backend `.env` (never in the frontend):

```env
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=your-provider-key
AI_MODEL=your-chat-model
```

The adapter accepts OpenAI-compatible chat-completions APIs. You can change the base URL and model to a compatible provider. If no key/model is configured, the endpoints return HTTP 503 with a setup message.

Example tutor request:

```json
{"topic":"Binary search","question":"Explain binary search with a simple example"}
```

Example content-generation request:

```json
{"content_type":"practice_set","topic":"Binary search","difficulty":"beginner","number_of_questions":5}
```

Generated course material is returned with `review_required: true`. Do not publish generated programming tasks automatically: run compilation, hidden tests, edge-case and complexity checks plus human review. This sprint does not persist chat history, implement token billing, or provide production-grade rate limiting; those are separate upcoming tasks.

## Production DevOps, AWS EC2 & Azure CI/CD

Complete infrastructure, containerization, Nginx TLS, S3 document storage, backup scripts, and Azure DevOps pipelines live in this repository:

- **Docker & Compose**: [Dockerfile](Dockerfile), [compose.yaml](compose.yaml), [compose.staging.yaml](compose.staging.yaml), [compose.production.yaml](compose.production.yaml)
- **Nginx & Scripts**: [nginx/](nginx), [scripts/deploy.sh](scripts/deploy.sh), [scripts/rollback.sh](scripts/rollback.sh), [scripts/backup-db.sh](scripts/backup-db.sh), [scripts/restore-db.sh](scripts/restore-db.sh), [scripts/health-check.sh](scripts/health-check.sh)
- **Azure Pipelines**: [azure-pipelines.yml](azure-pipelines.yml) + [pipelines/](pipelines)
- **K3s & Migrations**: [k8s/](k8s), [liquibase/](liquibase), [scripts/k3s-deploy.sh](scripts/k3s-deploy.sh), [K3s EC2 Deployment Guide](docs/K3S_EC2_DEPLOYMENT.md), [Liquibase Migrations](docs/LIQUIBASE_MIGRATIONS.md)
- **Operational Docs**: [AWS EC2 Setup](docs/AWS_EC2_SETUP.md), [Azure DevOps CI/CD](docs/AZURE_DEVOPS_CICD.md), [Docker & Nginx Deployment](docs/DOCKER_DEPLOYMENT.md), [Security](docs/SECURITY.md), [Backup & Restore](docs/BACKUP_AND_RESTORE.md), [Environments](docs/ENVIRONMENTS.md), [Cost Estimate (INR)](docs/COST_ESTIMATE.md), [Production Runbook](docs/PRODUCTION_RUNBOOK.md)

