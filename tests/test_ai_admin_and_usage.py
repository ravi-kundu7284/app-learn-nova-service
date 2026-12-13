import pytest

from app.core.crypto import decrypt_secret, encrypt_secret, mask_api_key
from app.models.user import User, UserRole
from app.services import ai_provider


def _register_and_login(client, db_override_role: UserRole | None = None, email: str = "u@example.com"):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test User", "password": "strongpassword123"},
    )
    assert res.status_code == 201

    if db_override_role is not None:
        from app.api.deps import get_db

        db_gen = client.app.dependency_overrides[get_db]()
        db = next(db_gen)
        try:
            user = db.query(User).filter(User.email == email).one()
            user.role = db_override_role
            db.commit()
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass

    tok = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "strongpassword123"},
    )
    assert tok.status_code == 200
    return {"Authorization": f"Bearer {tok.json()['access_token']}"}, tok.json()["user"]["id"]


def test_secret_encryption_roundtrip_and_mask():
    raw = "sk-proj-abc123456789xyz"
    token = encrypt_secret(raw)
    assert token.startswith("v1:")
    assert raw not in token
    assert decrypt_secret(token) == raw
    assert mask_api_key(raw) == "sk-...9xyz"

    with pytest.raises(ValueError):
        decrypt_secret(token[:-2] + "AA")


def test_admin_ai_config_rbac_crud_and_test_connection(client, monkeypatch):
    student_headers, _ = _register_and_login(client, email="student_ai@example.com")
    instructor_headers, _ = _register_and_login(
        client, db_override_role=UserRole.INSTRUCTOR, email="inst_ai@example.com"
    )
    admin_headers, _ = _register_and_login(
        client, db_override_role=UserRole.ADMIN, email="admin_ai@example.com"
    )

    assert client.get("/api/v1/admin/ai-config", headers=student_headers).status_code == 403
    assert client.get("/api/v1/admin/ai-config", headers=instructor_headers).status_code == 403

    initial = client.get("/api/v1/admin/ai-config", headers=admin_headers)
    assert initial.status_code == 200

    saved = client.put(
        "/api/v1/admin/ai-config",
        headers=admin_headers,
        json={
            "provider": "openai",
            "base_url": "https://api.openai.com/v1/",
            "model": "gpt-4o-mini",
            "api_key": "sk-proj-supersecretkey9876",
            "is_active": True,
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert body["source"] == "admin_db"
    assert body["has_db_key"] is True
    assert body["masked_api_key"] == "sk-...9876"
    assert "supersecretkey" not in str(body)

    # Updating model without re-sending api_key keeps the stored encrypted key.
    updated = client.put(
        "/api/v1/admin/ai-config",
        headers=admin_headers,
        json={
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4.1-mini",
            "is_active": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["model"] == "gpt-4.1-mini"
    assert updated.json()["has_db_key"] is True

    async def fake_call_chat_completions(**kwargs):
        assert kwargs["api_key"] == "sk-proj-supersecretkey9876"
        assert kwargs["model"] == "gpt-4.1-mini"
        return "OK", {
            "provider": "openai",
            "model": "gpt-4.1-mini",
            "prompt_tokens": 18,
            "completion_tokens": 2,
            "total_tokens": 20,
            "is_estimated_tokens": False,
        }

    monkeypatch.setattr(ai_provider, "_call_chat_completions", fake_call_chat_completions)
    test_res = client.post("/api/v1/admin/ai-config/test", headers=admin_headers, json={})
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is True
    assert test_res.json()["total_tokens"] == 20

    cleared = client.delete("/api/v1/admin/ai-config/key", headers=admin_headers)
    assert cleared.status_code == 200
    assert cleared.json()["has_db_key"] is False


def test_user_and_admin_ai_usage_calculation(client, monkeypatch):
    admin_headers, admin_id = _register_and_login(
        client, db_override_role=UserRole.ADMIN, email="admin_usage@example.com"
    )
    learner_headers, learner_id = _register_and_login(client, email="learner_usage@example.com")

    client.put(
        "/api/v1/admin/ai-config",
        headers=admin_headers,
        json={
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
            "api_key": "sk-proj-usagekey5555",
            "is_active": True,
        },
    )

    async def fake_openai_call(**kwargs):
        assert kwargs["api_key"] == "sk-proj-usagekey5555"
        return "Here is a step-by-step explanation of binary search.", {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "prompt_tokens": 1200,
            "completion_tokens": 300,
            "total_tokens": 1500,
            "is_estimated_tokens": False,
        }

    monkeypatch.setattr(ai_provider, "_call_chat_completions", fake_openai_call)

    tutor_res = client.post(
        "/api/v1/ai/tutor",
        headers=learner_headers,
        json={"topic": "Binary Search", "question": "Explain lower bound"},
    )
    assert tutor_res.status_code == 200
    assert tutor_res.json()["provider_model"] == "gpt-4o-mini"

    my_usage = client.get("/api/v1/ai/usage?days=30", headers=learner_headers)
    assert my_usage.status_code == 200
    u_body = my_usage.json()
    assert u_body["total_requests"] == 1
    assert u_body["prompt_tokens"] == 1200
    assert u_body["completion_tokens"] == 300
    assert u_body["total_tokens"] == 1500
    assert u_body["estimated_cost_usd"] > 0
    assert u_body["estimated_cost_inr"] > 0
    assert u_body["quota"]["tutor_turns_used"] == 1

    admin_report = client.get("/api/v1/admin/ai-usage?days=30", headers=admin_headers)
    assert admin_report.status_code == 200
    report = admin_report.json()
    assert report["active_ai_users"] == 1
    assert report["total_requests"] == 1
    assert report["total_tokens"] == 1500
    assert report["total_cost_usd"] == u_body["estimated_cost_usd"]
    learner_entry = next(item for item in report["users"] if item["user_id"] == learner_id)
    assert learner_entry["total_tokens"] == 1500
    assert learner_entry["tutor_turns"] == 1
    assert learner_entry["requests_count"] == 1
    assert any(item["user_id"] == admin_id for item in report["users"])
