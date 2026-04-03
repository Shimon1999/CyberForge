import pytest
from unittest.mock import AsyncMock
import app.shared.llm as llm_module
from app.modules.generator.domain_customizer import DomainCustomizer
from app.shared.llm import set_llm_provider, LLMProvider

FINTECH_META = {
    "app_type": "fintech",
    "entities": {"primary": "Account", "secondary": "Transaction", "user": "User"},
    "domain_description": "A banking API",
}

BASE_FILES = {
    "routes.py": "class Account:\n    pass\n# CF_INJECT: bola\n",
    "models.py": "class Account:\n    balance: float\n",
}


class MockLLM(LLMProvider):
    def __init__(self, response: str):
        self._response = response

    async def complete(self, prompt: str, *, system: str = "") -> str:
        return self._response


@pytest.fixture(autouse=True)
def reset_llm():
    yield
    llm_module._provider = None


@pytest.mark.asyncio
async def test_customizer_applies_llm_output():
    mock_response = '{"routes.py": "class Patient:\\n    pass\\n# CF_INJECT: bola\\n", "models.py": "class Patient:\\n    insurance_id: str\\n"}'
    set_llm_provider(MockLLM(mock_response))

    customizer = DomainCustomizer()
    result = await customizer.customize(base_files=BASE_FILES, meta=FINTECH_META)

    assert "Patient" in result["routes.py"]
    assert "# CF_INJECT: bola" in result["routes.py"]


@pytest.mark.asyncio
async def test_cf_inject_markers_always_preserved():
    # Even if LLM accidentally removes a marker, customizer restores it
    mock_response = '{"routes.py": "class Patient:\\n    pass\\n", "models.py": "class Patient:\\n    pass\\n"}'
    set_llm_provider(MockLLM(mock_response))

    customizer = DomainCustomizer()
    result = await customizer.customize(base_files=BASE_FILES, meta=FINTECH_META)

    assert "# CF_INJECT: bola" in result["routes.py"]


@pytest.mark.asyncio
async def test_invalid_json_falls_back_to_original():
    set_llm_provider(MockLLM("not valid json"))

    customizer = DomainCustomizer()
    result = await customizer.customize(base_files=BASE_FILES, meta=FINTECH_META)

    assert result == BASE_FILES
