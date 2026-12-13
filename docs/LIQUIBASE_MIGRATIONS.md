# Liquibase Database Migrations Guide

Learnova includes **Liquibase** formatted SQL changelogs (`0000` → `0005`) in [liquibase/db.changelog-master.yaml](../liquibase/db.changelog-master.yaml).

- `0000-create-schema.sql` creates the target PostgreSQL schema (`CREATE SCHEMA IF NOT EXISTS ${dbSchema}`, defaulting to `learnova` and configurable via `parameter.dbSchema`).
- `0001` through `0005` create all enum types, tables, indexes, and foreign keys inside `${dbSchema}`.
- Liquibase tracks applied changesets in `databasechangelog` and locking in `databasechangeloglock` under `liquibaseSchemaName` (e.g., `dev` locally or `public`).
- The FastAPI backend sets `search_path=${DB_SCHEMA},public` (matching `DB_SCHEMA` in `.env`) on PostgreSQL connections.

## 1. Local PostgreSQL Configuration
- **URL**: `jdbc:postgresql://localhost:5433/learnNovaDB` (or port `5432` depending on your PostgreSQL installation)
- **Schema**: `dev` (configured via `liquibaseSchemaName: dev` and `parameter.dbSchema: dev`)
- **Username**: `postgres`
- **Password**: `admin@12` *(configured in gitignored `liquibase/liquibase.properties` and `.env`; note `@` is URL-encoded as `%40` in SQLAlchemy `DATABASE_URL`)*

Create the local database once if it does not exist:
```powershell
# Windows PowerShell (PostgreSQL 16/17 psql)
$env:PGPASSWORD="admin@12"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h localhost -c "CREATE DATABASE learnova;"
```

## 2. Running Liquibase
### Windows PowerShell
```powershell
# Install Liquibase CLI once (Java is already present)
winget install Liquibase.Liquibase

# Validate, check status, and apply migrations
./scripts/liquibase.ps1 validate
./scripts/liquibase.ps1 status
./scripts/liquibase.ps1 update
```

### Ubuntu / CI
```bash
./scripts/liquibase.sh validate
./scripts/liquibase.sh status
./scripts/liquibase.sh update

# Roll back last changeset if needed
./scripts/liquibase.sh rollback-count 1
```
