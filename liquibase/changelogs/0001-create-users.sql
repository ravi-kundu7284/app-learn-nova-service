--liquibase formatted sql

--changeset learnova:0001-create-users-types splitStatements:false
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_type t
        JOIN pg_namespace n ON n.oid = t.typnamespace
        WHERE t.typname = 'userrole' AND n.nspname = '${dbSchema}'
    ) THEN
        CREATE TYPE ${dbSchema}.userrole AS ENUM ('STUDENT', 'INSTRUCTOR', 'ADMIN');
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM pg_type t
        JOIN pg_namespace n ON n.oid = t.typnamespace
        WHERE t.typname = 'userstatus' AND n.nspname = '${dbSchema}'
    ) THEN
        CREATE TYPE ${dbSchema}.userstatus AS ENUM ('ACTIVE', 'DISABLED');
    END IF;
END
$$;
--rollback DROP TYPE IF EXISTS ${dbSchema}.userstatus; DROP TYPE IF EXISTS ${dbSchema}.userrole;

--changeset learnova:0001-create-users-table
CREATE TABLE IF NOT EXISTS ${dbSchema}.users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(320) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ${dbSchema}.userrole NOT NULL DEFAULT 'STUDENT',
    status ${dbSchema}.userstatus NOT NULL DEFAULT 'ACTIVE',
    is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON ${dbSchema}.users (email);
--rollback DROP INDEX IF EXISTS ${dbSchema}.ix_users_email; DROP TABLE IF EXISTS ${dbSchema}.users;
