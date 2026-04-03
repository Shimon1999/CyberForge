import json
import re
from app.shared.llm import get_llm_provider

MARKER_RE = re.compile(r"#\s*CF_INJECT:\s*\w+")

SYSTEM_PROMPT = """\
You are a code customizer. You receive Python source files for a web API and a target domain description.
Your job is to rename entities, field names, and user-facing strings to match the target domain.

STRICT RULES:
1. Return ONLY a JSON object: {"filename": "full_file_content", ...} — no markdown, no explanation
2. Preserve ALL lines matching: # CF_INJECT: <word>  — do NOT remove or modify them
3. Do NOT change function signatures, argument names, import statements, or SQLAlchemy column names
4. Do NOT add new imports or functions
5. Rename: class names, variable names, route path strings, error message strings, docstrings, comments
"""


class DomainCustomizer:
    async def customize(self, base_files: dict[str, str], meta: dict) -> dict[str, str]:
        """
        Call LLM to rename entities in base_files to match meta domain.
        Returns updated {filename: content} dict.
        Falls back to original files if LLM output is invalid JSON.
        Always restores any CF_INJECT markers the LLM may have dropped.
        """
        original_markers: dict[str, list[str]] = {}
        for fname, content in base_files.items():
            original_markers[fname] = MARKER_RE.findall(content)

        files_json = json.dumps(base_files, indent=2)
        prompt = (
            f"Domain: {meta['domain_description']}\n"
            f"Entity mapping: {json.dumps(meta['entities'])}\n\n"
            f"Source files:\n{files_json}"
        )

        llm = get_llm_provider()
        try:
            raw = await llm.complete(prompt, system=SYSTEM_PROMPT)
            result: dict[str, str] = json.loads(raw)
        except Exception:
            return base_files

        if set(result.keys()) != set(base_files.keys()):
            return base_files

        for fname, markers in original_markers.items():
            if fname not in result:
                continue
            content = result[fname]
            for marker in markers:
                if marker not in content:
                    content = content.rstrip("\n") + f"\n{marker}\n"
            result[fname] = content

        return result
