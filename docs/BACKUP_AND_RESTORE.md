# Backup, Restore & Safe Migration Guide

## 1. Recovery Objectives
- **RPO (Recovery Point Objective)**: **24 hours** (daily automated S3 backups; upgradeable to 6-hour cron).
- **RTO (Recovery Time Objective)**: **30–45 minutes** (single command restore into verification or recovery PostgreSQL DB).

## 2. Automated Daily S3 Backups (Ubuntu Cron)
Add via `crontab -e` on the `deploy` user (runs daily at 02:30 IST / 21:00 UTC):
```cron
30 2 * * * cd /opt/learnova/app-learn-nova-service && ./scripts/backup-db.sh production >> /var/log/learnova-backup.log 2>&1
0 3 * * * cd /opt/learnova/app-learn-nova-service && ./scripts/backup-db.sh staging >> /var/log/learnova-backup-staging.log 2>&1
```
- `scripts/backup-db.sh` runs `pg_dump`, tests archive integrity (`gzip -t`), uploads with `--sse AES256` to `s3://<bucket>/backups/<env>/`, verifies object presence via `aws s3api head-object`, and optionally publishes failure alerts to SNS (`BACKUP_ALERT_SNS_ARN`).
- Configure an **S3 Lifecycle Rule** on prefix `backups/` to expire backups after **30 days**.
- Configure **AWS Data Lifecycle Manager (DLM)** on the EC2 EBS volume for **weekly snapshots** (retain 4 snapshots).

## 3. Monthly Restore Verification Test (Non-Destructive)
```bash
# List recent backups
aws s3 ls s3://learnova-prod-private/backups/production/

# Restore into a separate verification DB (never overwrites live production DB)
./scripts/restore-db.sh production backups/production/learnova_prod_20261202T023000Z.sql.gz learnova_restore_verify

# Verify row counts on verification DB
docker compose -f compose.production.yaml --env-file .env.production exec -T db-prod \
  psql -U learnova_prod_app -d learnova_restore_verify -c "SELECT count(*) FROM users;"
```

## 4. Safe Alembic Migrations & Rollback
- **Never** run `alembic downgrade` blindly or drop columns/tables in the same release as code changes.
- Always use expand-and-contract migrations (add nullable columns first, backfill, drop only in a later release).
- `scripts/deploy.sh` runs `alembic upgrade head` **before** restarting the API container; if health checks fail, `scripts/rollback.sh` reverts to the previous immutable Docker image tag.
