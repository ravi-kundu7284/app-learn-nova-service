from app.models.user import User, UserRole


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


def test_health_readiness_endpoint(client):
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"
    assert res.json()["database"] == "ok"


def test_database_persistence_across_requests(client):
    headers, _ = _register_and_login(client, "persist@example.com", "Persistent User")
    onboarding_payload = {
        "profile": {
            "education_level": "undergraduate",
            "branch": "Mechanical",
            "semester": 4,
            "experience_level": "beginner",
            "primary_goal": "Learn simulation",
            "career_goal": "Simulation Engineer",
            "interests": ["Mechanics", "Python"],
        },
        "preferences": {
            "preferred_language": "English",
            "explanation_style": "step_by_step",
            "daily_study_minutes": 30,
            "budget_preference": "free",
            "content_formats": ["text", "practice"],
        },
    }
    saved = client.post("/api/v1/onboarding", headers=headers, json=onboarding_payload)
    assert saved.status_code == 201

    fetched = client.get("/api/v1/profile", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["profile"]["branch"] == "Mechanical"
    assert fetched.json()["profile"]["semester"] == 4


def test_conversation_ownership_isolation(client, monkeypatch):
    from app.api.v1 import ai

    async def fake_completion(messages, max_tokens=1400):
        return "Explanation for owner only."

    monkeypatch.setattr(ai, "generate_completion", fake_completion)

    owner_headers, _ = _register_and_login(client, "owner@example.com", "Owner")
    other_headers, _ = _register_and_login(client, "intruder@example.com", "Other")

    created = client.post(
        "/api/v1/ai/conversations",
        headers=owner_headers,
        json={"title": "Private Study Notes", "context_type": "general"},
    )
    assert created.status_code == 201
    convo_id = created.json()["id"]

    # Another user cannot read, post to, or delete the owner's conversation
    assert client.get(f"/api/v1/ai/conversations/{convo_id}", headers=other_headers).status_code == 404
    assert (
        client.post(
            f"/api/v1/ai/conversations/{convo_id}/messages",
            headers=other_headers,
            json={"content": "Read private thread", "topic": "Test", "teaching_style": "simple_language"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/ai/conversations/{convo_id}", headers=other_headers).status_code == 404

    # Owner still sees their conversation intact
    owner_list = client.get("/api/v1/ai/conversations", headers=owner_headers)
    assert owner_list.status_code == 200
    assert len(owner_list.json()) == 1


def test_document_upload_validation_and_access_authorization(client, monkeypatch):
    from app.db.session import get_db
    from app.main import app
    from app.services import s3_storage

    monkeypatch.setattr(
        s3_storage,
        "create_presigned_upload_url",
        lambda s3_key, content_type, size_bytes: f"https://s3.example.test/put/{s3_key}",
    )
    monkeypatch.setattr(
        s3_storage,
        "create_presigned_download_url",
        lambda s3_key: f"https://s3.example.test/get/{s3_key}",
    )

    alice_headers, _ = _register_and_login(client, "alice@example.com", "Alice")
    bob_headers, _ = _register_and_login(client, "bob@example.com", "Bob")
    admin_headers, admin_id = _register_and_login(client, "docadmin@example.com", "Admin")

    db = next(app.dependency_overrides[get_db]())
    admin_user = db.get(User, admin_id)
    admin_user.role = UserRole.ADMIN
    db.commit()

    # Reject disallowed MIME type and oversize upload
    bad_mime = client.post(
        "/api/v1/documents/presign-upload",
        headers=alice_headers,
        json={
            "title": "Executable",
            "filename": "script.sh",
            "category": "learner_doc",
            "content_type": "application/x-sh",
            "size_bytes": 100,
        },
    )
    assert bad_mime.status_code == 400

    # Student cannot publish a shared course resource
    forbidden_shared = client.post(
        "/api/v1/documents/presign-upload",
        headers=alice_headers,
        json={
            "title": "Course Notes",
            "filename": "notes.pdf",
            "category": "course_pdf",
            "content_type": "application/pdf",
            "size_bytes": 2048,
            "is_public_course_resource": True,
        },
    )
    assert forbidden_shared.status_code == 403

    # Alice uploads a private document
    created = client.post(
        "/api/v1/documents/presign-upload",
        headers=alice_headers,
        json={
            "title": "Alice Resume",
            "filename": "resume.pdf",
            "category": "learner_doc",
            "content_type": "application/pdf",
            "size_bytes": 4096,
        },
    )
    assert created.status_code == 201
    doc_id = created.json()["document"]["id"]
    assert "https://s3.example.test/put/" in created.json()["upload_url"]

    # Owner can download; Bob gets 403; Admin can download
    assert client.get(f"/api/v1/documents/{doc_id}/download-url", headers=alice_headers).status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/download-url", headers=bob_headers).status_code == 403
    assert client.get(f"/api/v1/documents/{doc_id}/download-url", headers=admin_headers).status_code == 200


def test_liquibase_changelogs_cover_all_sqlalchemy_tables():
    from pathlib import Path

    import yaml

    import app.models  # noqa: F401
    from app.db.base import Base

    root = Path(__file__).resolve().parent.parent / "liquibase"
    master = yaml.safe_load((root / "db.changelog-master.yaml").read_text(encoding="utf-8"))
    included = [entry["include"]["file"] for entry in master["databaseChangeLog"] if "include" in entry]
    assert len(included) == 7
    assert included[0] == "changelogs/0000-create-schema.sql"

    combined_sql = ""
    for rel in included:
        sql_text = (root / rel).read_text(encoding="utf-8")
        assert sql_text.startswith("--liquibase formatted sql")
        assert "--changeset learnova:" in sql_text
        assert "--rollback" in sql_text
        combined_sql += "\n" + sql_text

    assert "CREATE SCHEMA IF NOT EXISTS ${dbSchema};" in combined_sql
    for table_name in Base.metadata.tables:
        assert f"CREATE TABLE IF NOT EXISTS ${{dbSchema}}.{table_name} " in combined_sql

