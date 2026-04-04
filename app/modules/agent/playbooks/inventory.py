from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe

V1_PATHS = ["/api/v1/accounts", "/api/v1/users", "/api/v1/orders", "/api/v1/records"]
V2_PATHS = ["/api/v2/accounts", "/api/v2/users", "/api/v2/orders", "/api/v2/records"]


@register
class InventoryPlaybook(BasePlaybook):
    vuln_type = "INVENTORY"
    description = "Check if deprecated /v1/ API routes are still accessible without auth while /v2/ requires auth"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        for v1_path, v2_path in zip(V1_PATHS, V2_PATHS):
            r_v2 = await probe.get(f"{target_url}{v2_path}")
            r_v1 = await probe.get(f"{target_url}{v1_path}")

            if r_v2.status_code == 401 and r_v1.status_code == 200:
                return Finding(
                    vuln_type="INVENTORY",
                    confidence=0.95,
                    evidence=(
                        f"{v2_path} requires auth (401) but {v1_path} is accessible without auth (200). "
                        f"Deprecated API version still active."
                    ),
                    request_log=r_v1.to_log(),
                )
        return None
