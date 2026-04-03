import json
from dataclasses import dataclass
from pathlib import Path


class TemplateNotFoundError(Exception):
    pass


@dataclass
class LoadedTemplate:
    meta: dict
    base_files: dict[str, str]    # filename -> content
    vuln_snippets: dict[str, str]  # vuln_id -> snippet content


class TemplateLoader:
    def __init__(self, templates_dir: Path) -> None:
        self._dir = templates_dir

    def _app_dir(self, app_type: str) -> Path:
        d = self._dir / app_type
        if not d.exists():
            raise TemplateNotFoundError(f"No template for app_type={app_type!r}")
        return d

    def load_meta(self, app_type: str) -> dict:
        path = self._app_dir(app_type) / "meta.json"
        return json.loads(path.read_text())

    def load_base_files(self, app_type: str) -> dict[str, str]:
        base_dir = self._app_dir(app_type) / "base"
        return {f.name: f.read_text() for f in base_dir.glob("*.py")}

    def load_vuln_snippet(self, app_type: str, vuln_id: str) -> str | None:
        path = self._app_dir(app_type) / "vulns" / f"{vuln_id}.py"
        if not path.exists():
            return None
        return path.read_text()

    def load(self, app_type: str, vuln_ids: list[str]) -> LoadedTemplate:
        meta = self.load_meta(app_type)
        base_files = self.load_base_files(app_type)
        vuln_snippets = {}
        for vid in vuln_ids:
            snippet = self.load_vuln_snippet(app_type, vid)
            if snippet is not None:
                vuln_snippets[vid] = snippet
        return LoadedTemplate(meta=meta, base_files=base_files, vuln_snippets=vuln_snippets)
