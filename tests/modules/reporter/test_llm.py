import pytest
from unittest.mock import AsyncMock

from app.shared.llm import set_llm_provider
from app.modules.reporter.llm import generate_remediation_diff


class _MockLLM:
    def __init__(self, response: str) -> None:
        self._response = response
        self.complete = AsyncMock(return_value=response)


@pytest.mark.asyncio
async def test_generate_remediation_diff_returns_string() -> None:
    mock = _MockLLM("- return db.get(Account, id)\n+ if account.owner_id != user.id: raise 403")
    set_llm_provider(mock)

    result = await generate_remediation_diff(
        code_snippet="return db.get(Account, id)",
        vuln_type="BOLA",
        remediation_hint="Check ownership before returning",
    )

    assert isinstance(result, str)
    assert len(result) > 0
    mock.complete.assert_called_once()


@pytest.mark.asyncio
async def test_strips_markdown_fences() -> None:
    raw = "```diff\n- old line\n+ new line\n```"
    mock = _MockLLM(raw)
    set_llm_provider(mock)

    result = await generate_remediation_diff(
        code_snippet="old line",
        vuln_type="BOLA",
        remediation_hint="fix it",
    )

    assert result == "- old line\n+ new line"
    assert "```" not in result
