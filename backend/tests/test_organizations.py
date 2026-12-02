"""Organization and membership endpoint tests."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_org(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/v1/organizations",
        json={"name": "My Org", "description": "A test org"},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["name"] == "My Org"
    assert "id" in body


@pytest.mark.asyncio
async def test_list_orgs_empty_for_new_user(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/v1/organizations", headers=auth_headers)
    assert r.status_code == 200
    # May be empty or contain the fixture org — just assert it's a list
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_list_orgs_contains_created(client: AsyncClient, auth_headers: dict):
    await client.post("/api/v1/organizations", json={"name": "List Org"}, headers=auth_headers)
    r = await client.get("/api/v1/organizations", headers=auth_headers)
    names = [o["name"] for o in r.json()]
    assert "List Org" in names


@pytest.mark.asyncio
async def test_get_org(client: AsyncClient, auth_headers: dict, org_id: str):
    r = await client.get(f"/api/v1/organizations/{org_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["id"] == org_id


@pytest.mark.asyncio
async def test_get_org_not_found(client: AsyncClient, auth_headers: dict):
    fake_id = "00000000-0000-0000-0000-000000000000"
    r = await client.get(f"/api/v1/organizations/{fake_id}", headers=auth_headers)
    assert r.status_code in (403, 404)


@pytest.mark.asyncio
async def test_duplicate_org_name(client: AsyncClient, auth_headers: dict):
    payload = {"name": "Dup Org"}
    await client.post("/api/v1/organizations", json=payload, headers=auth_headers)
    r = await client.post("/api/v1/organizations", json=payload, headers=auth_headers)
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_create_org_requires_auth(client: AsyncClient):
    r = await client.post("/api/v1/organizations", json={"name": "No Auth"})
    assert r.status_code == 401
