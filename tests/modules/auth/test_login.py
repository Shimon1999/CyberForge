import pytest
import jwt

from app.config import settings


@pytest.mark.asyncio
async def test_login_success(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "wrong"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_email(client):
    resp = await client.post("/auth/login", json={"email": "nobody@example.com", "password": "pass"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_access_token_contains_user_id(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    token = resp.json()["access_token"]
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    assert payload["sub"] == str(test_user.id)
    assert payload["type"] == "access"


@pytest.mark.asyncio
async def test_refresh_token_flow(client, test_user):
    login_resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    refresh_token = login_resp.json()["refresh_token"]

    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_me_endpoint(client, test_user, auth_headers):
    resp = await client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == test_user.email


@pytest.mark.asyncio
async def test_me_without_token(client):
    resp = await client.get("/auth/me")
    assert resp.status_code in (401, 422)
