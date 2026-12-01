def test_register_login_and_current_user(client):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "student@example.com",
            "password": "StrongPassword123",
            "full_name": "Test Student",
        },
    )
    assert registration.status_code == 201
    user = registration.json()
    assert user["email"] == "student@example.com"
    assert "password_hash" not in user

    login = client.post(
        "/api/v1/auth/login",
        data={"username": "student@example.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


def test_duplicate_email_is_rejected(client):
    payload = {
        "email": "duplicate@example.com",
        "password": "StrongPassword123",
        "full_name": "Test Student",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409


def test_wrong_password_is_rejected(client):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "student@example.com",
            "password": "StrongPassword123",
            "full_name": "Test Student",
        },
    )
    response = client.post(
        "/api/v1/auth/login",
        data={"username": "student@example.com", "password": "WrongPassword123"},
    )
    assert response.status_code == 401


def test_me_requires_authentication(client):
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401
