--liquibase formatted sql

--changeset learnova:0002-learner-profiles
CREATE TABLE IF NOT EXISTS ${dbSchema}.learner_profiles (
    user_id VARCHAR(36) PRIMARY KEY REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    education_level VARCHAR(40),
    degree VARCHAR(100),
    field_of_study VARCHAR(100),
    branch VARCHAR(100),
    semester INTEGER,
    institution VARCHAR(180),
    experience_level VARCHAR(40),
    primary_goal VARCHAR(180),
    career_goal VARCHAR(180),
    interests JSON NOT NULL DEFAULT '[]'::json,
    onboarding_completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.learning_preferences (
    user_id VARCHAR(36) PRIMARY KEY REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    preferred_language VARCHAR(30) NOT NULL DEFAULT 'English',
    explanation_style VARCHAR(40) NOT NULL DEFAULT 'step_by_step',
    daily_study_minutes INTEGER NOT NULL DEFAULT 30,
    budget_preference VARCHAR(30) NOT NULL DEFAULT 'free',
    content_formats JSON NOT NULL DEFAULT '["text", "video", "practice"]'::json,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
--rollback DROP TABLE IF EXISTS ${dbSchema}.learning_preferences; DROP TABLE IF EXISTS ${dbSchema}.learner_profiles;
