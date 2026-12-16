from tests.conftest import login


def register(client, email="nurse@example.com", password="long-enough-pass"):
    return client.post(
        "/api/v1/auth/register", json={"email": email, "password": password, "locale": "km"}
    )


def test_register_returns_tokens_and_public_role(client):
    r = register(client)
    assert r.status_code == 201
    tokens = r.json()
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    body = me.json()
    assert body["role"] == "public"
    assert body["locale"] == "km"
    assert body["default_mode"] == "public"


def test_register_duplicate_email_is_conflict_case_insensitive(client):
    assert register(client).status_code == 201
    assert register(client, email="NURSE@example.com").status_code == 409


def test_register_rejects_short_password(client):
    assert register(client, password="short").status_code == 422


def test_login_wrong_password(client):
    register(client)
    r = client.post(
        "/api/v1/auth/login", json={"email": "nurse@example.com", "password": "wrong-password"}
    )
    assert r.status_code == 401


def test_login_and_me(client):
    register(client)
    headers = login(client, "nurse@example.com", "long-enough-pass")
    assert client.get("/api/v1/me", headers=headers).json()["email"] == "nurse@example.com"


def test_refresh_issues_new_pair(client):
    tokens = register(client).json()
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_access_token_cannot_be_used_to_refresh(client):
    tokens = register(client).json()
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert r.status_code == 401


def test_refresh_token_cannot_be_used_as_access(client):
    tokens = register(client).json()
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert r.status_code == 401


def test_garbage_token_rejected(client):
    r = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_public_user_cannot_switch_to_professional_mode(client):
    tokens = register(client).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    r = client.patch("/api/v1/me", json={"default_mode": "professional"}, headers=headers)
    assert r.status_code == 403
    r = client.patch("/api/v1/me", json={"locale": "en"}, headers=headers)
    assert r.status_code == 200 and r.json()["locale"] == "en"
