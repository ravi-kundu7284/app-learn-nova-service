--liquibase formatted sql

--changeset learnova:0007-studio-integration
CREATE TABLE IF NOT EXISTS ${dbSchema}.studio_lesson_links (
    id VARCHAR(36) PRIMARY KEY,
    lesson_id VARCHAR(36) NOT NULL UNIQUE REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    track_id VARCHAR(36) REFERENCES ${dbSchema}.tracks(id) ON DELETE SET NULL,
    module_id VARCHAR(36) REFERENCES ${dbSchema}.modules(id) ON DELETE SET NULL,
    studio_tenant_id VARCHAR(36) NOT NULL DEFAULT '',
    studio_project_id VARCHAR(36) NOT NULL,
    studio_project_title VARCHAR(200) NOT NULL DEFAULT '',
    active_release_id VARCHAR(64) NOT NULL DEFAULT '',
    active_release_tag VARCHAR(32) NOT NULL DEFAULT '',
    sync_status VARCHAR(30) NOT NULL DEFAULT 'linked',
    last_synced_at TIMESTAMPTZ,
    created_by VARCHAR(36) REFERENCES ${dbSchema}.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_studio_lesson_links_lesson_id ON ${dbSchema}.studio_lesson_links (lesson_id);
CREATE INDEX IF NOT EXISTS ix_studio_lesson_links_track_id ON ${dbSchema}.studio_lesson_links (track_id);
CREATE INDEX IF NOT EXISTS ix_studio_lesson_links_module_id ON ${dbSchema}.studio_lesson_links (module_id);
CREATE INDEX IF NOT EXISTS ix_studio_lesson_links_studio_project_id ON ${dbSchema}.studio_lesson_links (studio_project_id);

CREATE TABLE IF NOT EXISTS ${dbSchema}.studio_synced_releases (
    id VARCHAR(36) PRIMARY KEY,
    link_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.studio_lesson_links(id) ON DELETE CASCADE,
    lesson_id VARCHAR(36) NOT NULL REFERENCES ${dbSchema}.lessons(id) ON DELETE CASCADE,
    studio_release_id VARCHAR(64) NOT NULL UNIQUE,
    version_number INTEGER NOT NULL DEFAULT 1,
    release_tag VARCHAR(32) NOT NULL DEFAULT 'v1',
    language VARCHAR(30) NOT NULL DEFAULT 'English',
    title VARCHAR(200) NOT NULL DEFAULT '',
    resolution VARCHAR(20) NOT NULL DEFAULT '720p',
    duration_seconds DOUBLE PRECISION NOT NULL DEFAULT 0,
    video_s3_key VARCHAR(320) NOT NULL DEFAULT '',
    thumbnail_s3_key VARCHAR(320) NOT NULL DEFAULT '',
    subtitle_vtt TEXT NOT NULL DEFAULT '',
    chapters_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    manifest_sha256 VARCHAR(64) NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    published_at TIMESTAMPTZ,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_studio_synced_releases_link_id ON ${dbSchema}.studio_synced_releases (link_id);
CREATE INDEX IF NOT EXISTS ix_studio_synced_releases_lesson_id ON ${dbSchema}.studio_synced_releases (lesson_id);
CREATE INDEX IF NOT EXISTS ix_studio_synced_releases_is_published ON ${dbSchema}.studio_synced_releases (is_published);
CREATE INDEX IF NOT EXISTS ix_studio_synced_releases_is_current ON ${dbSchema}.studio_synced_releases (is_current);
--rollback DROP TABLE IF EXISTS ${dbSchema}.studio_synced_releases, ${dbSchema}.studio_lesson_links;
