import pytest
from app.modules.generator.vuln_injector import VulnInjector, InjectionResult

CLEAN_FILE = """\
@router.get("/accounts/{account_id}")
async def get_account(account_id: str):
    # CF_INJECT: bola
    acct = await db.get(Account, account_id)
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403)
    return acct
"""

SNIPPET = """\
    # VULNERABLE: no ownership check (API1 - BOLA)
    acct = await db.get(Account, account_id)
    return acct
"""


def test_marker_is_replaced():
    injector = VulnInjector()
    results, files = injector.inject(
        files={"routes.py": CLEAN_FILE},
        vuln_snippets={"bola": SNIPPET},
    )
    assert "# CF_INJECT: bola" not in files["routes.py"]
    assert "VULNERABLE" in files["routes.py"]


def test_injection_result_line_number():
    injector = VulnInjector()
    results, files = injector.inject(
        files={"routes.py": CLEAN_FILE},
        vuln_snippets={"bola": SNIPPET},
    )
    assert len(results) == 1
    r = results[0]
    assert r.vuln_type == "BOLA"
    assert r.file_path == "routes.py"
    assert r.line_number == 3


def test_file_without_marker_is_unchanged():
    injector = VulnInjector()
    other_file = "# no markers here\nclass Foo: pass\n"
    _, files = injector.inject(
        files={"other.py": other_file},
        vuln_snippets={"bola": SNIPPET},
    )
    assert files["other.py"] == other_file


def test_unknown_vuln_skipped():
    injector = VulnInjector()
    results, files = injector.inject(
        files={"routes.py": CLEAN_FILE},
        vuln_snippets={},
    )
    assert results == []
    assert "# CF_INJECT: bola" in files["routes.py"]


def test_multiple_markers_in_one_file():
    two_markers = """\
def a():
    # CF_INJECT: bola
    pass

def b():
    # CF_INJECT: bola
    pass
"""
    injector = VulnInjector()
    results, files = injector.inject(
        files={"routes.py": two_markers},
        vuln_snippets={"bola": SNIPPET},
    )
    assert len(results) == 2
    assert files["routes.py"].count("VULNERABLE") == 2
