import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.environment import VulnerabilityManifest
from app.modules.generator.vuln_injector import InjectionResult

VULN_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "BOLA": (
        "No ownership check on resource endpoint — any authenticated user can access any resource by ID",
        "Verify resource.owner_id == current_user.id before returning",
    ),
    "BROKEN_AUTH": (
        "No rate limiting on /login, weak JWT secret, token never expires",
        "Add rate limiting, use a strong random secret, set token expiry",
    ),
    "MASS_ASSIGNMENT": (
        "Mass assignment on update endpoint returns full object including sensitive fields",
        "Use an explicit allowlist of updatable fields; return a safe response schema",
    ),
    "NO_PAGINATION": (
        "No pagination on list endpoints; returns entire table",
        "Add limit/offset params with a max page size of 100",
    ),
    "BROKEN_FUNC_AUTH": (
        "Admin endpoint accessible by regular users — no server-side role check",
        "Check user.is_admin on the server before processing the request",
    ),
    "ABUSE_FLOW": (
        "Unlimited coupon/promotion redemptions per user — no abuse detection",
        "Track redemption count per user+code; enforce a per-user limit",
    ),
    "SSRF": (
        "User-supplied URL passed directly to internal HTTP fetch",
        "Validate URL against an allowlist of trusted domains before fetching",
    ),
    "SECURITY_MISCONFIG": (
        "Debug mode on, verbose stack traces, open CORS (*), weak hardcoded JWT secret",
        "Disable debug in production, restrict CORS origins, use a strong random secret",
    ),
    "INVENTORY": (
        "/v1/ route still active with no authentication alongside /v2/",
        "Retire or require auth on deprecated API versions",
    ),
    "UNSAFE_API": (
        "Third-party response data used in raw SQL query without sanitisation",
        "Use parameterised queries; validate and sanitise all external data before use",
    ),
}


class ManifestWriter:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def write(
        self,
        env_id: uuid.UUID,
        injection_results: list[InjectionResult],
        meta: dict,
    ) -> None:
        for result in injection_results:
            description, remediation = VULN_DESCRIPTIONS.get(
                result.vuln_type,
                (f"{result.vuln_type} vulnerability injected", "Review and fix the vulnerability"),
            )
            row = VulnerabilityManifest(
                env_id=env_id,
                vuln_type=result.vuln_type,
                file_path=result.file_path,
                line_number=result.line_number,
                code_snippet=result.code_snippet,
                description=description,
                remediation_hint=remediation,
            )
            self._db.add(row)
