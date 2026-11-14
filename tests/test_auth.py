from tests.conftest import PASSWORD


def test_register_returns_user_without_password(client):
    response = client.post(
        "/auth/register",
        json={"email": "New.User@Example.com", "full_name": "New User", "password": PASSWORD},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@example.com"
    assert body["role"] == "user"
    assert "password" not in body and "hashed_password" not in body


def test_register_rejects_duplicate_email(client, make_user):
    make_user("alice@example.com")

    response = client.post(
        "/auth/register",
        json={"email": "ALICE@example.com", "full_name": "Alice", "password": PASSWORD},
    )

    assert response.status_code == 409


def test_register_rejects_short_password(client):
    response = client.post(
        "/auth/register", json={"email": "a@example.com", "full_name": "A", "password": "short"}
    )

    assert response.status_code == 422


def test_login_and_me(client, make_user):
    make_user("alice@example.com")

    login = client.post("/auth/login", data={"username": "alice@example.com", "password": PASSWORD})
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_login_with_wrong_password_fails(client, make_user):
    make_user("alice@example.com")

    response = client.post(
        "/auth/login", data={"username": "alice@example.com", "password": "nope"}
    )

    assert response.status_code == 401


def test_login_with_unknown_email_fails(client):
    response = client.post(
        "/auth/login", data={"username": "ghost@example.com", "password": PASSWORD}
    )

    assert response.status_code == 401


def test_protected_endpoint_requires_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
