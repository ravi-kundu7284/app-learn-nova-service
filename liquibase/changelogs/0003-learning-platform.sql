--liquibase formatted sql

--changeset learnova:0003-learning-platform
CREATE TABLE IF NOT EXISTS ${dbSchema}.learner_subscriptions (
    user_id VARCHAR(36) PRIMARY KEY REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    plan VARCHAR(30) NOT NULL DEFAULT 'free',
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    scholarship_note VARCHAR(240),
    valid_until TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.ai_conversations (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    title VARCHAR(160) NOT NULL,
    context_type VARCHAR(30) NOT NULL DEFAULT 'general',
    context_id VARCHAR(80),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ai_conversations_user_id ON ${dbSchema}.ai_conversations (user_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.ai_messages (
    id VARCHAR(36) PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.ai_conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    teaching_style VARCHAR(40),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ai_messages_conversation_id ON ${dbSchema}.ai_messages (conversation_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.ai_daily_usage (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    usage_date DATE NOT NULL,
    tutor_turns INTEGER NOT NULL DEFAULT 0,
    generations_count INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_ai_daily_usage_user_date UNIQUE (user_id, usage_date)
);
CREATE INDEX IF NOT EXISTS ix_ai_daily_usage_user_id ON ${dbSchema}.ai_daily_usage (user_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.tracks (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(120) NOT NULL UNIQUE,
    title VARCHAR(160) NOT NULL,
    branch VARCHAR(100) NOT NULL,
    category VARCHAR(80) NOT NULL,
    level VARCHAR(30) NOT NULL DEFAULT 'beginner',
    access_tier VARCHAR(20) NOT NULL DEFAULT 'free',
    estimated_hours INTEGER NOT NULL DEFAULT 6,
    icon VARCHAR(16) NOT NULL DEFAULT '⌘',
    color VARCHAR(24) NOT NULL DEFAULT 'blue',
    description TEXT NOT NULL,
    outcome VARCHAR(240) NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_tracks_slug ON ${dbSchema}.tracks (slug);
CREATE INDEX IF NOT EXISTS ix_tracks_branch ON ${dbSchema}.tracks (branch);

CREATE TABLE IF NOT EXISTS ${dbSchema}.modules (
    id VARCHAR(36) PRIMARY KEY,
    track_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.tracks(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL DEFAULT 1,
    title VARCHAR(160) NOT NULL,
    summary TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_modules_track_id ON ${dbSchema}.modules (track_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.lessons (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(120) NOT NULL UNIQUE,
    module_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.modules(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL DEFAULT 1,
    lesson_type VARCHAR(30) NOT NULL DEFAULT 'byte_build',
    title VARCHAR(160) NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    content_md TEXT NOT NULL,
    tasks_json JSON NOT NULL,
    starter_code TEXT NOT NULL DEFAULT '',
    estimated_minutes INTEGER NOT NULL DEFAULT 15
);
CREATE INDEX IF NOT EXISTS ix_lessons_slug ON ${dbSchema}.lessons (slug);
CREATE INDEX IF NOT EXISTS ix_lessons_module_id ON ${dbSchema}.lessons (module_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.lesson_progress (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    lesson_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    status VARCHAR(24) NOT NULL DEFAULT 'started',
    completed_tasks_json JSON NOT NULL,
    submission_notes TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_lesson_progress_user_lesson UNIQUE (user_id, lesson_id)
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.dsa_problems (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(120) NOT NULL UNIQUE,
    title VARCHAR(160) NOT NULL,
    pattern VARCHAR(80) NOT NULL,
    difficulty VARCHAR(20) NOT NULL DEFAULT 'medium',
    trend_score INTEGER NOT NULL DEFAULT 80,
    trend_tags JSON NOT NULL,
    branch_tags JSON NOT NULL,
    statement_md TEXT NOT NULL,
    constraints_md TEXT NOT NULL DEFAULT '',
    examples_json JSON NOT NULL,
    edge_cases_json JSON NOT NULL,
    hints_json JSON NOT NULL,
    function_name VARCHAR(80) NOT NULL DEFAULT 'solve',
    starter_code_json JSON NOT NULL,
    reference_solution TEXT NOT NULL DEFAULT '',
    public_tests_json JSON NOT NULL,
    hidden_tests_json JSON NOT NULL,
    expected_time_complexity VARCHAR(80) NOT NULL DEFAULT 'O(n)',
    expected_space_complexity VARCHAR(80) NOT NULL DEFAULT 'O(1)',
    source VARCHAR(30) NOT NULL DEFAULT 'curated',
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_dsa_problems_slug ON ${dbSchema}.dsa_problems (slug);
CREATE INDEX IF NOT EXISTS ix_dsa_problems_pattern ON ${dbSchema}.dsa_problems (pattern);

CREATE TABLE IF NOT EXISTS ${dbSchema}.dsa_submissions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    problem_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.dsa_problems(id) ON DELETE CASCADE,
    language VARCHAR(24) NOT NULL DEFAULT 'python',
    code TEXT NOT NULL,
    verdict VARCHAR(30) NOT NULL,
    passed_tests INTEGER NOT NULL DEFAULT 0,
    total_tests INTEGER NOT NULL DEFAULT 0,
    runtime_ms INTEGER NOT NULL DEFAULT 0,
    feedback TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.user_roadmaps (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    title VARCHAR(180) NOT NULL,
    branch VARCHAR(100) NOT NULL,
    target_role VARCHAR(160) NOT NULL,
    daily_minutes INTEGER NOT NULL DEFAULT 45,
    estimated_weeks INTEGER NOT NULL DEFAULT 8,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.roadmap_milestones (
    id VARCHAR(36) PRIMARY KEY,
    roadmap_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.user_roadmaps(id) ON DELETE CASCADE,
    order_index INTEGER NOT NULL DEFAULT 1,
    title VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    track_slug VARCHAR(120),
    lesson_slug VARCHAR(120),
    status VARCHAR(24) NOT NULL DEFAULT 'locked',
    progress_pct INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.skill_mastery (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    skill_name VARCHAR(100) NOT NULL,
    branch VARCHAR(100) NOT NULL DEFAULT 'General',
    mastery_pct INTEGER NOT NULL DEFAULT 25,
    weak_flag BOOLEAN NOT NULL DEFAULT FALSE,
    last_practiced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_skill_mastery_user_skill UNIQUE (user_id, skill_name)
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.study_activity_logs (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    activity_date DATE NOT NULL,
    minutes_spent INTEGER NOT NULL DEFAULT 10,
    source VARCHAR(30) NOT NULL DEFAULT 'lesson',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ${dbSchema}.content_drafts (
    id VARCHAR(36) PRIMARY KEY,
    created_by VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.users(id) ON DELETE CASCADE,
    content_type VARCHAR(30) NOT NULL,
    branch VARCHAR(100) NOT NULL DEFAULT 'Computer Science',
    topic VARCHAR(160) NOT NULL,
    difficulty VARCHAR(24) NOT NULL DEFAULT 'medium',
    payload_json JSON NOT NULL,
    validation_status VARCHAR(24) NOT NULL DEFAULT 'pending',
    validation_log TEXT NOT NULL DEFAULT '',
    review_status VARCHAR(24) NOT NULL DEFAULT 'needs_review',
    reviewed_by VARCHAR(36),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
--rollback DROP TABLE IF EXISTS ${dbSchema}.content_drafts, ${dbSchema}.study_activity_logs, ${dbSchema}.skill_mastery, ${dbSchema}.roadmap_milestones, ${dbSchema}.user_roadmaps, ${dbSchema}.dsa_submissions, ${dbSchema}.dsa_problems, ${dbSchema}.lesson_progress, ${dbSchema}.lessons, ${dbSchema}.modules, ${dbSchema}.tracks, ${dbSchema}.ai_daily_usage, ${dbSchema}.ai_messages, ${dbSchema}.ai_conversations, ${dbSchema}.learner_subscriptions;
