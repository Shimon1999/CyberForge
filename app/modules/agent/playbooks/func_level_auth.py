import json as _json

from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe

ADMIN_PATHS = ["/api/v1/admin/users", "/api/v1/admin", "/api/v1/internal/users", "/api/v1/manage/users"]


@register
class FuncLevelAuthPlaybook(BasePlaybook):
    vuln_type = "BROKEN_FUNC_AUTH"
    description = "Test if admin/internal endpoints are accessible to regular users"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        password = "Pr0be#Pass!"
        email = "funcauth-probe@cyberforge.io"

        await probe.post(f"{target_url}/api/v1/auth/register", json={"email": email, "password": password})
        r_login = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email, "password": password})
        if r_login.status_code != 200:
            return None
        token = _json.loads(r_login.response_body).get("access_token", "")
        headers = {"Authorization": f"Bearer {token}"}

        for path in ADMIN_PATHS:
            r = await probe.get(f"{target_url}{path}", headers=headers)
            if r.status_code == 200:
                return Finding(
                    vuln_type="BROKEN_FUNC_AUTH",
                    confidence=0.95,
                    evidence=f"Regular user accessed admin endpoint {path} — returned 200 OK.",
                    request_log=r.to_log(),
                )
        return None
