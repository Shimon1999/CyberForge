import pytest
import httpx
from app.modules.agent.probe import HTTPProbe, ProbeResult


@pytest.mark.asyncio
async def test_get_records_result():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(handler)
    probe = HTTPProbe(transport=transport)
    result = await probe.get("http://target/health")

    assert isinstance(result, ProbeResult)
    assert result.status_code == 200
    assert result.method == "GET"
    assert result.url == "http://target/health"
    assert '"status"' in result.response_body
    assert '"ok"' in result.response_body
    assert result.elapsed_ms >= 0


@pytest.mark.asyncio
async def test_post_records_result():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"detail": "Unauthorized"})

    transport = httpx.MockTransport(handler)
    probe = HTTPProbe(transport=transport)
    result = await probe.post("http://target/auth/login", json={"email": "a@b.com", "password": "x"})

    assert result.status_code == 401
    assert result.method == "POST"


@pytest.mark.asyncio
async def test_history_accumulates():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(handler)
    probe = HTTPProbe(transport=transport)
    await probe.get("http://target/a")
    await probe.get("http://target/b")

    assert len(probe.history) == 2
    assert probe.history[0].url == "http://target/a"
    assert probe.history[1].url == "http://target/b"
