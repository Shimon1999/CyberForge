import pytest


@pytest.mark.asyncio
async def test_create_org_success(client, auth_headers):
    resp = await client.post("/orgs", json={"name": "Acme Security", "slug": "acme"}, headers=auth_headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["slug"] == "acme"
    assert body["name"] == "Acme Security"


@pytest.mark.asyncio
async def test_create_org_duplicate_slug(client, auth_headers):
    await client.post("/orgs", json={"name": "First", "slug": "unique-slug-1"}, headers=auth_headers)
    resp = await client.post("/orgs", json={"name": "Second", "slug": "unique-slug-1"}, headers=auth_headers)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_create_org_requires_auth(client):
    resp = await client.post("/orgs", json={"name": "No Auth", "slug": "no-auth"})
    assert resp.status_code in (401, 422)
