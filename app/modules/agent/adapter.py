import json
import logging

from app.shared.llm import get_llm_provider

logger = logging.getLogger(__name__)

_ADAPTER_PROMPT = """\
You are helping a penetration test against a {app_type} REST API.

Discovered API routes:
{routes}

Discovered request fields:
{fields}

Generate realistic probe values for a {playbook_type} attack technique.
Reply with valid JSON only — no explanation, no markdown:
{{"payloads": [{{...}}], "target_route": "<most relevant route>"}}
"""


class PayloadAdapter:
    async def adapt(self, playbook_type: str, context: dict) -> dict:
        """Call LLM to generate app-specific payloads for a playbook type."""
        prompt = _ADAPTER_PROMPT.format(
            app_type=context.get("app_type", "unknown"),
            routes="\n".join(context.get("discovered_routes", [])),
            fields=", ".join(context.get("discovered_fields", [])),
            playbook_type=playbook_type,
        )
        llm = get_llm_provider()
        try:
            raw = await llm.complete(prompt)
            raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(raw)
        except Exception as exc:
            logger.warning("PayloadAdapter LLM call failed: %s", exc)
            return {"payloads": [], "target_route": None}
