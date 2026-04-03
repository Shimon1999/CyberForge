import pytest
from unittest.mock import AsyncMock, patch
from app.shared.llm import get_llm_provider, LLMProvider


def test_get_llm_provider_returns_provider():
    provider = get_llm_provider()
    assert isinstance(provider, LLMProvider)


@pytest.mark.asyncio
async def test_provider_complete_calls_claude():
    provider = get_llm_provider()
    mock_response = AsyncMock()
    mock_response.content = [AsyncMock(text='{"result": "ok"}')]

    with patch.object(provider._client.messages, "create", new=AsyncMock(return_value=mock_response)):
        result = await provider.complete("say hello", system="you are helpful")

    assert result == '{"result": "ok"}'
