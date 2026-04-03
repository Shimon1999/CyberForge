import uuid
import pytest
import app.shared.llm as llm_module
from pathlib import Path
from sqlalchemy import select, text

from app.models.environment import Environment, VulnerabilityManifest
from app.modules.generator.service import GeneratorService
from app.shared.llm import LLMProvider, set_llm_provider

TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "templates"


class PassthroughLLM(LLMProvider):
    """Returns files unchanged — simulates LLM passing content through."""
    async def complete(self, prompt: str, *, system: str = "") -> str:
        import json
        import re
        match = re.search(r"Source files:\n(\{.+\})", prompt, re.DOTALL)
        if match:
            return match.group(1)
        return "{}"


@pytest.fixture(autouse=True)
def reset_llm():
    yield
    llm_module._provider = None


async def _insert_org_and_user(db) -> tuple[uuid.UUID, uuid.UUID]:
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": f"Org-{org_id.hex[:6]}", "slug": f"org-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO users (id, email, hashed_password) VALUES (:id, :email, :pw)"
    ), {"id": str(user_id), "email": f"u-{user_id.hex[:8]}@test.io", "pw": "x"})
    await db.commit()
    return org_id, user_id


@pytest.mark.asyncio
async def test_generate_creates_env_and_manifest(db):
    set_llm_provider(PassthroughLLM())
    org_id, user_id = await _insert_org_and_user(db)

    service = GeneratorService(db=db, templates_dir=TEMPLATES_DIR)
    env_id = await service.generate(
        app_type="fintech",
        vuln_types=["BOLA", "BROKEN_AUTH"],
        ttl_minutes=60,
        org_id=org_id,
        user_id=user_id,
    )

    env = await db.get(Environment, env_id)
    assert env is not None
    assert env.status == "COMPLETED"
    assert env.source_bundle_path is not None
    assert env.postman_collection is not None

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()
    assert len(rows) == 2
    vuln_types = {r.vuln_type for r in rows}
    assert "BOLA" in vuln_types
    assert "BROKEN_AUTH" in vuln_types


@pytest.mark.asyncio
async def test_generate_sets_error_on_failure(db):
    # Use an invalid app_type to trigger TemplateNotFoundError before the LLM call
    set_llm_provider(PassthroughLLM())
    org_id, user_id = await _insert_org_and_user(db)

    service = GeneratorService(db=db, templates_dir=TEMPLATES_DIR)
    env_id = await service.generate(
        app_type="nonexistent_app_type",
        vuln_types=["BOLA"],
        ttl_minutes=60,
        org_id=org_id,
        user_id=user_id,
    )

    env = await db.get(Environment, env_id)
    assert env.status == "ERROR"
    assert env.error_message is not None
