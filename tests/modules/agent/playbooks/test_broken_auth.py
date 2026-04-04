import pytest
import httpx
from app.modules.agent.playbooks.broken_auth import BrokenAuthPlaybook
from app.modules.agent.probe import HTTPProbe


def make_no_ratelimit_transport():
    """App with no rate limiting on /login."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(401, json={"detail": "Bad credentials"})
        if request.url.path == "/openapi.json":
            return httpx.Response(200, json={"paths": {"/api/v1/auth/login": {"post": {}}}})
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_broken_auth_detects_no_rate_limit():
    transport = make_no_ratelimit_transport()
    probe = HTTPProbe(transport=transport)
    playbook = BrokenAuthPlaybook()
    finding = await playbook.run(
        "http://target",
        probe,
        {"app_type": "fintech", "discovered_routes": ["/api/v1/auth/login"], "discovered_fields": []},
    )
    assert finding is not None
    assert finding.vuln_type == "BROKEN_AUTH"
