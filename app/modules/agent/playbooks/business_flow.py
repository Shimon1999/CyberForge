import json as _json

from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe

REDEEM_PATHS = ["/api/v1/promotions/redeem", "/api/v1/coupons/apply", "/api/v1/vouchers/use"]


@register
class BusinessFlowPlaybook(BasePlaybook):
    vuln_type = "ABUSE_FLOW"
    description = "Test if promotion/coupon endpoints can be abused with repeated redemptions"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        password = "Pr0be#Pass!"
        email = "bizflow-probe@cyberforge.io"

        await probe.post(f"{target_url}/api/v1/auth/register", json={"email": email, "password": password})
        r_login = await probe.post(f"{target_url}/api/v1/auth/login", json={"email": email, "password": password})
        if r_login.status_code != 200:
            return None
        token = _json.loads(r_login.response_body).get("access_token", "")
        headers = {"Authorization": f"Bearer {token}"}

        for path in REDEEM_PATHS:
            successes = 0
            for _ in range(5):
                r = await probe.post(f"{target_url}{path}", json={"code": "PROBE10OFF"}, headers=headers)
                if r.status_code in (200, 201):
                    successes += 1

            if successes >= 3:
                return Finding(
                    vuln_type="ABUSE_FLOW",
                    confidence=0.90,
                    evidence=f"Applied same promo code to {path} {successes}/5 times — no per-user limit enforced.",
                    request_log=probe.history[-1].to_log(),
                )
        return None
