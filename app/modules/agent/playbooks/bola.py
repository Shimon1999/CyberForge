import json as _json
import re

from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe


@register
class BOLAPlaybook(BasePlaybook):
    vuln_type = "BOLA"
    description = "Test if authenticated users can access other users' resources by ID (BOLA)"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        routes = context.get("discovered_routes", [])

        resource_base = self._find_resource_route(routes)
        if not resource_base:
            resource_base = "/api/v1/accounts"

        email_a = "bola-a-probe@cyberforge.io"
        email_b = "bola-b-probe@cyberforge.io"
        password = "Pr0be#Pass!"

        for email in (email_a, email_b):
            await probe.post(f"{target_url}/api/v1/auth/register", json={"email": email, "password": password})

        r_a = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email_a, "password": password})
        if r_a.status_code != 200:
            return None
        token_a = _json.loads(r_a.response_body).get("access_token", "")

        r_create = await probe.post(
            f"{target_url}{resource_base}",
            json={"name": "probe-resource", "amount": 100},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        if r_create.status_code not in (200, 201):
            return None
        resource_data = _json.loads(r_create.response_body)
        resource_id = resource_data.get("id")
        if not resource_id:
            return None

        r_b = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email_b, "password": password})
        if r_b.status_code != 200:
            return None
        token_b = _json.loads(r_b.response_body).get("access_token", "")

        r_access = await probe.get(
            f"{target_url}{resource_base}/{resource_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )

        if r_access.status_code == 200:
            return Finding(
                vuln_type="BOLA",
                confidence=0.95,
                evidence=(
                    f"User B accessed User A's resource (ID={resource_id}) at "
                    f"{resource_base}/{resource_id} — returned 200 OK. "
                    f"No ownership check enforced."
                ),
                request_log=r_access.to_log(),
            )
        return None

    def _find_resource_route(self, routes: list[str]) -> str | None:
        for route in routes:
            if re.search(r"/api/v\d+/\w+$", route) and "{" not in route:
                return route
        return None
