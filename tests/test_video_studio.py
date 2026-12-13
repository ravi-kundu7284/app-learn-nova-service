import json
from pathlib import Path

from app.models.user import User, UserRole
from app.models.video import VideoOutput, VideoProject, VideoProviderUsage


def _register_and_login(client, email: str, full_name: str = "User"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123", "full_name": full_name},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, reg.json()["id"]


def _promote_admin(user_id: str):
    from app.db.session import get_db
    from app.main import app

    db = next(app.dependency_overrides[get_db]())
    user = db.get(User, user_id)
    user.role = UserRole.ADMIN
    db.commit()
    return db


def test_video_studio_requires_admin_and_exposes_providers(client):
    student_headers, _ = _register_and_login(client, "vstudent@example.com")
    assert client.get("/api/v1/videos/projects", headers=student_headers).status_code == 403
    assert client.get("/api/v1/videos/providers", headers=student_headers).status_code == 403

    admin_headers, admin_id = _register_and_login(client, "vadmin@example.com", "Studio Admin")
    _promote_admin(admin_id)

    providers = client.get("/api/v1/videos/providers", headers=admin_headers)
    assert providers.status_code == 200
    names = {p["provider"] for p in providers.json()}
    assert {"azure_speech", "heygen", "ffmpeg + svg"}.issubset(names)

    opts = client.get("/api/v1/videos/catalog-options", headers=admin_headers)
    assert opts.status_code == 200
    assert len(opts.json()["lessons"]) >= 1
    assert len(opts.json()["teachers"]) >= 2
    assert len(opts.json()["voices"]) >= 3


def test_video_studio_end_to_end_pipeline_and_learner_playback(client, monkeypatch, tmp_path):
    from app.services import video_script, video_translation, video_tts
    from app.workers import video_worker

    monkeypatch.setattr("app.core.config.settings.video_work_dir", str(tmp_path))

    async def fake_script_ai(messages, max_tokens=3200):
        return json.dumps(
            {
                "introduction": "Welcome to Learnova! Today we explore recursion step by step.",
                "learning_objectives": "You will understand base cases and recursive calls.",
                "concept_explanations": "Recursion breaks a large problem into smaller identical subproblems.",
                "examples": "Calculating folder sizes recursively across nested directories.",
                "practical_demonstrations": "Let us trace folder_size on a 3-level nested folder tree.",
                "real_world_applications": "File explorers, JSON parsers, and DOM traversal use recursion.",
                "revision": "Always define a base case before the recursive call.",
                "quiz": "What happens if a recursive function misses its base case?",
                "conclusion": "Great job! Try the guided Byte challenge next.",
            }
        )

    async def fake_translate_ai(messages, max_tokens=3200):
        return json.dumps(
            {
                "introduction": "Learnova mein aapka swagat hai! Aaj hum recursion samjhenge.",
                "learning_objectives": "Aap base case aur recursive call seekhenge.",
                "concept_explanations": "Recursion bade problem ko chhote subproblems mein todta hai.",
                "examples": "Nested folder size calculate karna.",
                "practical_demonstrations": "Chaliye folder_size trace karte hain.",
                "real_world_applications": "File system aur JSON parsing mein use hota hai.",
                "revision": "Hamesha base case pehle likhein.",
                "quiz": "Base case na ho toh kya hoga?",
                "conclusion": "Ab Byte practice solve karein!",
            }
        )

    monkeypatch.setattr(video_script, "generate_completion", fake_script_ai)
    monkeypatch.setattr(video_translation, "generate_completion", fake_translate_ai)

    async def fake_tts_synth(**kwargs):
        out_path: Path = kwargs["out_path"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"ID3FAKEAUDIO")
        return video_tts.TTSResult(
            audio_path=out_path,
            characters_used=len(kwargs["text"]),
            duration_seconds=5.0,
            provider="azure_speech",
            cost_usd=0.001,
        )

    monkeypatch.setattr(video_worker, "synthesize_segment", fake_tts_synth)

    def fake_render_mp4(**kwargs):
        out_dir = kwargs["work_dir"] / "outputs" / kwargs["language"].lower()
        out_dir.mkdir(parents=True, exist_ok=True)
        mp4 = out_dir / "lesson_1080p.mp4"
        thumb = out_dir / "thumbnail.jpg"
        mp4.write_bytes(b"FAKE_MP4_1080P")
        thumb.write_bytes(b"FAKE_JPG_THUMB")
        return mp4, thumb, "Mocked FFmpeg 1080p render log."

    monkeypatch.setattr(video_worker, "render_lesson_mp4", fake_render_mp4)

    admin_headers, admin_id = _register_and_login(client, "producer@example.com", "Producer")
    student_headers, _ = _register_and_login(client, "learner2@example.com", "Learner")
    db = _promote_admin(admin_id)

    opts = client.get("/api/v1/videos/catalog-options", headers=admin_headers).json()
    lesson_id = opts["lessons"][0]["id"]
    teacher_id = opts["teachers"][0]["id"]
    voice_id = opts["voices"][0]["id"]

    # Step 1: Create project
    proj_resp = client.post(
        "/api/v1/videos/projects",
        headers=admin_headers,
        json={
            "lesson_id": lesson_id,
            "branch": "Computer Science",
            "topic": "Recursion & Call Stack",
            "target_duration_minutes": 15,
            "target_languages": ["English", "Hinglish"],
            "teacher_profile_id": teacher_id,
            "voice_profile_id": voice_id,
        },
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # Step 2: Generate & edit script
    script_resp = client.post(
        f"/api/v1/videos/projects/{project_id}/generate-script",
        headers=admin_headers,
    )
    assert script_resp.status_code == 201
    script_id = script_resp.json()["id"]
    assert "introduction" in script_resp.json()["sections_json"]

    edit_script = client.patch(
        f"/api/v1/videos/scripts/{script_id}",
        headers=admin_headers,
        json={"status": "approved"},
    )
    assert edit_script.status_code == 200
    assert edit_script.json()["status"] == "approved"

    # Step 3: Translate inline
    tr_resp = client.post(
        f"/api/v1/videos/projects/{project_id}/translate",
        headers=admin_headers,
        json={"languages": ["English", "Hinglish"], "run_inline": True},
    )
    assert tr_resp.status_code == 202
    assert tr_resp.json()["status"] == "completed"

    detail = client.get(f"/api/v1/videos/projects/{project_id}", headers=admin_headers).json()
    assert len(detail["language_versions"]) == 2
    assert "WEBVTT" in detail["language_versions"][0]["subtitle_vtt"]

    # Step 4, 6, 7: Audio, Slides, Render
    aud = client.post(
        f"/api/v1/videos/projects/{project_id}/generate-audio",
        headers=admin_headers,
        json={"language": "English", "run_inline": True},
    )
    assert aud.status_code == 202
    assert aud.json()["status"] == "completed"

    vis = client.post(
        f"/api/v1/videos/projects/{project_id}/generate-visuals",
        headers=admin_headers,
        json={"language": "English", "run_inline": True},
    )
    assert vis.status_code == 202
    assert vis.json()["result_json"]["slides_count"] == 9

    rnd = client.post(
        f"/api/v1/videos/projects/{project_id}/render",
        headers=admin_headers,
        json={"language": "English", "run_inline": True},
    )
    assert rnd.status_code == 202
    assert rnd.json()["status"] == "completed"
    assert rnd.json()["result_json"]["qc_report"]["passed"] is True

    # Step 8: Cannot publish before admin approval
    premature = client.post(f"/api/v1/videos/projects/{project_id}/publish", headers=admin_headers)
    assert premature.status_code == 400

    approve = client.post(
        f"/api/v1/videos/projects/{project_id}/approve",
        headers=admin_headers,
        json={"decision": "approved", "notes": "Audio sync and VTT verified."},
    )
    assert approve.status_code == 200

    # Step 9: Publish & verify learner playback
    pub = client.post(f"/api/v1/videos/projects/{project_id}/publish", headers=admin_headers)
    assert pub.status_code == 200
    assert pub.json()[0]["is_published"] is True

    learner_videos = client.get(f"/api/v1/videos/lessons/{lesson_id}", headers=student_headers)
    assert learner_videos.status_code == 200
    assert len(learner_videos.json()["outputs"]) == 1
    assert len(learner_videos.json()["outputs"][0]["chapters"]) == 9

    playback = client.post(
        f"/api/v1/videos/lessons/{lesson_id}/playback",
        headers=student_headers,
        json={"language": "English", "last_position_seconds": 140, "completed": True},
    )
    assert playback.status_code == 200
    assert playback.json()["last_position_seconds"] == 140
    assert playback.json()["completed"] is True

    # Verify usage tracking & budget guardrail
    usage = client.get("/api/v1/videos/usage", headers=admin_headers)
    assert usage.status_code == 200
    assert usage.json()["published_videos"] == 1
    assert usage.json()["total_spent_inr"] > 0

    # Simulate budget exhaustion -> next script generation blocked with 429
    proj = db.get(VideoProject, project_id)
    assert proj.status == "published"
    db.add(
        VideoProviderUsage(
            project_id=project_id,
            provider="heygen",
            operation="budget_test",
            units_consumed=100,
            unit_type="seconds",
            cost_usd=50.0,
            cost_inr=4250.0,
        )
    )
    db.commit()

    blocked = client.post(
        f"/api/v1/videos/projects/{project_id}/generate-script",
        headers=admin_headers,
    )
    assert blocked.status_code == 429
    assert db.query(VideoOutput).count() == 1
