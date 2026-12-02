# Environment Matrix & Vercel Frontend Integration

| Dimension | Development | Staging | Production |
|---|---|---|---|
| API Domain | `http://127.0.0.1:8000` | `https://staging-api.learnova.in` | `https://api.learnova.in` |
| Compose File | `compose.yaml` | `compose.staging.yaml` | `compose.production.yaml` |
| Env Template | `.env.development.example` | `.env.staging.example` | `.env.production.example` |
| FastAPI Host Port | `127.0.0.1:8000` | `127.0.0.1:8001` | `127.0.0.1:8000` |
| Database | `learnova_dev` | `learnova_staging` | `learnova_prod` |
| S3 Prefix / Bucket | `dev/documents` | `learnova-staging-private` (`staging/documents`) | `learnova-prod-private` (`prod/documents`) |
| Vercel Frontend | `http://localhost:3000` | Vercel Preview (`https://staging.learnova.in`) | Vercel Production (`https://learnova.in`) |

## Vercel Frontend Environment Variables
Configure in **Vercel Project Settings → Environment Variables** (never expose backend secrets in `NEXT_PUBLIC_*`):
- **Production**:
  `NEXT_PUBLIC_API_BASE_URL=https://api.learnova.in/api/v1`
- **Preview (Staging)**:
  `NEXT_PUBLIC_API_BASE_URL=https://staging-api.learnova.in/api/v1`

Ensure `CORS_ORIGINS` in `.env.staging` and `.env.production` lists the exact Vercel origins without wildcards (`*`).
