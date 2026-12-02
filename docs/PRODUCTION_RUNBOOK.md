# Production Runbook & Launch Checklist

## 1. Routine Deployment & Rollback
```bash
# Deploy immutable commit SHA tag
./scripts/deploy.sh production 123456789012.dkr.ecr.ap-south-1.amazonaws.com/learnova-api:<commit-sha>

# Manual rollback to previous deployed image
./scripts/rollback.sh production

# Manual health & DB readiness check
./scripts/health-check.sh production https://api.learnova.in
```

## 2. Troubleshooting
- **502 Bad Gateway from Nginx**: Check `docker compose -f compose.production.yaml ps` and `docker logs learnova-api-prod --tail 100`. Verify `127.0.0.1:8000` is listening.
- **503 on `/api/v1/health/ready`**: PostgreSQL container is down or `DATABASE_URL` mismatch. Check `docker logs learnova-postgres-prod --tail 50`.
- **503 on `/api/v1/ai/*`**: Verify `AI_API_KEY` and `AI_MODEL` in `.env.production`.
- **TLS / Certbot errors**: Run `sudo certbot certificates` and `sudo nginx -t`.
- **Disk full**: Run `docker image prune -f` (keeps active containers/volumes untouched; **never** run `docker volume prune`).

## 3. Production Launch Checklist
- [ ] EC2 (`t4g.small` or `t3.small`) provisioned in `ap-south-1` with IAM Role `LearnovaEC2Role`
- [ ] Security Group restricts SSH (`22`) to admin/CI IP; ports `5432`, `8000`, `8001` are NOT public
- [ ] Private S3 buckets (`learnova-prod-private`, `learnova-staging-private`) have Block Public Access + 30-day `backups/` lifecycle
- [ ] `.env.production` & `.env.staging` created with strong unique `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, and `CORS_ORIGINS`
- [ ] DNS A records (`api.learnova.in`, `staging-api.learnova.in`) point to EC2 Elastic IP and Certbot TLS certs issued
- [ ] Daily backup cron (`backup-db.sh`) scheduled and one restore test verified (`restore-db.sh`)
- [ ] Azure DevOps `learnova-production` environment configured with manual approval gate
- [ ] Vercel `NEXT_PUBLIC_API_BASE_URL` configured for Production and Preview environments
