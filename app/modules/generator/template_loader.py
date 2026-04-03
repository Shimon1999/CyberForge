import json
from dataclasses import dataclass
from pathlib import Path

from app.shared.exceptions import NotFoundError


class TemplateNotFoundError(NotFoundError):
    def __init__(self, detail: str = "Template not found"):
        super().__init__(detail)


@dataclass
class LoadedTemplate:
    meta: dict
    base_files: dict[str, str]    # filename -> content
    vuln_snippets: dict[str, str]  # vuln_id -> snippet content


class TemplateLoader:
    def __init__(self, templates_dir: Path) -> None:
        self._dir = templates_dir

    def _app_dir(self, app_type: str) -> Path:
        resolved = (self._dir / app_type).resolve()
        if not resolved.is_relative_to(self._dir.resolve()):
            raise ValueError(f"Invalid app_type: {app_type}")
        if not resolved.exists():
            raise TemplateNotFoundError(f"No template for app_type={app_type!r}")
        return resolved

    def load_meta(self, app_type: str) -> dict:
        path = self._app_dir(app_type) / "meta.json"
        return json.loads(path.read_text())

    def load_base_files(self, app_type: str) -> dict[str, str]:
        base_dir = self._app_dir(app_type) / "base"
        return {f.name: f.read_text() for f in base_dir.glob("*.py")}

    def load_vuln_snippet(self, app_type: str, vuln_id: str) -> str:
        app_dir = self._app_dir(app_type)
        vulns_dir = app_dir / "vulns"
        resolved_vuln = (vulns_dir / f"{vuln_id}.py").resolve()
        if not resolved_vuln.is_relative_to(vulns_dir.resolve()):
            raise ValueError(f"Invalid vuln_id: {vuln_id}")
        if not resolved_vuln.exists():
            raise TemplateNotFoundError(
                f"No snippet for vuln_id={vuln_id!r} in app_type={app_type!r}"
            )
        return resolved_vuln.read_text()

    def load(self, app_type: str, vuln_ids: list[str]) -> LoadedTemplate:
        meta = self.load_meta(app_type)
        base_files = self.load_base_files(app_type)
        vuln_snippets = {}
        for vid in vuln_ids:
            vuln_snippets[vid] = self.load_vuln_snippet(app_type, vid)
        return LoadedTemplate(meta=meta, base_files=base_files, vuln_snippets=vuln_snippets)
