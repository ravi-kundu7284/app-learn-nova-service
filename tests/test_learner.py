def _auth_headers(client):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "learner@example.com",
            "password": "StrongPassword123",
            "full_name": "Test Learner",
        },
    )
    assert registration.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "learner@example.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_onboarding_requires_auth(client):
    response = client.get("/api/v1/profile")
    assert response.status_code == 401


def test_onboarding_profile_flow(client):
    headers = _auth_headers(client)
    payload = {
        "profile": {
            "education_level": "undergraduate",
            "degree": "B.Tech",
            "field_of_study": "Engineering",
            "branch": "Computer Science",
            "semester": 6,
            "experience_level": "intermediate",
            "primary_goal": "Prepare for placements",
            "career_goal": "Software Engineer",
            "interests": ["DSA", "Python", "AI"]
        },
        "preferences": {
            "preferred_language": "English",
            "explanation_style": "examples_first",
            "daily_study_minutes": 60,
            "budget_preference": "affordable",
            "content_formats": ["text", "video", "practice"]
        }
    }
    saved = client.post("/api/v1/onboarding", json=payload, headers=headers)
    assert saved.status_code == 201
    assert saved.json()["profile"]["branch"] == "Computer Science"
    assert saved.json()["preferences"]["daily_study_minutes"] == 60

    fetched = client.get("/api/v1/profile", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["profile"]["primary_goal"] == "Prepare for placements"

    status_response = client.get("/api/v1/onboarding/status", headers=headers)
    assert status_response.status_code == 200
    assert status_response.json()["completed"] is True


def test_onboarding_validation(client):
    headers = _auth_headers(client)
    payload = {
        "profile": {"semester": 99},
        "preferences": {"daily_study_minutes": 1}
    }
    response = client.post("/api/v1/onboarding", json=payload, headers=headers)
    assert response.status_code == 422
