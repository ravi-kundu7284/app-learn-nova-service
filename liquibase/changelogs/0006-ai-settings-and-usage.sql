--liquibase formatted sql

--changeset learnova:0006-ai-settings-and-usage
CREATE TABLE IF NOT EXISTS ${dbSchema}.ai_provider_settings (
    id VARCHAR(36) PRIMARY KEY,
    provider VARCHAR(40) NOT NULL DEFAULT 'openai',
    base_url VARCHAR(320) NOT NULL DEFAULT 'https://api.openai.com/v1',
    model VARCHAR(120) NOT NULL DEFAULT 'gpt-4o-mini',
    encrypted_api_key TEXT NOT NULL DEFAULT '',
    api_key_last4 VARCHAR(16) NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by VARCHAR(36) REFERENCES ${dbSchema}.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.ai_usage_logs (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    operation VARCHAR(40) NOT NULL,
    provider VARCHAR(40) NOT NULL DEFAULT 'openai',
    model VARCHAR(120) NOT NULL DEFAULT '',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    estimated_cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0,
    is_estimated_tokens BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ai_usage_logs_user_id ON ${dbSchema}.ai_usage_logs (user_id);
CREATE INDEX IF NOT EXISTS ix_ai_usage_logs_operation ON ${dbSchema}.ai_usage_logs (operation);
CREATE INDEX IF NOT EXISTS ix_ai_usage_logs_created_at ON ${dbSchema}.ai_usage_logs (created_at);
--rollback DROP TABLE IF EXISTS ${dbSchema}.ai_usage_logs, ${dbSchema}.ai_provider_settings;
