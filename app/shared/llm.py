from abc import ABC, abstractmethod
import anthropic
from app.config import settings


class LLMProvider(ABC):
    @abstractmethod
    async def complete(self, prompt: str, *, system: str = "") -> str: ...


class ClaudeProvider(LLMProvider):
    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    async def complete(self, prompt: str, *, system: str = "") -> str:
        msg = await self._client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=8096,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text


_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _provider
    if _provider is None:
        _provider = ClaudeProvider()
    return _provider


def set_llm_provider(provider: LLMProvider) -> None:
    """For testing — replace the global provider with a mock."""
    global _provider
    _provider = provider
