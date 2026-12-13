--liquibase formatted sql

--changeset learnova:0004-documents
CREATE TABLE IF NOT EXISTS ${dbSchema}.document_assets (
    id VARCHAR(36) PRIMARY KEY,
    owner_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    title VARCHAR(180) NOT NULL,
    category VARCHAR(40) NOT NULL DEFAULT 'learner_doc',
    s3_key VARCHAR(320) NOT NULL UNIQUE,
    content_type VARCHAR(120) NOT NULL,
    size_bytes INTEGER NOT NULL,
    is_public_course_resource BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_document_assets_owner_id ON ${dbSchema}.document_assets (owner_id);
--rollback DROP INDEX IF EXISTS ${dbSchema}.ix_document_assets_owner_id; DROP TABLE IF EXISTS ${dbSchema}.document_assets;
