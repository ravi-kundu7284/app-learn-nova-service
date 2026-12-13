--liquibase formatted sql

--changeset learnova:0005-video-studio
CREATE TABLE IF NOT EXISTS ${dbSchema}.video_teacher_profiles (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    slug VARCHAR(120) NOT NULL UNIQUE,
    persona_description TEXT NOT NULL DEFAULT '',
    provider VARCHAR(40) NOT NULL DEFAULT 'heygen',
    external_avatar_id VARCHAR(120) NOT NULL DEFAULT '',
    thumbnail_url VARCHAR(320) NOT NULL DEFAULT '',
    supported_languages JSON NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_teacher_profiles_slug ON ${dbSchema}.video_teacher_profiles (slug);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_voice_profiles (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    language VARCHAR(30) NOT NULL,
    provider VARCHAR(40) NOT NULL DEFAULT 'azure_speech',
    external_voice_id VARCHAR(120) NOT NULL,
    locale VARCHAR(30) NOT NULL DEFAULT 'en-IN',
    speaking_rate VARCHAR(20) NOT NULL DEFAULT '1.0',
    pitch VARCHAR(20) NOT NULL DEFAULT '0%',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_voice_profiles_language ON ${dbSchema}.video_voice_profiles (language);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_projects (
    id VARCHAR(36) PRIMARY KEY,
    lesson_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    track_id VARCHAR(36) REFERENCES ${dbSchema}.tracks(id) ON DELETE SET NULL,
    module_id VARCHAR(36) REFERENCES ${dbSchema}.modules(id) ON DELETE SET NULL,
    created_by VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    branch VARCHAR(100) NOT NULL,
    topic VARCHAR(200) NOT NULL,
    target_duration_minutes INTEGER NOT NULL DEFAULT 15,
    target_languages JSON NOT NULL,
    teacher_profile_id VARCHAR(36) REFERENCES ${dbSchema}.video_teacher_profiles(id) ON DELETE SET NULL,
    voice_profile_id VARCHAR(36) REFERENCES ${dbSchema}.video_voice_profiles(id) ON DELETE SET NULL,
    production_plan_json JSON NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    current_version INTEGER NOT NULL DEFAULT 1,
    estimated_cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0,
    actual_cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_projects_lesson_id ON ${dbSchema}.video_projects (lesson_id);
CREATE INDEX IF NOT EXISTS ix_video_projects_status ON ${dbSchema}.video_projects (status);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_scripts (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    sections_json JSON NOT NULL,
    full_narration_text TEXT NOT NULL DEFAULT '',
    word_count INTEGER NOT NULL DEFAULT 0,
    estimated_duration_seconds INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'draft',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_scripts_project_id ON ${dbSchema}.video_scripts (project_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_language_versions (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    script_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_scripts(id) ON DELETE CASCADE,
    language VARCHAR(30) NOT NULL,
    sections_json JSON NOT NULL,
    translated_narration_text TEXT NOT NULL DEFAULT '',
    subtitle_srt TEXT NOT NULL DEFAULT '',
    subtitle_vtt TEXT NOT NULL DEFAULT '',
    approval_status VARCHAR(24) NOT NULL DEFAULT 'draft',
    approved_by VARCHAR(36) REFERENCES ${dbSchema}.users(id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_video_lang_script UNIQUE (project_id, script_id, language)
);
CREATE INDEX IF NOT EXISTS ix_video_language_versions_project_id ON ${dbSchema}.video_language_versions (project_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_assets (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    language VARCHAR(30),
    asset_type VARCHAR(40) NOT NULL,
    title VARCHAR(180) NOT NULL,
    section_key VARCHAR(60) NOT NULL DEFAULT '',
    s3_key VARCHAR(320) NOT NULL DEFAULT '',
    local_path VARCHAR(320) NOT NULL DEFAULT '',
    duration_seconds DOUBLE PRECISION NOT NULL DEFAULT 0,
    metadata_json JSON NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_assets_project_id ON ${dbSchema}.video_assets (project_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_generation_jobs (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    job_type VARCHAR(40) NOT NULL,
    language VARCHAR(30),
    status VARCHAR(24) NOT NULL DEFAULT 'queued',
    progress_pct INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 2,
    payload_json JSON NOT NULL,
    result_json JSON NOT NULL,
    logs_text TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_generation_jobs_project_id ON ${dbSchema}.video_generation_jobs (project_id);
CREATE INDEX IF NOT EXISTS ix_video_generation_jobs_status ON ${dbSchema}.video_generation_jobs (status);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_outputs (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    lesson_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    language VARCHAR(30) NOT NULL,
    resolution VARCHAR(20) NOT NULL DEFAULT '1080p',
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    video_s3_key VARCHAR(320) NOT NULL DEFAULT '',
    thumbnail_s3_key VARCHAR(320) NOT NULL DEFAULT '',
    subtitle_vtt_s3_key VARCHAR(320) NOT NULL DEFAULT '',
    chapters_json JSON NOT NULL,
    qc_report_json JSON NOT NULL,
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_video_outputs_project_id ON ${dbSchema}.video_outputs (project_id);
CREATE INDEX IF NOT EXISTS ix_video_outputs_lesson_id ON ${dbSchema}.video_outputs (lesson_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_reviews (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.video_projects(id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    reviewer_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    decision VARCHAR(24) NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    qc_checks_json JSON NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_provider_usage (
    id VARCHAR(36) PRIMARY KEY,
    project_id VARCHAR(36) REFERENCES ${dbSchema}.video_projects(id) ON DELETE SET NULL,
    job_id VARCHAR(36) REFERENCES ${dbSchema}.video_generation_jobs(id) ON DELETE SET NULL,
    provider VARCHAR(40) NOT NULL,
    operation VARCHAR(60) NOT NULL,
    units_consumed DOUBLE PRECISION NOT NULL DEFAULT 0,
    unit_type VARCHAR(30) NOT NULL DEFAULT 'characters',
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0,
    metadata_json JSON NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.video_learner_playbacks (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    lesson_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    language VARCHAR(30) NOT NULL DEFAULT 'English',
    last_position_seconds INTEGER NOT NULL DEFAULT 0,
    completed BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_video_playback_user_lesson UNIQUE (user_id, lesson_id)
);
--rollback DROP TABLE IF EXISTS ${dbSchema}.video_learner_playbacks, ${dbSchema}.video_provider_usage, ${dbSchema}.video_reviews, ${dbSchema}.video_outputs, ${dbSchema}.video_generation_jobs, ${dbSchema}.video_assets, ${dbSchema}.video_language_versions, ${dbSchema}.video_scripts, ${dbSchema}.video_projects, ${dbSchema}.video_voice_profiles, ${dbSchema}.video_teacher_profiles;
