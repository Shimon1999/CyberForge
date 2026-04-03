import pytest
from unittest.mock import AsyncMock, patch
import app.shared.llm as llm_module
from app.shared.llm import get_llm_provider, set_llm_provider, LLMProvider
from app.config import settings


@pytest.fixture(autouse=True)
def reset_llm_provider():
    yield
    llm_module._provider = None


def test_get_llm_provider_returns_provider():
    class MockProvider(LLMProvider):
        async def complete(self, prompt: str, *, system: str = "") -> str:
            return ""
    set_llm_provider(MockProvider())
    provider = get_llm_provider()
    assert isinstance(provider, LLMProvider)


@pytest.mark.asyncio
async def test_provider_complete_calls_claude():
    with patch.object(settings, "anthropic_api_key", "test-key-fake"):
        provider = get_llm_provider()

    mock_response = AsyncMock()
    mock_response.content = [AsyncMock(text='{"result": "ok"}')]

    with patch.object(provider._client.messages, "create", new=AsyncMock(return_value=mock_response)):
        result = await provider.complete("say hello", system="you are helpful")

    assert result == '{"result": "ok"}'
