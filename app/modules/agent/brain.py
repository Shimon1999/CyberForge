import json
import logging

from app.shared.llm import get_llm_provider

logger = logging.getLogger(__name__)

_BRAIN_SYSTEM = (
    "You are an autonomous penetration tester. You reason from HTTP observations only. "
    "You never use OWASP category names or security tool names. "
    "You reply with valid JSON only."
)

_BRAIN_PROMPT = """\
You are attacking a {app_type} REST API at {target_url}.
You have no prior knowledge of what vulnerabilities may be present.

What you have observed so far:
{observations}

User hints (if any):
{hints}

Based on your observations, what should you probe next?
Think like a real attacker — reason from what you have seen, not from a checklist.

Reply with valid JSON only:
{{"reasoning": "<what you observed and why this is your next move>", "attack_intent": "<describe the attack technique in plain English>", "done": false}}

If you believe you have exhausted all interesting attack surfaces, set "done": true and omit "attack_intent".
"""

# Keyword-based intent router — maps natural language intent → vuln_type
# Brain never sees these mappings; they live here in the platform layer only.
_INTENT_RULES: list[tuple[list[str], str]] = [
    (["another user", "other user", "different user", "cross-user", "access.*id", "resource.*id"], "BOLA"),
    (["rate limit", "brute.?force", "login.*repeat", "lockout", "password.*attempt", "weak.*secret", "jwt.*secret"], "BROKEN_AUTH"),
    (["admin.*field", "privileged.*field", "role.*assign", "mass.*assign", "extra.*field", "is_admin"], "MASS_ASSIGNMENT"),
    (["pagination", "full.*table", "no.*limit", "all.*records", "entire.*dataset"], "NO_PAGINATION"),
    (["admin.*endpoint", "admin.*route", "internal.*route", "manage.*endpoint", "privilege.*escalat"], "BROKEN_FUNC_AUTH"),
    (["coupon", "promo", "voucher", "redeem.*repeat", "abuse.*flow", "unlimited.*redeem"], "ABUSE_FLOW"),
    (["internal.*url", "server.*request", "ssrf", "localhost", "127\\.0\\.0\\.1", "169\\.254"], "SSRF"),
    (["cors", "stack.*trace", "debug.*mode", "error.*detail", "misconfigur", "open.*cors"], "SECURITY_MISCONFIG"),
    (["v1.*v2", "deprecated.*api", "old.*version", "api.*version", "version.*bypass"], "INVENTORY"),
    (["sql.*inject", "search.*inject", "input.*sql", "query.*inject", "unsanitized"], "UNSAFE_API"),
]


def route_intent(attack_intent: str) -> str | None:
    """Map a plain-English attack intent to a vuln_type. Returns None if no match."""
    import re
    intent_lower = attack_intent.lower()
    for keywords, vuln_type in _INTENT_RULES:
        for kw in keywords:
            if re.search(kw, intent_lower):
                return vuln_type
    return None


class OrchestratorBrain:
    async def decide(
        self,
        observations: list[str],
        hints: list[str],
        target_url: str,
        app_type: str,
    ) -> dict:
        """
        Returns dict with keys: reasoning, attack_intent (optional), done.
        Never mentions OWASP categories or playbook names.
        """
        obs_text = "\n".join(f"- {o}" for o in observations) if observations else "- No observations yet."
        hints_text = "\n".join(f"- {h}" for h in hints) if hints else "None"

        prompt = _BRAIN_PROMPT.format(
            app_type=app_type,
            target_url=target_url,
            observations=obs_text,
            hints=hints_text,
        )
        llm = get_llm_provider()
        try:
            raw = await llm.complete(prompt, system=_BRAIN_SYSTEM)
            raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(raw)
        except Exception as exc:
            logger.warning("OrchestratorBrain LLM failed: %s", exc)
            # Fallback: declare done to avoid infinite loop
            return {"reasoning": "LLM error — stopping", "done": True}
