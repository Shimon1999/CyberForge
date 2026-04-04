import json as _json

from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe


@register
class ResourceConsumptionPlaybook(BasePlaybook):
    vuln_type = "NO_PAGINATION"
    description = "Test if list endpoints return entire table without pagination"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        password = "Pr0be#Pass!"
        email = "pagination-probe@cyberforge.io"

        await probe.post(f"{target_url}/api/v1/auth/register", json={"email": email, "password": password})
        r_login = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email, "password": password})
        if r_login.status_code != 200:
            return None
        token = _json.loads(r_login.response_body).get("access_token", "")
        headers = {"Authorization": f"Bearer {token}"}

        routes = context.get("discovered_routes", [])
        list_routes = [r for r in routes if not any(x in r for x in ["{", "login", "register", "auth"])]

        for route in list_routes[:3]:
            r = await probe.get(f"{target_url}{route}", headers=headers)
            if r.status_code == 200:
                try:
                    data = _json.loads(r.response_body)
                    items = data if isinstance(data, list) else data.get("items", data.get("data", []))
                    if isinstance(items, list) and len(items) > 50:
                        return Finding(
                            vuln_type="NO_PAGINATION",
                            confidence=0.80,
                            evidence=f"GET {route} returned {len(items)} items with no pagination params.",
                            request_log=r.to_log(),
                        )
                except Exception:
                    pass
        return None
