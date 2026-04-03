import re
from dataclasses import dataclass

MARKER_RE = re.compile(r"^(\s*)# CF_INJECT: (\w+)\s*$")


@dataclass
class InjectionResult:
    vuln_type: str
    file_path: str
    line_number: int     # 1-based, first line of injected snippet
    code_snippet: str    # first 5 lines of the snippet


class VulnInjector:
    def inject(
        self,
        files: dict[str, str],
        vuln_snippets: dict[str, str],
    ) -> tuple[list[InjectionResult], dict[str, str]]:
        results: list[InjectionResult] = []
        patched: dict[str, str] = {}

        for filename, content in files.items():
            lines = content.splitlines(keepends=True)
            new_lines: list[str] = []
            line_offset = 0

            for i, line in enumerate(lines):
                m = MARKER_RE.match(line)
                if m:
                    vuln_id = m.group(2).lower()
                    if vuln_id not in vuln_snippets:
                        new_lines.append(line)
                        continue

                    snippet = vuln_snippets[vuln_id]
                    snippet_lines = snippet.splitlines(keepends=True)
                    if snippet_lines and not snippet_lines[-1].endswith("\n"):
                        snippet_lines[-1] += "\n"

                    injection_line_number = i + 1 + line_offset
                    new_lines.extend(snippet_lines)
                    line_offset += len(snippet_lines) - 1

                    first_five = "".join(snippet_lines[:5])
                    results.append(InjectionResult(
                        vuln_type=vuln_id.upper(),
                        file_path=filename,
                        line_number=injection_line_number,
                        code_snippet=first_five,
                    ))
                else:
                    new_lines.append(line)

            patched[filename] = "".join(new_lines)

        return results, patched
