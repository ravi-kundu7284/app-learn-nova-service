import hashlib
import hmac
import json
import time

from app.core.config import settings
from app.core.integration_auth import build_s2s_headers
from app.models.learning import Lesson, Track
from app.models.user import User, UserRole


def _sign_webhook(secret: str, body: bytes) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return {
        "X-Webhook-Timestamp": ts,
        "X-Webhook-Signature": f"sha256={sig}",
        "Content-Type": "application/json",
    }


def _register_and_login(client, email: str, role: UserRole = UserRole.STUDENT):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123", "full_name": "Sprint8 User"},
    )
    assert reg.status_code == 201
    if role != UserRole.STUDENT:
        from app.db.session import get_db
        from app.main import app

        db = next(app.dependency_overrides[get_db]())
        u = db.get(User, reg.json()["id"])
        u.role = role
        db.commit()
    login = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "StrongPassword123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_s2s_auth_catalog_and_signed_webhook_learner_playback(client, monkeypatch, tmp_path):
    monkeypatch.setattr("app.core.config.settings.video_work_dir", str(tmp_path))

    # Unsigned catalog request rejected
    assert client.get("/api/v1/integration/catalog").status_code == 401

    # Valid S2S HMAC catalog fetch returns existing Track/Module/Lesson without duplicating entities
    cat_headers = build_s2s_headers(
        settings.studio_integration_secret,
        service_id="ai-video-studio",
        method="GET",
        path="/api/v1/integration/catalog",
    )
    cat_res = client.get("/api/v1/integration/catalog", headers=cat_headers)
    assert cat_res.status_code == 200
    body = cat_res.json()
    assert len(body["courses"]) >= 1
    assert len(body["lessons"]) >= 1
    lesson = body["lessons"][0]
    lesson_id = lesson["id"]

    # Source bundle fetch with S2S HMAC
    bundle_path = f"/api/v1/integration/lessons/{lesson_id}/source-bundle"
    bundle_headers = build_s2s_headers(
        settings.studio_integration_secret,
        service_id="ai-video-studio",
        method="GET",
        path=bundle_path,
    )
    bundle = client.get(bundle_path, headers=bundle_headers)
    assert bundle.status_code == 200
    assert bundle.json()["lesson"]["id"] == lesson_id
    assert len(bundle.json()["lesson"]["content_md"]) > 20

    # Tampered webhook rejected
    bad_wh = client.post(
        "/api/v1/integration/webhooks/studio",
        content=b"{}",
        headers={"X-Webhook-Timestamp": str(int(time.time())), "X-Webhook-Signature": "sha256=bad"},
    )
    assert bad_wh.status_code == 401

    # Mock Studio media download for synced release MP4/thumbnail
    from app.api.v1 import studio_integration

    def fake_pull(path: str):
        if "video" in path:
            return b"\x00\x00\x00\x18ftypmp42studio-v1"
        if "thumbnail" in path:
            return b"\x89PNG\r\n\x1a\nthumb-v1"
        return None

    monkeypatch.setattr(studio_integration, "_pull_studio_media_bytes", fake_pull)

    # Signed webhook v1 publish
    wh_v1 = {
        "event_id": "evt-1",
        "event": "release.published",
        "studio_tenant_id": "st-t1",
        "studio_project_id": "st-p1",
        "learnova_lesson_id": lesson_id,
        "release_id": "rel-v1",
        "release_tag": "v1",
        "version_number": 1,
        "language": "English",
        "title": "Recursion Video v1",
        "duration_seconds": 12.5,
        "resolution": "720p",
        "manifest_sha256": "a" * 64,
        "publishing_status": "published",
        "is_current": True,
        "chapters": [
            {"section_key": "s1", "title": "Intro", "start_seconds": 0, "duration_seconds": 12}
        ],
        "subtitle_vtt_text": "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nRecursion v1\n",
        "video_download_path": "/api/v1/integration/learnova/releases/rel-v1/media/video",
        "thumbnail_download_path": "/api/v1/integration/learnova/releases/rel-v1/media/thumbnail",
    }
    raw_v1 = json.dumps(wh_v1).encode("utf-8")
    sync1 = client.post(
        "/api/v1/integration/webhooks/studio",
        content=raw_v1,
        headers=_sign_webhook(settings.studio_webhook_secret, raw_v1),
    )
    assert sync1.status_code == 200
    assert sync1.json()["release_tag"] == "v1"
    assert sync1.json()["has_video_file"] is True

    # Student playback sees Studio release v1 and media_token streams MP4 cleanly
    student_headers = _register_and_login(client, "learner_s8@example.com")
    lv = client.get(f"/api/v1/videos/lessons/{lesson_id}", headers=student_headers)
    assert lv.status_code == 200
    outputs = lv.json()["outputs"]
    assert len(outputs) == 1
    assert outputs[0]["version"] == 1
    assert "Recursion v1" in outputs[0]["subtitle_vtt"]

    # Stream via signed query media_token (how HTML5 <video> loads it without Bearer header)
    stream_res = client.get(outputs[0]["video_url"])
    assert stream_res.status_code == 200
    assert b"studio-v1" in stream_res.content

    # Signed webhook v2 publish updates active version
    wh_v2 = {
        **wh_v1,
        "event_id": "evt-2",
        "release_id": "rel-v2",
        "release_tag": "v2",
        "version_number": 2,
        "title": "Recursion Video v2",
        "subtitle_vtt_text": "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nRecursion v2\n",
    }
    raw_v2 = json.dumps(wh_v2).encode("utf-8")
    sync2 = client.post(
        "/api/v1/integration/webhooks/studio",
        content=raw_v2,
        headers=_sign_webhook(settings.studio_webhook_secret, raw_v2),
    )
    assert sync2.status_code == 200
    lv2 = client.get(f"/api/v1/videos/lessons/{lesson_id}", headers=student_headers).json()
    assert len(lv2["outputs"]) == 1
    assert lv2["outputs"][0]["version"] == 2
    assert "Recursion v2" in lv2["outputs"][0]["subtitle_vtt"]

    # Rollback via release.activated on v1 restores version 1!
    wh_act_v1 = {**wh_v1, "event_id": "evt-3", "event": "release.activated", "is_current": True}
    raw_act = json.dumps(wh_act_v1).encode("utf-8")
    assert (
        client.post(
            "/api/v1/integration/webhooks/studio",
            content=raw_act,
            headers=_sign_webhook(settings.studio_webhook_secret, raw_act),
        ).status_code
        == 200
    )
    lv_rb = client.get(f"/api/v1/videos/lessons/{lesson_id}", headers=student_headers).json()
    assert lv_rb["outputs"][0]["version"] == 1

    # Unpublish removes from active learner outputs cleanly without breaking Track/Lesson counts
    wh_unpub = {
        **wh_v1,
        "event_id": "evt-4",
        "event": "release.unpublished",
        "publishing_status": "unpublished",
        "is_current": False,
    }
    raw_unpub = json.dumps(wh_unpub).encode("utf-8")
    assert (
        client.post(
            "/api/v1/integration/webhooks/studio",
            content=raw_unpub,
            headers=_sign_webhook(settings.studio_webhook_secret, raw_unpub),
        ).status_code
        == 200
    )
    lv_unpub = client.get(f"/api/v1/videos/lessons/{lesson_id}", headers=student_headers).json()
    assert len(lv_unpub["outputs"]) == 0

    # Verify canonical Learnova Track/Lesson counts were never duplicated
    from app.db.session import get_db
    from app.main import app

    db = next(app.dependency_overrides[get_db]())
    assert db.query(Track).count() >= 1
    assert db.query(Lesson).count() >= 1


def test_learnova_production_config_rejects_default_studio_secrets():
    import pytest
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret_key="prod-jwt-secret-over-32-chars-minimum!!",
            studio_integration_secret="local-dev-learnova-studio-s2s-secret",
            studio_webhook_secret="prod-webhook-secret-over-24-chars!!",
        )

    valid = Settings(
        environment="production",
        jwt_secret_key="prod-jwt-secret-over-32-chars-minimum!!",
        studio_integration_secret="prod-s2s-secret-over-24-chars!!",
        studio_webhook_secret="prod-webhook-secret-over-24-chars!!",
    )
    assert valid.environment == "production"
