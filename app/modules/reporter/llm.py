import logging

from app.shared.llm import get_llm_provider

logger = logging.getLogger(__name__)

_REMEDIATION_PROMPT = """\
You are a security engineer writing remediation guidance.

Vulnerable code ({vuln_type}):
```
{code_snippet}
```

Hint: {remediation_hint}

Write a concise unified diff (before/after) showing exactly how to fix this vulnerability.
Use - for lines to remove and + for lines to add.
Show only the changed lines plus 2 lines of context above and below.
Return ONLY the diff, no explanation, no markdown fences.
"""


async def generate_remediation_diff(
    code_snippet: str,
    vuln_type: str,
    remediation_hint: str,
) -> str:
    llm = get_llm_provider()
    raw = await llm.complete(
        _REMEDIATION_PROMPT.format(
            vuln_type=vuln_type,
            code_snippet=code_snippet,
            remediation_hint=remediation_hint,
        )
    )
    return raw.strip().removeprefix("```diff").removeprefix("```").removesuffix("```").strip()
