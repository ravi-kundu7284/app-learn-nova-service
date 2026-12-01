def _auth_headers(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "ai-learner@example.com", "password": "StrongPassword123", "full_name": "AI Learner"},
    )
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "ai-learner@example.com", "password": "StrongPassword123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_ai_requires_auth(client):
    response = client.post("/api/v1/ai/tutor", json={"topic": "Algebra", "question": "Explain variables"})
    assert response.status_code == 401


def test_ai_tutor_endpoint(client, monkeypatch):
    from app.api.v1 import ai

    async def fake_completion(messages, max_tokens=1200):
        assert "patient, accurate personal tutor" in messages[0]["content"]
        return "A variable is a named value. For example, x can represent 5."

    monkeypatch.setattr(ai, "generate_completion", fake_completion)
    monkeypatch.setattr("app.api.v1.ai.settings.ai_model", "test-model")
    response = client.post(
        "/api/v1/ai/tutor",
        headers=_auth_headers(client),
        json={"topic": "Algebra", "question": "Explain variables simply"},
    )
    assert response.status_code == 200
    assert response.json()["provider_model"] == "test-model"
    assert "variable" in response.json()["content"]


def test_ai_generation_marks_content_for_review(client, monkeypatch):
    from app.api.v1 import ai

    async def fake_completion(messages, max_tokens=1200):
        return "Draft quiz with answer key."

    monkeypatch.setattr(ai, "generate_completion", fake_completion)
    monkeypatch.setattr("app.api.v1.ai.settings.ai_model", "test-model")
    response = client.post(
        "/api/v1/ai/generate",
        headers=_auth_headers(client),
        json={"content_type": "quiz", "topic": "Fractions", "difficulty": "beginner", "number_of_questions": 3},
    )
    assert response.status_code == 200
    assert response.json()["review_required"] is True
