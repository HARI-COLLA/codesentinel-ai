"""Authentication endpoint tests."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    r = await client.post("/api/v1/register", json={
        "email": "new@example.com",
        "name": "New User",
        "password": "password123",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@example.com"
    assert "id" in body
    assert "password_hash" not in body


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    payload = {"email": "dup@example.com", "name": "A", "password": "password123"}
    await client.post("/api/v1/register", json=payload)
    r = await client.post("/api/v1/register", json=payload)
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_register_weak_password(client: AsyncClient):
    r = await client.post("/api/v1/register", json={
        "email": "weak@example.com", "name": "W", "password": "short"
    })
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    await client.post("/api/v1/register", json={
        "email": "login@example.com", "name": "L", "password": "password123"
    })
    r = await client.post("/api/v1/login", json={
        "email": "login@example.com", "password": "password123"
    })
    assert r.status_code == 200
    body = r.json()
    assert "tokens" in body
    assert "access_token" in body["tokens"]
    assert "refresh_token" in body["tokens"]
    assert "user" in body


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post("/api/v1/register", json={
        "email": "wrong@example.com", "name": "W", "password": "password123"
    })
    r = await client.post("/api/v1/login", json={
        "email": "wrong@example.com", "password": "badpassword"
    })
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/v1/me", headers=auth_headers)
    assert r.status_code == 200
    assert "email" in r.json()


@pytest.mark.asyncio
async def test_me_unauthenticated(client: AsyncClient):
    r = await client.get("/api/v1/me")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_token_refresh(client: AsyncClient):
    await client.post("/api/v1/register", json={
        "email": "refresh@example.com", "name": "R", "password": "password123"
    })
    login = await client.post("/api/v1/login", json={
        "email": "refresh@example.com", "password": "password123"
    })
    refresh_token = login.json()["tokens"]["refresh_token"]

    r = await client.post("/api/v1/refresh", json={"refresh_token": refresh_token})
    assert r.status_code == 200
    assert "access_token" in r.json()
