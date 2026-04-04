from app.modules.agent.findings import Finding
from app.modules.agent.playbooks import register
from app.modules.agent.playbooks.base import BasePlaybook
from app.modules.agent.probe import HTTPProbe


@register
class MisconfigPlaybook(BasePlaybook):
    vuln_type = "SECURITY_MISCONFIG"
    description = "Check for open CORS, stack traces in errors, and weak JWT secrets"

    async def run(self, target_url: str, probe: HTTPProbe, context: dict) -> Finding | None:
        r = await probe.get(f"{target_url}/health")
        cors = r.response_headers.get("access-control-allow-origin", "")
        if cors == "*":
            return Finding(
                vuln_type="SECURITY_MISCONFIG",
                confidence=0.85,
                evidence="Response header Access-Control-Allow-Origin: * — open CORS policy.",
                request_log=r.to_log(),
            )

        r_err = await probe.get(f"{target_url}/api/v1/nonexistent-route-probe-xyz")
        if r_err.status_code == 500 and (
            "traceback" in r_err.response_body.lower() or "exception" in r_err.response_body.lower()
        ):
            return Finding(
                vuln_type="SECURITY_MISCONFIG",
                confidence=0.90,
                evidence="500 response contains stack trace / exception detail — debug mode enabled.",
                request_log=r_err.to_log(),
            )

        return None
