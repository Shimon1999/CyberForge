import pytest
from pathlib import Path
from app.modules.generator.template_loader import TemplateLoader, TemplateNotFoundError


TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "templates"


def test_load_meta_fintech():
    loader = TemplateLoader(TEMPLATES_DIR)
    meta = loader.load_meta("fintech")
    assert meta["app_type"] == "fintech"
    assert "entities" in meta
    assert "seed_data" in meta


def test_load_base_files_fintech():
    loader = TemplateLoader(TEMPLATES_DIR)
    files = loader.load_base_files("fintech")
    assert "routes.py" in files
    assert "# CF_INJECT" in files["routes.py"]


def test_load_vuln_snippet_bola():
    loader = TemplateLoader(TEMPLATES_DIR)
    snippet = loader.load_vuln_snippet("fintech", "bola")
    assert "VULNERABLE" in snippet
    assert "BOLA" in snippet


def test_unknown_app_type_raises():
    loader = TemplateLoader(TEMPLATES_DIR)
    with pytest.raises(TemplateNotFoundError):
        loader.load_meta("nonexistent")


def test_unknown_vuln_returns_none():
    loader = TemplateLoader(TEMPLATES_DIR)
    snippet = loader.load_vuln_snippet("fintech", "nonexistent_vuln")
    assert snippet is None
