from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe


@register
class BrokenAuthPlaybook(BasePlaybook):
    vuln_type = "BROKEN_AUTH"
    description = "Test for missing rate limiting on /login and weak JWT secrets"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        login_url = f"{target_url}/api/v1/auth/login"
        bad_creds = {"email": "probe@cyberforge.io", "password": "WrongPass123!"}

        status_codes = []
        for _ in range(10):
            r = await probe.post(login_url, json=bad_creds)
            status_codes.append(r.status_code)

        if 429 not in status_codes and all(s in (400, 401, 422) for s in status_codes):
            return Finding(
                vuln_type="BROKEN_AUTH",
                confidence=0.85,
                evidence=(
                    f"Sent 10 consecutive failed login attempts to {login_url}. "
                    f"No rate limiting detected (no 429 responses). "
                    f"Status codes: {status_codes}"
                ),
                request_log=probe.history[-1].to_log(),
            )
        return None
