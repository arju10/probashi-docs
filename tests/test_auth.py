from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

REGISTER = {"email": "Owner@Example.com", "full_name": "Test Owner", "password": "supersecret1"}


async def test_register_creates_staff_and_never_returns_password(client):
    response = await client.post("/api/v1/auth/register", json={**REGISTER, "role": "admin"})
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "staff"  # cannot self-register as admin
    assert body["email"] == "owner@example.com"
    assert "password" not in body and "hashed_password" not in body


async def test_register_duplicate_email_is_409(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    response = await client.post("/api/v1/auth/register", json={**REGISTER, "email": "owner@example.com"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


async def test_register_validation_is_422_without_echoing_input(client):
    response = await client.post("/api/v1/auth/register", json={**REGISTER, "password": "short"})
    assert response.status_code == 422
    assert "short" not in response.text


async def test_login_and_me(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    login = await client.post("/api/v1/auth/login", json={"email": REGISTER["email"], "password": REGISTER["password"]})
    assert login.status_code == 200
    data = login.json()
    assert data["token_type"] == "bearer" and data["expires_in"] > 0

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"


async def test_wrong_password_and_unknown_email_give_identical_errors(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    wrong_pw = await client.post("/api/v1/auth/login", json={"email": REGISTER["email"], "password": "nope-nope-1"})
    no_user = await client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-1"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()


async def test_swagger_form_login_works(client):
    await client.post("/api/v1/auth/register", json=REGISTER)
    response = await client.post(
        "/api/v1/auth/token", data={"username": REGISTER["email"], "password": REGISTER["password"]}
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_missing_bad_and_expired_tokens_are_401(client):
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    bad = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert bad.status_code == 401

    settings = get_settings()
    expired = jwt.encode(
        {"sub": "1", "iat": datetime.now(UTC) - timedelta(hours=2), "exp": datetime.now(UTC) - timedelta(hours=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_token_carries_no_role_so_role_changes_apply_immediately(client, admin_headers):
    token = admin_headers["Authorization"].removeprefix("Bearer ")
    payload = jwt.decode(token, options={"verify_signature": False})
    assert "role" not in payload and {"sub", "exp"} <= payload.keys()
