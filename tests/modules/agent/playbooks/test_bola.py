import json
import pytest
import httpx
from app.modules.agent.playbooks.bola import BOLAPlaybook
from app.modules.agent.probe import HTTPProbe

EMAIL_A = "bola-usera@test.com"
EMAIL_B = "bola-userb@test.com"
PASSWORD = "TestPass#1"


def make_transport():
    """Mock transport that simulates a BOLA-vulnerable app."""
    registered = {}
    tokens = {}
    resources = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import re
        path = request.url.path
        body = {}
        if request.content:
            try:
                body = json.loads(request.content)
            except Exception:
                pass

        if path == "/api/v1/auth/register" and request.method == "POST":
            email = body.get("email", "")
            registered[email] = {"id": len(registered) + 1, "email": email}
            return httpx.Response(200, json={"id": registered[email]["id"]})

        if path == "/api/v1/auth/login" and request.method == "POST":
            email = body.get("email", "")
            if email in registered:
                token = f"token-{email}"
                tokens[token] = registered[email]
                return httpx.Response(200, json={"access_token": token})
            return httpx.Response(401, json={"detail": "Bad credentials"})

        # Resource creation
        if path.startswith("/api/v1/") and request.method == "POST":
            auth = request.headers.get("authorization", "")
            token = auth.replace("Bearer ", "")
            owner = tokens.get(token, {})
            rid = len(resources) + 1
            resources[rid] = {"id": rid, "owner_id": owner.get("id"), "data": "secret"}
            return httpx.Response(200, json=resources[rid])

        # Resource access — BOLA: no ownership check
        m = re.match(r"/api/v1/\w+/(\d+)$", path)
        if m and request.method == "GET":
            rid = int(m.group(1))
            if rid in resources:
                return httpx.Response(200, json=resources[rid])
            return httpx.Response(404, json={"detail": "Not found"})

        if path == "/openapi.json":
            return httpx.Response(200, json={
                "paths": {
                    "/api/v1/accounts": {"post": {}},
                    "/api/v1/accounts/{id}": {"get": {}},
                    "/api/v1/auth/register": {"post": {}},
                    "/api/v1/auth/login": {"post": {}},
                }
            })

        return httpx.Response(404, json={"detail": "not found"})

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_bola_playbook_finds_vulnerability():
    transport = make_transport()
    probe = HTTPProbe(transport=transport)
    playbook = BOLAPlaybook()
    context = {
        "app_type": "fintech",
        "discovered_routes": ["/api/v1/accounts", "/api/v1/accounts/{id}"],
        "discovered_fields": ["email", "password"],
    }
    finding = await playbook.run("http://target", probe, context)
    assert finding is not None
    assert finding.vuln_type == "BOLA"
    assert finding.confidence >= 0.8
