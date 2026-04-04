import json as _json

from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe

SSRF_URLS = ["http://localhost", "http://127.0.0.1", "http://169.254.169.254/latest/meta-data/"]
URL_PARAM_PATHS = ["/api/v1/webhooks", "/api/v1/import", "/api/v1/fetch", "/api/v1/preview"]


@register
class SSRFPlaybook(BasePlaybook):
    vuln_type = "SSRF"
    description = "Test if URL parameters are passed directly to server-side HTTP requests"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        password = "Pr0be#Pass!"
        email = "ssrf-probe@cyberforge.io"

        await probe.post(f"{target_url}/api/v1/auth/register", json={"email": email, "password": password})
        r_login = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email, "password": password})
        if r_login.status_code != 200:
            return None
        token = _json.loads(r_login.response_body).get("access_token", "")
        headers = {"Authorization": f"Bearer {token}"}

        for path in URL_PARAM_PATHS:
            for ssrf_url in SSRF_URLS:
                r = await probe.post(
                    f"{target_url}{path}",
                    json={"url": ssrf_url, "callback_url": ssrf_url, "webhook_url": ssrf_url},
                    headers=headers,
                )
                if r.status_code not in (400, 404, 422, 429):
                    return Finding(
                        vuln_type="SSRF",
                        confidence=0.80,
                        evidence=f"POST {path} with url={ssrf_url} returned {r.status_code} (non-blocking). SSRF possible.",
                        request_log=r.to_log(),
                    )
        return None
