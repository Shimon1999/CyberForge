import pytest
from app.modules.agent.brain import OrchestratorBrain, route_intent
from app.shared.llm import set_llm_provider, LLMProvider


class MockBrainLLM(LLMProvider):
    async def complete(self, prompt: str, *, system: str = "") -> str:
        return '{"reasoning": "I see resource IDs in responses. I should try accessing another user resource.", "attack_intent": "try accessing another user account by ID", "done": false}'


@pytest.mark.asyncio
async def test_brain_returns_intent():
    set_llm_provider(MockBrainLLM())
    brain = OrchestratorBrain()
    result = await brain.decide(
        observations=["GET /health returned 200", "GET /api/v1/accounts/1 returned {id: 1, email: ...}"],
        hints=[],
        target_url="http://target",
        app_type="fintech",
    )
    assert result["done"] is False
    assert "attack_intent" in result
    assert "reasoning" in result


def test_intent_router_maps_bola():
    vuln_type = route_intent("try accessing another user account by ID")
    assert vuln_type == "BOLA"


def test_intent_router_maps_broken_auth():
    vuln_type = route_intent("test if login rate limiting exists on the auth endpoint")
    assert vuln_type == "BROKEN_AUTH"


def test_intent_router_returns_none_for_unknown():
    vuln_type = route_intent("do something completely unrelated to security testing xyz")
    assert vuln_type is None
