import json
import pytest
from pathlib import Path
from app.modules.generator.template_loader import TemplateLoader, TemplateNotFoundError

META = {"app_type": "fakeapp", "entities": ["User"], "seed_data": []}
BASE_ROUTES = "# CF_INJECT: bola\npass\n"
BOLA_SNIPPET = "# VULNERABLE: no ownership check (API1 - BOLA)\nreturn acct\n"


@pytest.fixture
def fake_templates(tmp_path: Path) -> Path:
    app_dir = tmp_path / "fakeapp"
    (app_dir / "base").mkdir(parents=True)
    (app_dir / "vulns").mkdir(parents=True)
    (app_dir / "meta.json").write_text(json.dumps(META))
    (app_dir / "base" / "routes.py").write_text(BASE_ROUTES)
    (app_dir / "vulns" / "bola.py").write_text(BOLA_SNIPPET)
    return tmp_path


def test_load_returns_loaded_template(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    result = loader.load("fakeapp", ["bola"])
    assert result.meta["app_type"] == "fakeapp"
    assert "routes.py" in result.base_files
    assert "# CF_INJECT" in result.base_files["routes.py"]
    assert "bola" in result.vuln_snippets
    assert "VULNERABLE" in result.vuln_snippets["bola"]


def test_load_meta(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    meta = loader.load_meta("fakeapp")
    assert meta["app_type"] == "fakeapp"
    assert "entities" in meta
    assert "seed_data" in meta


def test_load_base_files(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    files = loader.load_base_files("fakeapp")
    assert "routes.py" in files
    assert "# CF_INJECT" in files["routes.py"]


def test_load_vuln_snippet(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    snippet = loader.load_vuln_snippet("fakeapp", "bola")
    assert "VULNERABLE" in snippet
    assert "BOLA" in snippet


def test_unknown_app_type_raises(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    with pytest.raises(TemplateNotFoundError):
        loader.load_meta("nonexistent")


def test_missing_snippet_raises(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    with pytest.raises(TemplateNotFoundError):
        loader.load_vuln_snippet("fakeapp", "nonexistent_vuln")


def test_load_with_missing_snippet_raises(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    with pytest.raises(TemplateNotFoundError):
        loader.load("fakeapp", ["bola", "nonexistent_vuln"])


def test_path_traversal_app_type_raises(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    with pytest.raises(ValueError):
        loader.load_meta("../evil")


def test_path_traversal_vuln_id_raises(fake_templates: Path):
    loader = TemplateLoader(fake_templates)
    with pytest.raises(ValueError):
        loader.load_vuln_snippet("fakeapp", "../evil")
