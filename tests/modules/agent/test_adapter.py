import pytest
from app.modules.agent.adapter import PayloadAdapter
from app.shared.llm import set_llm_provider, LLMProvider


class MockLLM(LLMProvider):
    async def complete(self, prompt: str, *, system: str = "") -> str:
        return '{"payloads": [{"email": "a@b.com"}], "target_route": "/api/v1/accounts"}'


@pytest.mark.asyncio
async def test_adapter_returns_parsed_dict():
    set_llm_provider(MockLLM())
    adapter = PayloadAdapter()
    result = await adapter.adapt("BOLA", {
        "app_type": "fintech",
        "discovered_routes": ["/api/v1/accounts"],
        "discovered_fields": ["email", "password"],
    })
    assert "payloads" in result
    assert "target_route" in result
