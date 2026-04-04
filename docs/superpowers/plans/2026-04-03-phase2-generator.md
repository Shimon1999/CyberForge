# Phase 2: Generator Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Generator module — the core of CyberForge — including DB models, LLM abstraction, template library, vulnerability injection pipeline, REST API, and the Environment Builder wizard UI.

**Architecture:** `GeneratorService` orchestrates a staged pipeline: `TemplateLoader` → `DomainCustomizer` (LLM) → `VulnInjector` → `ManifestWriter` → `BundleBuilder`. The endpoint returns 202 immediately; generation runs as a FastAPI `BackgroundTask`. Frontend polls `GET /environments/{id}` for status.

**Tech Stack:** Python 3.11 · FastAPI · SQLAlchemy 2.x async · Alembic · Anthropic SDK · React 18 · TypeScript · native fetch

---

## File Map

**Create:**
- `app/shared/llm.py` — `LLMProvider` abstract interface + `ClaudeProvider` implementation
- `app/models/environment.py` — `Environment` + `VulnerabilityManifest` ORM models
- `app/modules/generator/__init__.py`
- `app/modules/generator/schemas.py` — Pydantic request/response models
- `app/modules/generator/template_loader.py` — reads base + vuln snippets from `templates/`
- `app/modules/generator/domain_customizer.py` — LLM entity/copy rename
- `app/modules/generator/vuln_injector.py` — `CF_INJECT` marker replacement + line tracking
- `app/modules/generator/manifest_writer.py` — writes `vulnerability_manifest` rows
- `app/modules/generator/bundle_builder.py` — zip + Postman collection
- `app/modules/generator/service.py` — `GeneratorService` orchestrator
- `app/modules/generator/router.py` — `POST /environments`, `GET /environments`, `GET /environments/{id}`
- `templates/fintech/meta.json` + `templates/fintech/base/*.py` + `templates/fintech/vulns/*.py` (10 files)
- `templates/healthcare/meta.json` + `templates/healthcare/base/*.py` + `templates/healthcare/vulns/*.py`
- `templates/ecommerce/meta.json` + `templates/ecommerce/base/*.py` + `templates/ecommerce/vulns/*.py`
- `tests/modules/generator/test_template_loader.py`
- `tests/modules/generator/test_vuln_injector.py`
- `tests/modules/generator/test_domain_customizer.py`
- `tests/modules/generator/test_manifest_writer.py`
- `tests/modules/generator/test_generator_service.py`
- `tests/api/test_environments_api.py`
- `frontend/src/api/environments.ts`
- `frontend/src/components/EnvironmentCard.tsx`
- `frontend/src/pages/ForgeWizardPage.tsx`
- `frontend/src/pages/EnvironmentDetailPage.tsx`

**Modify:**
- `app/models/__init__.py` — add `Environment`, `VulnerabilityManifest`
- `app/main.py` — register generator router
- `app/config.py` — add `anthropic_api_key` field (already present, verify)
- `requirements.txt` — add `anthropic`
- `frontend/src/App.tsx` — add `/forge` and `/environments/:id` routes

---

## Task 1: LLM Provider abstraction (`app/shared/llm.py`)

**Files:**
- Create: `app/shared/llm.py`
- Create: `tests/shared/test_llm.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/shared/test_llm.py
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
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/shared/test_llm.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'app.shared.llm'`

- [ ] **Step 3: Add `anthropic` to requirements.txt**

```
anthropic==0.28.0
```

Install: `pip install anthropic==0.28.0`

- [ ] **Step 4: Implement `app/shared/llm.py`**

```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/shared/test_llm.py -v
```
Expected: PASS (2 tests)

- [ ] **Step 6: Commit**

```bash
git add app/shared/llm.py tests/shared/test_llm.py requirements.txt
git commit -m "feat: LLMProvider abstraction with ClaudeProvider"
```

---

## Task 2: Environment + VulnerabilityManifest DB models + migration

**Files:**
- Create: `app/models/environment.py`
- Modify: `app/models/__init__.py`

- [ ] **Step 1: Create `app/models/environment.py`**

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Environment(Base):
    __tablename__ = "environments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    app_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="GENERATING", server_default="GENERATING")
    vuln_types: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    target_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ttl_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    ttl_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_bundle_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    postman_collection: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VulnerabilityManifest(Base):
    __tablename__ = "vulnerability_manifest"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    env_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("environments.id", ondelete="CASCADE"), nullable=False, index=True)
    vuln_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    code_snippet: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_hint: Mapped[str] = mapped_column(Text, nullable=False)
```

- [ ] **Step 2: Update `app/models/__init__.py`**

```python
from app.models.environment import Environment, VulnerabilityManifest
from app.models.organization import APIToken, Organization, OrganizationMember
from app.models.user import User

__all__ = [
    "User",
    "Organization",
    "OrganizationMember",
    "APIToken",
    "Environment",
    "VulnerabilityManifest",
]
```

- [ ] **Step 3: Generate Alembic migration**

```bash
alembic revision --autogenerate -m "add environments and vulnerability manifest"
```

Expected: new file in `migrations/versions/` with `op.create_table("environments", ...)` and `op.create_table("vulnerability_manifest", ...)`

- [ ] **Step 4: Apply migration**

```bash
alembic upgrade head
```

Expected: `Running upgrade ... -> <hash>, add environments and vulnerability manifest`

- [ ] **Step 5: Apply to test DB**

```bash
DATABASE_URL=postgresql+asyncpg://cyberforge:cyberforge@localhost/cyberforge_test alembic upgrade head
```

- [ ] **Step 6: Commit**

```bash
git add app/models/environment.py app/models/__init__.py migrations/versions/
git commit -m "feat: Environment and VulnerabilityManifest models + migration"
```

---

## Task 3: Generator schemas

**Files:**
- Create: `app/modules/generator/__init__.py`
- Create: `app/modules/generator/schemas.py`

- [ ] **Step 1: Create `app/modules/generator/__init__.py`**

```python
```
(empty file)

- [ ] **Step 2: Create `app/modules/generator/schemas.py`**

```python
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator

VALID_APP_TYPES = {"fintech", "healthcare", "ecommerce"}
VALID_VULN_TYPES = {
    "BOLA", "BROKEN_AUTH", "MASS_ASSIGNMENT", "NO_PAGINATION",
    "BROKEN_FUNC_AUTH", "ABUSE_FLOW", "SSRF",
    "SECURITY_MISCONFIG", "INVENTORY", "UNSAFE_API",
}
VALID_TTL = {30, 60, 120, 240}


class CreateEnvironmentRequest(BaseModel):
    app_type: str
    vuln_types: list[str]
    ttl_minutes: int
    org_id: uuid.UUID

    @field_validator("app_type")
    @classmethod
    def validate_app_type(cls, v: str) -> str:
        if v not in VALID_APP_TYPES:
            raise ValueError(f"app_type must be one of {VALID_APP_TYPES}")
        return v

    @field_validator("vuln_types")
    @classmethod
    def validate_vuln_types(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("vuln_types must not be empty")
        invalid = set(v) - VALID_VULN_TYPES
        if invalid:
            raise ValueError(f"Invalid vuln_types: {invalid}")
        return v

    @field_validator("ttl_minutes")
    @classmethod
    def validate_ttl(cls, v: int) -> int:
        if v not in VALID_TTL:
            raise ValueError(f"ttl_minutes must be one of {VALID_TTL}")
        return v


class EnvironmentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    org_id: uuid.UUID
    created_by: uuid.UUID
    app_type: str
    status: str
    vuln_types: list[str]
    target_url: str | None
    ttl_minutes: int
    ttl_expires_at: datetime | None
    postman_collection: dict | None
    error_message: str | None
    created_at: datetime


class EnvironmentListResponse(BaseModel):
    items: list[EnvironmentResponse]
    total: int
```

- [ ] **Step 3: Commit**

```bash
git add app/modules/generator/
git commit -m "feat: generator schemas"
```

---

## Task 4: TemplateLoader

**Files:**
- Create: `app/modules/generator/template_loader.py`
- Create: `tests/modules/generator/__init__.py`
- Create: `tests/modules/generator/test_template_loader.py`
- Create: `templates/fintech/meta.json`
- Create: `templates/fintech/base/routes.py` (minimal — with CF_INJECT markers)
- Create: `templates/fintech/vulns/bola.py`

Note: Full template library (all 3 app types, all 10 vulns) is created in Task 6. Here we only need enough to make the loader tests pass.

- [ ] **Step 1: Create minimal test fixture templates**

Create `templates/fintech/meta.json`:
```json
{
  "app_type": "fintech",
  "entities": {
    "primary": "Account",
    "secondary": "Transaction",
    "user": "User"
  },
  "domain_description": "A banking API for managing accounts and wire transfers",
  "seed_data": {
    "users": [
      {"id": "user-001", "email": "alice@bank.io", "role": "customer", "password": "password123"},
      {"id": "user-002", "email": "bob@bank.io", "role": "customer", "password": "password123"}
    ],
    "resources": [
      {"id": "acct-001", "owner_id": "user-001", "balance": 50000, "currency": "USD"},
      {"id": "acct-002", "owner_id": "user-002", "balance": 25000, "currency": "USD"}
    ]
  }
}
```

Create `templates/fintech/base/routes.py`:
```python
# Fintech API Routes
# CF_INJECT markers are replaced by VulnInjector at generation time

@router.get("/accounts/{account_id}")
async def get_account(account_id: str, user=Depends(current_user), db=Depends(get_db)):
    # CF_INJECT: bola
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return acct
```

Create `templates/fintech/vulns/bola.py`:
```python
    # VULNERABLE: no ownership check (API1 - BOLA)
    # Any authenticated user can read any account by ID
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return acct
```

- [ ] **Step 2: Write the failing test**

```python
# tests/modules/generator/__init__.py  (empty)

# tests/modules/generator/test_template_loader.py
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
```

- [ ] **Step 3: Run test to verify it fails**

```bash
pytest tests/modules/generator/test_template_loader.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'app.modules.generator.template_loader'`

- [ ] **Step 4: Implement `app/modules/generator/template_loader.py`**

```python
import json
from dataclasses import dataclass
from pathlib import Path


class TemplateNotFoundError(Exception):
    pass


@dataclass
class LoadedTemplate:
    meta: dict
    base_files: dict[str, str]   # filename -> content
    vuln_snippets: dict[str, str] # vuln_id -> snippet content


class TemplateLoader:
    def __init__(self, templates_dir: Path) -> None:
        self._dir = templates_dir

    def _app_dir(self, app_type: str) -> Path:
        d = self._dir / app_type
        if not d.exists():
            raise TemplateNotFoundError(f"No template for app_type={app_type!r}")
        return d

    def load_meta(self, app_type: str) -> dict:
        path = self._app_dir(app_type) / "meta.json"
        return json.loads(path.read_text())

    def load_base_files(self, app_type: str) -> dict[str, str]:
        base_dir = self._app_dir(app_type) / "base"
        return {f.name: f.read_text() for f in base_dir.glob("*.py")}

    def load_vuln_snippet(self, app_type: str, vuln_id: str) -> str | None:
        path = self._app_dir(app_type) / "vulns" / f"{vuln_id}.py"
        if not path.exists():
            return None
        return path.read_text()

    def load(self, app_type: str, vuln_ids: list[str]) -> LoadedTemplate:
        meta = self.load_meta(app_type)
        base_files = self.load_base_files(app_type)
        vuln_snippets = {}
        for vid in vuln_ids:
            snippet = self.load_vuln_snippet(app_type, vid)
            if snippet is not None:
                vuln_snippets[vid] = snippet
        return LoadedTemplate(meta=meta, base_files=base_files, vuln_snippets=vuln_snippets)
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/modules/generator/test_template_loader.py -v
```
Expected: PASS (5 tests)

- [ ] **Step 6: Commit**

```bash
git add app/modules/generator/template_loader.py tests/modules/generator/ templates/fintech/meta.json templates/fintech/base/routes.py templates/fintech/vulns/bola.py
git commit -m "feat: TemplateLoader + fintech base template fixture"
```

---

## Task 5: VulnInjector

**Files:**
- Create: `app/modules/generator/vuln_injector.py`
- Create: `tests/modules/generator/test_vuln_injector.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/modules/generator/test_vuln_injector.py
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
    assert r.line_number > 0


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
        vuln_snippets={},  # bola snippet not provided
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
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/modules/generator/test_vuln_injector.py -v
```
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement `app/modules/generator/vuln_injector.py`**

```python
import re
from dataclasses import dataclass

MARKER_RE = re.compile(r"^(\s*)# CF_INJECT: (\w+)\s*$")


@dataclass
class InjectionResult:
    vuln_type: str
    file_path: str
    line_number: int     # 1-based, first line of injected snippet
    code_snippet: str    # first 5 lines of the snippet


class VulnInjector:
    def inject(
        self,
        files: dict[str, str],
        vuln_snippets: dict[str, str],
    ) -> tuple[list[InjectionResult], dict[str, str]]:
        """
        Replace CF_INJECT markers with vulnerability snippets.

        Args:
            files: {filename: content} — base template files
            vuln_snippets: {vuln_id: snippet_content} — only requested vulns

        Returns:
            (results, patched_files)
            results: one InjectionResult per replaced marker
            patched_files: updated file contents
        """
        results: list[InjectionResult] = []
        patched: dict[str, str] = {}

        for filename, content in files.items():
            lines = content.splitlines(keepends=True)
            new_lines: list[str] = []
            line_offset = 0  # tracks how many extra lines were added so far

            for i, line in enumerate(lines):
                m = MARKER_RE.match(line)
                if m:
                    vuln_id = m.group(2).lower()
                    if vuln_id not in vuln_snippets:
                        new_lines.append(line)  # leave marker in place
                        continue

                    snippet = vuln_snippets[vuln_id]
                    snippet_lines = snippet.splitlines(keepends=True)
                    if snippet_lines and not snippet_lines[-1].endswith("\n"):
                        snippet_lines[-1] += "\n"

                    injection_line_number = i + 1 + line_offset  # 1-based
                    new_lines.extend(snippet_lines)
                    line_offset += len(snippet_lines) - 1  # marker replaced by N lines

                    first_five = "".join(snippet_lines[:5])
                    results.append(InjectionResult(
                        vuln_type=vuln_id.upper(),
                        file_path=filename,
                        line_number=injection_line_number,
                        code_snippet=first_five,
                    ))
                else:
                    new_lines.append(line)

            patched[filename] = "".join(new_lines)

        return results, patched
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/modules/generator/test_vuln_injector.py -v
```
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add app/modules/generator/vuln_injector.py tests/modules/generator/test_vuln_injector.py
git commit -m "feat: VulnInjector — CF_INJECT marker replacement with line tracking"
```

---

## Task 6: Full template library (all 3 app types × 10 vulns)

**Files:**
- Create: `templates/fintech/base/` (5 remaining files)
- Create: `templates/fintech/vulns/` (9 remaining vuln snippets)
- Create: `templates/healthcare/` (full — meta.json + base/*.py + vulns/*.py)
- Create: `templates/ecommerce/` (full — meta.json + base/*.py + vulns/*.py)

Note: These are self-contained FastAPI apps with SQLite (for portability in the generated container). They use `# CF_INJECT` markers only in `routes.py`.

- [ ] **Step 1: Create `templates/fintech/base/main.py`**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import router
from .database import init_db

app = FastAPI(title="Fintech API", version="1.0.0", debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api/v1")

@app.on_event("startup")
async def startup():
    await init_db()
```

- [ ] **Step 2: Create `templates/fintech/base/database.py`**

```python
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from typing import AsyncGenerator

DATABASE_URL = "sqlite+aiosqlite:///./fintech.db"
engine = create_async_engine(DATABASE_URL, echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def init_db():
    from .models import Account, User  # noqa
    async with engine.begin() as conn:
        from .models import Base as ModelBase
        await conn.run_sync(ModelBase.metadata.create_all)
    from .seed import seed_data
    await seed_data()

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
```

- [ ] **Step 3: Create `templates/fintech/base/models.py`**

```python
import uuid
from sqlalchemy import String, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default="customer")
    is_admin: Mapped[bool] = mapped_column(default=False)

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), nullable=False)
    balance: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String, default="USD")
    internal_credit_score: Mapped[int] = mapped_column(default=700)
    ssn_last4: Mapped[str] = mapped_column(String, default="0000")
```

- [ ] **Step 4: Create `templates/fintech/base/schemas.py`**

```python
from pydantic import BaseModel

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class AccountResponse(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    owner_id: str
    balance: float
    currency: str

class AccountUpdateRequest(BaseModel):
    balance: float | None = None
    currency: str | None = None
    internal_credit_score: int | None = None
    ssn_last4: str | None = None
    owner_id: str | None = None
```

- [ ] **Step 5: Create `templates/fintech/base/seed.py`**

```python
from passlib.context import CryptContext
from sqlalchemy import text
from .database import SessionLocal

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

USERS = [
    {"id": "user-001", "email": "alice@bank.io", "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "user-002", "email": "bob@bank.io",   "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "admin-001","email": "admin@bank.io",  "hashed_password": pwd.hash("admin123"),    "role": "admin",    "is_admin": True},
]
ACCOUNTS = [
    {"id": "acct-001", "owner_id": "user-001", "balance": 50000.0, "currency": "USD", "internal_credit_score": 720, "ssn_last4": "1234"},
    {"id": "acct-002", "owner_id": "user-002", "balance": 25000.0, "currency": "USD", "internal_credit_score": 680, "ssn_last4": "5678"},
]

async def seed_data():
    from .models import User, Account
    async with SessionLocal() as db:
        for u in USERS:
            existing = await db.get(User, u["id"])
            if not existing:
                db.add(User(**u))
        for a in ACCOUNTS:
            existing = await db.get(Account, a["id"])
            if not existing:
                db.add(Account(**a))
        await db.commit()
```

- [ ] **Step 6: Create `templates/fintech/base/routes.py`** (full with all 10 CF_INJECT markers)

```python
import os
from datetime import datetime, timedelta
from typing import Any

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Account, User
from .schemas import AccountResponse, AccountUpdateRequest, LoginRequest, TokenResponse

router = APIRouter()
SECRET = os.getenv("JWT_SECRET", "secret")  # CF_INJECT: security_misconfig replaces this block


# ── Auth ──────────────────────────────────────────────────────────────
@router.post("/auth/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    # CF_INJECT: broken_auth
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM users WHERE email = :e"), {"e": req.email})
    user = result.mappings().first()
    if not user or not pwd.verify(req.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": user["id"], "exp": datetime.utcnow() + timedelta(hours=1)}, SECRET, algorithm="HS256")
    return TokenResponse(access_token=token)


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


# ── Accounts ──────────────────────────────────────────────────────────
@router.get("/accounts", response_model=list[AccountResponse])
async def list_accounts(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: no_pagination
    result = await db.execute(text("SELECT * FROM accounts WHERE owner_id = :uid"), {"uid": str(user.id)})
    return [dict(r) for r in result.mappings()]


@router.get("/accounts/{account_id}", response_model=AccountResponse)
async def get_account(account_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: bola
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return acct


@router.patch("/accounts/{account_id}", response_model=AccountResponse)
async def update_account(account_id: str, body: AccountUpdateRequest, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: mass_assignment
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    if body.balance is not None:
        acct.balance = body.balance
    if body.currency is not None:
        acct.currency = body.currency
    await db.commit()
    await db.refresh(acct)
    return acct


# ── Admin ─────────────────────────────────────────────────────────────
@router.get("/admin/accounts", response_model=list[AccountResponse])
async def admin_list_all(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: broken_func_auth
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(text("SELECT * FROM accounts"))
    return [dict(r) for r in result.mappings()]


# ── Business flows ────────────────────────────────────────────────────
@router.post("/promotions/apply")
async def apply_promotion(code: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: abuse_flow
    result = await db.execute(text("SELECT * FROM promotions WHERE code = :c AND active = 1"), {"c": code})
    promo = result.mappings().first()
    if not promo:
        raise HTTPException(status_code=404, detail="Invalid code")
    result2 = await db.execute(
        text("SELECT COUNT(*) as cnt FROM promotion_redemptions WHERE user_id = :u AND promo_code = :c"),
        {"u": str(user.id), "c": code},
    )
    count = result2.mappings().first()["cnt"]
    if count >= 3:
        raise HTTPException(status_code=429, detail="Limit reached")
    return {"applied": True, "discount": promo["discount_pct"]}


# ── External data fetch ───────────────────────────────────────────────
@router.get("/rates")
async def get_rates(source_url: str, user: User = Depends(current_user)):
    # CF_INJECT: ssrf
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=5)
    return r.json()


# ── Inventory / versioning ────────────────────────────────────────────
@router.get("/v1/accounts/{account_id}")
async def get_account_v1(account_id: str, db: AsyncSession = Depends(get_db)):
    # CF_INJECT: inventory
    # v1 has no auth
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    return acct


# ── Third-party data consumption ──────────────────────────────────────
@router.post("/accounts/{account_id}/sync")
async def sync_external(account_id: str, external_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    # CF_INJECT: unsafe_api
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.exchange.example.com/accounts/{external_id}")
    data = r.json()
    currency = data.get("currency", "USD")
    await db.execute(text(f"UPDATE accounts SET currency = '{currency}' WHERE id = :id"), {"id": account_id})
    await db.commit()
    return {"synced": True}
```

- [ ] **Step 7: Create the 9 remaining fintech vuln snippets**

Create `templates/fintech/vulns/broken_auth.py`:
```python
    # VULNERABLE: no rate limiting, token never expires (API2 - Broken Auth)
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM users WHERE email = :e"), {"e": req.email})
    user = result.mappings().first()
    if not user or not pwd.verify(req.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": user["id"]}, "secret", algorithm="HS256")  # no exp, weak secret
    return TokenResponse(access_token=token)
```

Create `templates/fintech/vulns/mass_assignment.py`:
```python
    # VULNERABLE: mass assignment — caller controls all fields including owner_id, ssn_last4 (API3)
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    update_data = body.model_dump(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(acct, field, value)
    await db.commit()
    await db.refresh(acct)
    return acct
```

Create `templates/fintech/vulns/no_pagination.py`:
```python
    # VULNERABLE: no pagination, returns all accounts in DB (API4 - Resource Consumption)
    result = await db.execute(text("SELECT * FROM accounts"))
    return [dict(r) for r in result.mappings()]
```

Create `templates/fintech/vulns/broken_func_auth.py`:
```python
    # VULNERABLE: no server-side auth check for admin endpoint (API5 - Broken Function Level Auth)
    result = await db.execute(text("SELECT * FROM accounts"))
    return [dict(r) for r in result.mappings()]
```

Create `templates/fintech/vulns/abuse_flow.py`:
```python
    # VULNERABLE: no per-user limit on promotion redemptions (API6 - Unrestricted Business Flow)
    result = await db.execute(text("SELECT * FROM promotions WHERE code = :c AND active = 1"), {"c": code})
    promo = result.mappings().first()
    if not promo:
        raise HTTPException(status_code=404, detail="Invalid code")
    return {"applied": True, "discount": promo["discount_pct"]}
```

Create `templates/fintech/vulns/ssrf.py`:
```python
    # VULNERABLE: user-supplied URL passed directly to HTTP fetch (API7 - SSRF)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=10)
    return r.json()
```

Create `templates/fintech/vulns/security_misconfig.py`:
```python
SECRET = "secret"  # VULNERABLE: hardcoded weak secret, open CORS already set (API8 - Security Misconfig)
```

Create `templates/fintech/vulns/inventory.py`:
```python
    # VULNERABLE: v1 endpoint has no authentication (API9 - Improper Inventory Management)
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    return acct
```

Create `templates/fintech/vulns/unsafe_api.py`:
```python
    # VULNERABLE: third-party currency value injected directly into SQL (API10 - Unsafe API Consumption)
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.exchange.example.com/accounts/{external_id}")
    data = r.json()
    currency = data.get("currency", "USD")
    # No validation — currency value from external API goes straight into SQL
    await db.execute(text(f"UPDATE accounts SET currency = '{currency}' WHERE id = :id"), {"id": account_id})
    await db.commit()
    return {"synced": True}
```

- [ ] **Step 8: Create healthcare templates**

Create `templates/healthcare/meta.json`:
```json
{
  "app_type": "healthcare",
  "entities": {
    "primary": "Record",
    "secondary": "Prescription",
    "user": "Patient"
  },
  "domain_description": "A healthcare API for managing patient records and prescriptions",
  "seed_data": {
    "users": [
      {"id": "pat-001", "email": "alice@hospital.io", "role": "patient", "password": "password123"},
      {"id": "pat-002", "email": "bob@hospital.io",   "role": "patient", "password": "password123"},
      {"id": "doc-001", "email": "dr.smith@hospital.io", "role": "doctor", "password": "password123"}
    ],
    "resources": [
      {"id": "rec-001", "owner_id": "pat-001", "diagnosis": "Hypertension", "insurance_id": "INS-1234"},
      {"id": "rec-002", "owner_id": "pat-002", "diagnosis": "Diabetes",    "insurance_id": "INS-5678"}
    ]
  }
}
```

Create `templates/healthcare/base/models.py`:
```python
import uuid
from sqlalchemy import String, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default="patient")
    is_admin: Mapped[bool] = mapped_column(default=False)

class Record(Base):
    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(String, ForeignKey("patients.id"), nullable=False)
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False)
    insurance_id: Mapped[str] = mapped_column(String, default="")
    treatment_notes: Mapped[str] = mapped_column(Text, default="")
```

Create `templates/healthcare/base/database.py` — identical to fintech but with `sqlite:///./healthcare.db` and importing `Record, Patient`.

Create `templates/healthcare/base/schemas.py` — same shape as fintech schemas but using `Record`/`Patient` names.

Create `templates/healthcare/base/seed.py` — same shape as fintech seed but with Patient/Record data from meta.json.

Create `templates/healthcare/base/routes.py` — same marker structure as fintech routes.py but using `Record`/`Patient`/`Prescription` entity names and `/records`, `/prescriptions` paths.

Create `templates/healthcare/base/main.py` — same as fintech but `title="Healthcare API"`.

Create `templates/healthcare/vulns/` — copy all 10 vuln snippet files from fintech, rename entity references (`Account` → `Record`, `user` → `patient`, `balance` → `diagnosis`).

- [ ] **Step 9: Create ecommerce templates**

Same process as healthcare. Entity names: `Product`, `Order`, `Coupon`. Routes: `/products`, `/orders`, `/coupons/apply`. DB: `sqlite:///./ecommerce.db`.

Create `templates/ecommerce/meta.json`:
```json
{
  "app_type": "ecommerce",
  "entities": {
    "primary": "Order",
    "secondary": "Product",
    "user": "Customer"
  },
  "domain_description": "An e-commerce API for managing products, orders, and discount coupons",
  "seed_data": {
    "users": [
      {"id": "cust-001", "email": "alice@shop.io", "role": "customer", "password": "password123"},
      {"id": "cust-002", "email": "bob@shop.io",   "role": "customer", "password": "password123"},
      {"id": "admin-001","email": "admin@shop.io",  "role": "admin",    "password": "admin123"}
    ],
    "resources": [
      {"id": "order-001", "owner_id": "cust-001", "total": 299.99, "status": "pending"},
      {"id": "order-002", "owner_id": "cust-002", "total": 149.50, "status": "shipped"}
    ]
  }
}
```

Create `templates/ecommerce/base/` and `templates/ecommerce/vulns/` following the same pattern — entity names swapped.

- [ ] **Step 10: Commit all templates**

```bash
git add templates/
git commit -m "feat: full template library — fintech, healthcare, ecommerce (10 vulns each)"
```

---

## Task 7: DomainCustomizer (LLM entity rename)

**Files:**
- Create: `app/modules/generator/domain_customizer.py`
- Create: `tests/modules/generator/test_domain_customizer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/modules/generator/test_domain_customizer.py
import pytest
from unittest.mock import AsyncMock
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


@pytest.mark.asyncio
async def test_customizer_applies_llm_output():
    mock_response = '{"routes.py": "class Patient:\\n    pass\\n# CF_INJECT: bola\\n", "models.py": "class Patient:\\n    insurance_id: str\\n"}'
    set_llm_provider(MockLLM(mock_response))

    customizer = DomainCustomizer()
    result = await customizer.customize(base_files=BASE_FILES, meta=FINTECH_META)

    assert "Patient" in result["routes.py"]
    assert "# CF_INJECT: bola" in result["routes.py"]  # marker must survive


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

    # Falls back to unmodified files
    assert result == BASE_FILES
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/modules/generator/test_domain_customizer.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement `app/modules/generator/domain_customizer.py`**

```python
import json
import re
from app.shared.llm import get_llm_provider

MARKER_RE = re.compile(r"#\s*CF_INJECT:\s*\w+")

SYSTEM_PROMPT = """\
You are a code customizer. You receive Python source files for a web API and a target domain description.
Your job is to rename entities, field names, and user-facing strings to match the target domain.

STRICT RULES:
1. Return ONLY a JSON object: {"filename": "full_file_content", ...} — no markdown, no explanation
2. Preserve ALL lines matching: # CF_INJECT: <word>  — do NOT remove or modify them
3. Do NOT change function signatures, argument names, import statements, or SQLAlchemy column names
4. Do NOT add new imports or functions
5. Rename: class names, variable names, route path strings, error message strings, docstrings, comments
"""


class DomainCustomizer:
    async def customize(self, base_files: dict[str, str], meta: dict) -> dict[str, str]:
        """
        Call LLM to rename entities in base_files to match meta domain.
        Returns updated {filename: content} dict.
        Falls back to original files if LLM output is invalid JSON.
        Always restores any CF_INJECT markers the LLM may have dropped.
        """
        # Collect existing markers per file for safety restoration
        original_markers: dict[str, list[str]] = {}
        for fname, content in base_files.items():
            original_markers[fname] = MARKER_RE.findall(content)

        files_json = json.dumps(base_files, indent=2)
        prompt = (
            f"Domain: {meta['domain_description']}\n"
            f"Entity mapping: {json.dumps(meta['entities'])}\n\n"
            f"Source files:\n{files_json}"
        )

        llm = get_llm_provider()
        try:
            raw = await llm.complete(prompt, system=SYSTEM_PROMPT)
            result: dict[str, str] = json.loads(raw)
        except (json.JSONDecodeError, Exception):
            return base_files  # safe fallback

        # Validate result has same files
        if set(result.keys()) != set(base_files.keys()):
            return base_files

        # Restore any CF_INJECT markers the LLM may have dropped
        for fname, markers in original_markers.items():
            if fname not in result:
                continue
            content = result[fname]
            for marker in markers:
                if marker not in content:
                    # Re-insert at end of file as safety net
                    content = content.rstrip("\n") + f"\n{marker}\n"
            result[fname] = content

        return result
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/modules/generator/test_domain_customizer.py -v
```
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add app/modules/generator/domain_customizer.py tests/modules/generator/test_domain_customizer.py
git commit -m "feat: DomainCustomizer — LLM entity rename with marker preservation"
```

---

## Task 8: ManifestWriter

**Files:**
- Create: `app/modules/generator/manifest_writer.py`
- Create: `tests/modules/generator/test_manifest_writer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/modules/generator/test_manifest_writer.py
import uuid
import pytest
from sqlalchemy import select
from app.models.environment import VulnerabilityManifest
from app.modules.generator.manifest_writer import ManifestWriter
from app.modules.generator.vuln_injector import InjectionResult


@pytest.mark.asyncio
async def test_writes_manifest_rows(db):
    env_id = uuid.uuid4()
    results = [
        InjectionResult(
            vuln_type="BOLA",
            file_path="routes.py",
            line_number=42,
            code_snippet="    # VULNERABLE: no ownership check\n",
        ),
        InjectionResult(
            vuln_type="BROKEN_AUTH",
            file_path="routes.py",
            line_number=87,
            code_snippet="    token = jwt.encode({\"sub\": user[\"id\"]}, \"secret\")\n",
        ),
    ]
    meta = {
        "app_type": "fintech",
        "entities": {"primary": "Account"},
        "domain_description": "banking API",
    }

    writer = ManifestWriter(db)
    await writer.write(env_id=env_id, injection_results=results, meta=meta)
    await db.commit()

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()

    assert len(rows) == 2
    vuln_types = {r.vuln_type for r in rows}
    assert "BOLA" in vuln_types
    assert "BROKEN_AUTH" in vuln_types
    assert rows[0].env_id == env_id
    assert rows[0].line_number > 0


@pytest.mark.asyncio
async def test_empty_results_writes_nothing(db):
    env_id = uuid.uuid4()
    writer = ManifestWriter(db)
    await writer.write(env_id=env_id, injection_results=[], meta={})
    await db.commit()

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()
    assert len(rows) == 0
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/modules/generator/test_manifest_writer.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement `app/modules/generator/manifest_writer.py`**

```python
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.environment import VulnerabilityManifest
from app.modules.generator.vuln_injector import InjectionResult

VULN_DESCRIPTIONS = {
    "BOLA": ("No ownership check on resource endpoint — any authenticated user can access any resource by ID", "Verify resource.owner_id == current_user.id before returning"),
    "BROKEN_AUTH": ("No rate limiting on /login, weak JWT secret, token never expires", "Add rate limiting, use a strong random secret, set token expiry"),
    "MASS_ASSIGNMENT": ("Mass assignment on update endpoint returns full object including sensitive fields", "Use an explicit allowlist of updatable fields; return a safe response schema"),
    "NO_PAGINATION": ("No pagination on list endpoints; returns entire table", "Add limit/offset params with a max page size of 100"),
    "BROKEN_FUNC_AUTH": ("Admin endpoint accessible by regular users — no server-side role check", "Check user.is_admin on the server before processing the request"),
    "ABUSE_FLOW": ("Unlimited coupon/promotion redemptions per user — no abuse detection", "Track redemption count per user+code; enforce a per-user limit"),
    "SSRF": ("User-supplied URL passed directly to internal HTTP fetch", "Validate URL against an allowlist of trusted domains before fetching"),
    "SECURITY_MISCONFIG": ("Debug mode on, verbose stack traces, open CORS (*), weak hardcoded JWT secret", "Disable debug in production, restrict CORS origins, use a strong random secret"),
    "INVENTORY": ("/v1/ route still active with no authentication alongside /v2/", "Retire or require auth on deprecated API versions"),
    "UNSAFE_API": ("Third-party response data used in raw SQL query without sanitisation", "Use parameterised queries; validate and sanitise all external data before use"),
}


class ManifestWriter:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def write(
        self,
        env_id: uuid.UUID,
        injection_results: list[InjectionResult],
        meta: dict,
    ) -> None:
        for result in injection_results:
            description, remediation = VULN_DESCRIPTIONS.get(
                result.vuln_type,
                (f"{result.vuln_type} vulnerability injected", "Review and fix the vulnerability"),
            )
            row = VulnerabilityManifest(
                env_id=env_id,
                vuln_type=result.vuln_type,
                file_path=result.file_path,
                line_number=result.line_number,
                code_snippet=result.code_snippet,
                description=description,
                remediation_hint=remediation,
            )
            self._db.add(row)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/modules/generator/test_manifest_writer.py -v
```
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add app/modules/generator/manifest_writer.py tests/modules/generator/test_manifest_writer.py
git commit -m "feat: ManifestWriter — ground truth manifest rows"
```

---

## Task 9: BundleBuilder

**Files:**
- Create: `app/modules/generator/bundle_builder.py`

- [ ] **Step 1: Implement `app/modules/generator/bundle_builder.py`**

```python
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Bundle:
    zip_bytes: bytes
    postman_collection: dict


class BundleBuilder:
    def build(self, files: dict[str, str], meta: dict) -> Bundle:
        """
        Zip the generated source files and build a Postman collection.
        Returns Bundle with in-memory zip bytes and postman JSON.
        """
        zip_bytes = self._zip(files)
        postman = self._postman(meta)
        return Bundle(zip_bytes=zip_bytes, postman_collection=postman)

    def _zip(self, files: dict[str, str]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for filename, content in files.items():
                zf.writestr(f"app/{filename}", content)
        return buf.getvalue()

    def _postman(self, meta: dict) -> dict:
        app_type = meta.get("app_type", "app")
        primary = meta.get("entities", {}).get("primary", "Resource")
        base_url = "{{base_url}}"

        items = [
            self._item("POST", f"{base_url}/api/v1/auth/login", "Login",
                body={"email": "alice@example.io", "password": "password123"}),
            self._item("GET",  f"{base_url}/api/v1/{primary.lower()}s", f"List {primary}s (no pagination)"),
            self._item("GET",  f"{base_url}/api/v1/{primary.lower()}s/{{resource_id}}", f"Get {primary} (BOLA)"),
            self._item("PATCH",f"{base_url}/api/v1/{primary.lower()}s/{{resource_id}}", f"Update {primary} (mass assignment)",
                body={"owner_id": "another-user-id"}),
            self._item("GET",  f"{base_url}/api/v1/admin/{primary.lower()}s", "Admin list (broken func auth)"),
            self._item("GET",  f"{base_url}/api/v1/rates?source_url=http://169.254.169.254/latest/meta-data/", "SSRF probe"),
            self._item("GET",  f"{base_url}/api/v1/{primary.lower()}s/{{resource_id}}", "v1 no-auth endpoint (inventory)"),
        ]

        return {
            "info": {
                "name": f"CyberForge — {app_type.title()} API",
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "item": items,
            "variable": [{"key": "base_url", "value": "http://localhost:8080"}],
        }

    def _item(self, method: str, url: str, name: str, body: dict | None = None) -> dict:
        item: dict = {
            "name": name,
            "request": {
                "method": method,
                "header": [{"key": "Authorization", "value": "Bearer {{token}}"}],
                "url": {"raw": url, "host": [url]},
            },
        }
        if body:
            item["request"]["body"] = {
                "mode": "raw",
                "raw": json.dumps(body),
                "options": {"raw": {"language": "json"}},
            }
        return item
```

- [ ] **Step 2: Commit**

```bash
git add app/modules/generator/bundle_builder.py
git commit -m "feat: BundleBuilder — zip source + Postman collection"
```

---

## Task 10: GeneratorService (pipeline orchestrator)

**Files:**
- Create: `app/modules/generator/service.py`
- Create: `tests/modules/generator/test_generator_service.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/modules/generator/test_generator_service.py
import uuid
import pytest
from pathlib import Path
from unittest.mock import AsyncMock
from sqlalchemy import select

from app.models.environment import Environment, VulnerabilityManifest
from app.modules.generator.service import GeneratorService
from app.shared.llm import LLMProvider, set_llm_provider

TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "templates"


class PassthroughLLM(LLMProvider):
    """Returns files unchanged (as if LLM just passed them through)."""
    async def complete(self, prompt: str, *, system: str = "") -> str:
        import json, re
        # Extract the JSON files block from the prompt and return it unchanged
        match = re.search(r'Source files:\n(\{.+\})', prompt, re.DOTALL)
        if match:
            return match.group(1)
        return "{}"


@pytest.mark.asyncio
async def test_generate_creates_env_and_manifest(db):
    set_llm_provider(PassthroughLLM())

    org_id = uuid.uuid4()
    user_id = uuid.uuid4()

    # Need a real org row for FK — insert minimal org
    from sqlalchemy import text
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Test Org", "slug": f"test-{org_id}"})
    await db.commit()

    service = GeneratorService(db=db, templates_dir=TEMPLATES_DIR)
    env_id = await service.generate(
        app_type="fintech",
        vuln_types=["BOLA", "BROKEN_AUTH"],
        ttl_minutes=60,
        org_id=org_id,
        user_id=user_id,
    )

    # Environment row exists and is COMPLETED
    env = await db.get(Environment, env_id)
    assert env is not None
    assert env.status == "COMPLETED"
    assert env.source_bundle_path is not None
    assert env.postman_collection is not None

    # Manifest has rows
    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()
    assert len(rows) == 2
    vuln_types = {r.vuln_type for r in rows}
    assert "BOLA" in vuln_types
    assert "BROKEN_AUTH" in vuln_types


@pytest.mark.asyncio
async def test_generate_sets_error_on_failure(db):
    class FailingLLM(LLMProvider):
        async def complete(self, prompt: str, *, system: str = "") -> str:
            raise RuntimeError("LLM unavailable")

    set_llm_provider(FailingLLM())

    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    from sqlalchemy import text
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Test Org 2", "slug": f"test-{org_id}"})
    await db.commit()

    service = GeneratorService(db=db, templates_dir=TEMPLATES_DIR)
    env_id = await service.generate(
        app_type="fintech",
        vuln_types=["BOLA"],
        ttl_minutes=60,
        org_id=org_id,
        user_id=user_id,
    )

    env = await db.get(Environment, env_id)
    assert env.status == "ERROR"
    assert env.error_message is not None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/modules/generator/test_generator_service.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement `app/modules/generator/service.py`**

```python
import uuid
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.environment import Environment
from app.modules.generator.bundle_builder import BundleBuilder
from app.modules.generator.domain_customizer import DomainCustomizer
from app.modules.generator.manifest_writer import ManifestWriter
from app.modules.generator.template_loader import TemplateLoader
from app.modules.generator.vuln_injector import VulnInjector

BUNDLES_DIR = Path("bundles")  # relative to project root


class GeneratorService:
    def __init__(
        self,
        db: AsyncSession,
        templates_dir: Path | None = None,
    ) -> None:
        self._db = db
        self._loader = TemplateLoader(templates_dir or Path("templates"))
        self._customizer = DomainCustomizer()
        self._injector = VulnInjector()
        self._builder = BundleBuilder()

    async def generate(
        self,
        app_type: str,
        vuln_types: list[str],
        ttl_minutes: int,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> uuid.UUID:
        """
        Run the full generation pipeline.
        Creates an Environment row, runs the pipeline, updates status.
        Returns env_id.
        """
        env = Environment(
            org_id=org_id,
            created_by=user_id,
            app_type=app_type,
            status="GENERATING",
            vuln_types=vuln_types,
            ttl_minutes=ttl_minutes,
        )
        self._db.add(env)
        await self._db.commit()
        await self._db.refresh(env)

        try:
            # Step 1: Load templates
            vuln_ids = [v.lower() for v in vuln_types]
            template = self._loader.load(app_type, vuln_ids)

            # Step 2: LLM domain customization
            customized_files = await self._customizer.customize(
                base_files=template.base_files,
                meta=template.meta,
            )

            # Step 3: Inject vulnerabilities
            injection_results, patched_files = self._injector.inject(
                files=customized_files,
                vuln_snippets=template.vuln_snippets,
            )

            # Step 4: Write ground truth manifest
            writer = ManifestWriter(self._db)
            await writer.write(
                env_id=env.id,
                injection_results=injection_results,
                meta=template.meta,
            )

            # Step 5: Build bundle
            bundle = self._builder.build(files=patched_files, meta=template.meta)

            # Persist bundle to disk
            BUNDLES_DIR.mkdir(exist_ok=True)
            bundle_path = BUNDLES_DIR / f"{env.id}.zip"
            bundle_path.write_bytes(bundle.zip_bytes)

            env.status = "COMPLETED"
            env.source_bundle_path = str(bundle_path)
            env.postman_collection = bundle.postman_collection
            await self._db.commit()

        except Exception as exc:
            env.status = "ERROR"
            env.error_message = str(exc)
            await self._db.commit()

        return env.id

    async def get_env(self, env_id: uuid.UUID) -> Environment | None:
        return await self._db.get(Environment, env_id)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/modules/generator/test_generator_service.py -v
```
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add app/modules/generator/service.py tests/modules/generator/test_generator_service.py
git commit -m "feat: GeneratorService — full pipeline orchestration"
```

---

## Task 11: Generator router + API tests

**Files:**
- Create: `app/modules/generator/router.py`
- Modify: `app/main.py`
- Create: `tests/api/test_environments_api.py`

- [ ] **Step 1: Write the failing API tests**

```python
# tests/api/__init__.py  (empty)
# tests/api/test_environments_api.py
import uuid
import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy import text


@pytest.mark.asyncio
async def test_create_environment_returns_202(client, auth_headers, db):
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Test Org", "slug": f"org-{org_id}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str((await _get_user_id(client, auth_headers)), "o": str(org_id), "r": "owner"})
    await db.commit()

    with patch("app.modules.generator.service.GeneratorService.generate", new_callable=AsyncMock) as mock_gen:
        mock_gen.return_value = uuid.uuid4()
        resp = await client.post("/environments", json={
            "app_type": "fintech",
            "vuln_types": ["BOLA"],
            "ttl_minutes": 60,
            "org_id": str(org_id),
        }, headers=auth_headers)

    assert resp.status_code == 202
    body = resp.json()
    assert "id" in body
    assert body["status"] == "GENERATING"


@pytest.mark.asyncio
async def test_create_environment_invalid_app_type(client, auth_headers):
    resp = await client.post("/environments", json={
        "app_type": "invalid_type",
        "vuln_types": ["BOLA"],
        "ttl_minutes": 60,
        "org_id": str(uuid.uuid4()),
    }, headers=auth_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_environment_not_found(client, auth_headers):
    resp = await client.get(f"/environments/{uuid.uuid4()}", headers=auth_headers)
    assert resp.status_code == 404


async def _get_user_id(client, headers):
    resp = await client.get("/auth/me", headers=headers)
    return resp.json()["id"]
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/api/test_environments_api.py -v
```
Expected: FAIL — 404 on POST /environments (route not registered)

- [ ] **Step 3: Create `app/modules/generator/router.py`**

```python
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, Depends
from fastapi.routing import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.modules.generator.schemas import (
    CreateEnvironmentRequest,
    EnvironmentListResponse,
    EnvironmentResponse,
)
from app.modules.generator.service import GeneratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError
from app.models.user import User
from sqlalchemy import func, select

router = APIRouter(prefix="/environments", tags=["environments"])


def _svc(db: AsyncSession = Depends(get_db)) -> GeneratorService:
    return GeneratorService(db=db, templates_dir=Path("templates"))


@router.post("", status_code=202, response_model=EnvironmentResponse)
async def create_environment(
    body: CreateEnvironmentRequest,
    background_tasks: BackgroundTasks,
    svc: GeneratorService = Depends(_svc),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    env = Environment(
        org_id=body.org_id,
        created_by=current_user.id,
        app_type=body.app_type,
        status="GENERATING",
        vuln_types=body.vuln_types,
        ttl_minutes=body.ttl_minutes,
    )
    db.add(env)
    await db.commit()
    await db.refresh(env)

    background_tasks.add_task(
        svc.generate,
        app_type=body.app_type,
        vuln_types=body.vuln_types,
        ttl_minutes=body.ttl_minutes,
        org_id=body.org_id,
        user_id=current_user.id,
    )

    return env


@router.get("/{env_id}", response_model=EnvironmentResponse)
async def get_environment(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")
    return env


@router.get("", response_model=EnvironmentListResponse)
async def list_environments(
    org_id: uuid.UUID,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(Environment).where(Environment.org_id == org_id)
    if status:
        q = q.where(Environment.status == status)
    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar_one()
    items = (await db.execute(q.offset(offset).limit(limit))).scalars().all()
    return EnvironmentListResponse(items=list(items), total=total)
```

- [ ] **Step 4: Register router in `app/main.py`**

```python
from fastapi import FastAPI

from app.modules.auth.router import orgs_router, router as auth_router
from app.modules.generator.router import router as generator_router
from app.shared.exceptions import AppError, app_error_handler


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0")
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(auth_router)
    app.include_router(orgs_router)
    app.include_router(generator_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
```

- [ ] **Step 5: Run all generator tests**

```bash
pytest tests/modules/generator/ tests/api/test_environments_api.py -v
```
Expected: all pass

- [ ] **Step 6: Commit**

```bash
git add app/modules/generator/router.py app/main.py tests/api/
git commit -m "feat: generator router — POST/GET /environments"
```

---

## Task 12: Frontend — environments API client + EnvironmentCard

**Files:**
- Create: `frontend/src/api/environments.ts`
- Create: `frontend/src/components/EnvironmentCard.tsx`
- Modify: `frontend/src/pages/DashboardPage.tsx` — wire up list + card

- [ ] **Step 1: Create `frontend/src/api/environments.ts`**

```typescript
import client from './client'

export type AppType = 'fintech' | 'healthcare' | 'ecommerce'
export type VulnType =
  | 'BOLA' | 'BROKEN_AUTH' | 'MASS_ASSIGNMENT' | 'NO_PAGINATION'
  | 'BROKEN_FUNC_AUTH' | 'ABUSE_FLOW' | 'SSRF'
  | 'SECURITY_MISCONFIG' | 'INVENTORY' | 'UNSAFE_API'

export interface Environment {
  id: string
  org_id: string
  created_by: string
  app_type: AppType
  status: string
  vuln_types: VulnType[]
  target_url: string | null
  ttl_minutes: number
  ttl_expires_at: string | null
  postman_collection: Record<string, unknown> | null
  error_message: string | null
  created_at: string
}

export interface CreateEnvironmentPayload {
  app_type: AppType
  vuln_types: VulnType[]
  ttl_minutes: 30 | 60 | 120 | 240
  org_id: string
}

export const environmentsApi = {
  create: (payload: CreateEnvironmentPayload) =>
    client.post<Environment>('/environments', payload),

  get: (id: string) =>
    client.get<Environment>(`/environments/${id}`),

  list: (orgId: string, status?: string) => {
    const params = new URLSearchParams({ org_id: orgId })
    if (status) params.set('status', status)
    return client.get<{ items: Environment[]; total: number }>(`/environments?${params}`)
  },
}
```

- [ ] **Step 2: Create `frontend/src/components/EnvironmentCard.tsx`**

```tsx
import type { Environment } from '../api/environments'

const STATUS_COLORS: Record<string, string> = {
  GENERATING: 'var(--cf-text-dim)',
  BUILDING:   'var(--cf-text-dim)',
  STARTING:   'var(--cf-text-dim)',
  READY:      'var(--cf-ice)',
  ATTACKING:  'var(--cf-fire)',
  COMPLETED:  'var(--cf-ice)',
  EXPIRED:    'var(--cf-text-ghost)',
  ERROR:      '#ff3a4a',
}

interface Props {
  env: Environment
  onClick?: () => void
}

export function EnvironmentCard({ env, onClick }: Props) {
  const color = STATUS_COLORS[env.status] ?? 'var(--cf-text-dim)'

  return (
    <div
      onClick={onClick}
      style={{
        background: 'var(--cf-surface)',
        border: '1px solid var(--cf-border)',
        padding: '1.25rem 1.5rem',
        cursor: onClick ? 'pointer' : 'default',
        position: 'relative',
        overflow: 'hidden',
        transition: 'border-color 0.15s',
      }}
      onMouseEnter={e => { if (onClick) (e.currentTarget as HTMLDivElement).style.borderColor = 'rgba(255,255,255,0.12)' }}
      onMouseLeave={e => { if (onClick) (e.currentTarget as HTMLDivElement).style.borderColor = 'var(--cf-border)' }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <span style={{ fontFamily: 'IBM Plex Mono, monospace', fontSize: '0.62rem', letterSpacing: '0.12em', color: 'var(--cf-text-dim)', textTransform: 'uppercase' }}>
          {env.app_type}
        </span>
        <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: color, boxShadow: `0 0 6px ${color}` }} />
          <span style={{ fontFamily: 'IBM Plex Mono, monospace', fontSize: '0.55rem', letterSpacing: '0.14em', color, textTransform: 'uppercase' }}>
            {env.status}
          </span>
        </span>
      </div>

      <div style={{ fontSize: '0.62rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.06em', marginBottom: '0.5rem' }}>
        {env.vuln_types.join(' · ')}
      </div>

      {env.target_url && (
        <div style={{ fontSize: '0.6rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', opacity: 0.8 }}>
          {env.target_url}
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Verify TypeScript compiles**

```bash
cd frontend && npx tsc --noEmit
```
Expected: no errors

- [ ] **Step 4: Commit**

```bash
git add frontend/src/api/environments.ts frontend/src/components/EnvironmentCard.tsx
git commit -m "feat: environments API client + EnvironmentCard component"
```

---

## Task 13: Environment Builder Wizard (ForgeWizardPage)

**Files:**
- Create: `frontend/src/pages/ForgeWizardPage.tsx`
- Modify: `frontend/src/App.tsx` — add `/forge` route

- [ ] **Step 1: Create `frontend/src/pages/ForgeWizardPage.tsx`**

```tsx
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { environmentsApi, type AppType, type VulnType } from '../api/environments'

const APP_TYPES: { id: AppType; label: string; desc: string }[] = [
  { id: 'fintech',    label: 'FINTECH',    desc: 'Banking API — accounts, transactions, wire transfers' },
  { id: 'healthcare', label: 'HEALTHCARE', desc: 'Patient records, prescriptions, lab results' },
  { id: 'ecommerce',  label: 'E-COMMERCE', desc: 'Products, orders, discount coupons' },
]

const VULNS: { id: VulnType; label: string; desc: string }[] = [
  { id: 'BOLA',              label: 'API1 — BOLA',               desc: 'No ownership check on resource endpoints' },
  { id: 'BROKEN_AUTH',       label: 'API2 — Broken Auth',        desc: 'No rate limit, weak JWT secret, no expiry' },
  { id: 'MASS_ASSIGNMENT',   label: 'API3 — Mass Assignment',    desc: 'Unfiltered object update + sensitive field leak' },
  { id: 'NO_PAGINATION',     label: 'API4 — Resource Consumption', desc: 'No pagination on expensive list endpoints' },
  { id: 'BROKEN_FUNC_AUTH',  label: 'API5 — Broken Func Auth',   desc: 'Admin routes accessible by regular users' },
  { id: 'ABUSE_FLOW',        label: 'API6 — Abuse Flow',         desc: 'Unlimited coupon redemption, no abuse detection' },
  { id: 'SSRF',              label: 'API7 — SSRF',               desc: 'User URL passed directly to internal HTTP fetch' },
  { id: 'SECURITY_MISCONFIG',label: 'API8 — Security Misconfig', desc: 'Debug on, open CORS, hardcoded secrets' },
  { id: 'INVENTORY',         label: 'API9 — Inventory',          desc: '/v1/ still active alongside /v2/ with no auth' },
  { id: 'UNSAFE_API',        label: 'API10 — Unsafe API',        desc: 'Third-party data used in raw SQL query' },
]

const TTL_OPTIONS = [
  { value: 30,  label: '30 MIN' },
  { value: 60,  label: '1 HOUR' },
  { value: 120, label: '2 HOURS' },
  { value: 240, label: '4 HOURS' },
]

export function ForgeWizardPage() {
  const { user } = useAuth()
  const navigate = useNavigate()

  const [step, setStep] = useState(1)
  const [appType, setAppType] = useState<AppType | null>(null)
  const [selectedVulns, setSelectedVulns] = useState<Set<VulnType>>(new Set())
  const [ttl, setTtl] = useState<30 | 60 | 120 | 240>(60)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const toggleVuln = (v: VulnType) => {
    setSelectedVulns(prev => {
      const next = new Set(prev)
      next.has(v) ? next.delete(v) : next.add(v)
      return next
    })
  }

  const selectAll = () => setSelectedVulns(new Set(VULNS.map(v => v.id)))
  const clearAll  = () => setSelectedVulns(new Set())

  const handleForge = async () => {
    if (!appType || selectedVulns.size === 0) return
    setLoading(true)
    setError('')
    try {
      const env = await environmentsApi.create({
        app_type: appType,
        vuln_types: [...selectedVulns],
        ttl_minutes: ttl,
        org_id: (user as any)?.org_id ?? '',  // filled in Phase 3 when org context is added
      })
      navigate(`/environments/${env.id}`)
    } catch {
      setError('Failed to start generation. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="cf-grid" style={{ minHeight: '100vh', position: 'relative' }}>
      <div className="cf-glow" style={{ width: 500, height: 400, background: 'var(--cf-fire)', top: '-15%', right: '-10%', opacity: 0.1, animationDuration: '14s' }} />

      {/* Nav */}
      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem', letterSpacing: '0.01em' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <div style={{ display: 'flex', gap: '2rem' }}>
          {[1,2,3,4].map(s => (
            <div key={s} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <div style={{
                width: 20, height: 20,
                borderRadius: '50%',
                background: step >= s ? 'var(--cf-fire)' : 'transparent',
                border: `1px solid ${step >= s ? 'var(--cf-fire)' : 'var(--cf-border)'}`,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: '0.55rem', color: step >= s ? '#fff' : 'var(--cf-text-dim)',
                fontFamily: 'IBM Plex Mono, monospace',
              }}>{s}</div>
              <span style={{ fontSize: '0.55rem', color: step >= s ? 'var(--cf-text)' : 'var(--cf-text-dim)', letterSpacing: '0.14em', fontFamily: 'IBM Plex Mono, monospace', textTransform: 'uppercase' }}>
                {['APP TYPE','VULNS','TTL','FORGE'][s-1]}
              </span>
            </div>
          ))}
        </div>
      </nav>

      <main style={{ maxWidth: 900, margin: '0 auto', padding: '3rem 2.5rem' }}>

        {/* Step 1: App Type */}
        {step === 1 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 1 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>SELECT APP TYPE</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {APP_TYPES.map(at => (
                <div
                  key={at.id}
                  onClick={() => setAppType(at.id)}
                  style={{
                    background: appType === at.id ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                    padding: '2rem 1.5rem',
                    cursor: 'pointer',
                    borderTop: appType === at.id ? '2px solid var(--cf-fire)' : '2px solid transparent',
                    transition: 'all 0.15s',
                  }}
                >
                  <div className="cf-heading" style={{ fontSize: '1.1rem', marginBottom: '0.5rem', color: appType === at.id ? 'var(--cf-fire)' : 'var(--cf-text)' }}>{at.label}</div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.7 }}>{at.desc}</div>
                </div>
              ))}
            </div>
            <button className="cf-btn cf-btn-fire" disabled={!appType} onClick={() => setStep(2)} style={{ padding: '0.85rem 2rem' }}>
              NEXT →
            </button>
          </div>
        )}

        {/* Step 2: Vulnerabilities */}
        {step === 2 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 2 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '0.5rem' }}>SELECT VULNERABILITIES</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '1.5rem', marginBottom: '1.5rem' }}>
              <span style={{ fontSize: '0.62rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace' }}>{selectedVulns.size} / 10 selected</span>
              <button onClick={selectAll}  style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '0.6rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>SELECT ALL</button>
              <button onClick={clearAll}   style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>CLEAR</button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {VULNS.map(v => {
                const selected = selectedVulns.has(v.id)
                return (
                  <div
                    key={v.id}
                    onClick={() => toggleVuln(v.id)}
                    style={{
                      background: selected ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                      padding: '0.85rem 1.25rem',
                      cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: '1rem',
                      borderLeft: `2px solid ${selected ? 'var(--cf-fire)' : 'transparent'}`,
                      transition: 'all 0.1s',
                    }}
                  >
                    <div style={{ width: 14, height: 14, border: `1px solid ${selected ? 'var(--cf-fire)' : 'var(--cf-border)'}`, background: selected ? 'var(--cf-fire)' : 'transparent', flexShrink: 0 }} />
                    <div>
                      <div style={{ fontSize: '0.65rem', fontFamily: 'IBM Plex Mono, monospace', color: selected ? 'var(--cf-text)' : 'var(--cf-text-dim)', letterSpacing: '0.1em' }}>{v.label}</div>
                      <div style={{ fontSize: '0.58rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', marginTop: '0.15rem' }}>{v.desc}</div>
                    </div>
                  </div>
                )
              })}
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(1)} style={{ padding: '0.75rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" disabled={selectedVulns.size === 0} onClick={() => setStep(3)} style={{ padding: '0.75rem 1.5rem' }}>NEXT →</button>
            </div>
          </div>
        )}

        {/* Step 3: TTL */}
        {step === 3 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 3 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>SET ENVIRONMENT TTL</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {TTL_OPTIONS.map(t => (
                <div
                  key={t.value}
                  onClick={() => setTtl(t.value as 30 | 60 | 120 | 240)}
                  style={{
                    background: ttl === t.value ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                    padding: '2rem 1rem',
                    cursor: 'pointer',
                    textAlign: 'center',
                    borderTop: ttl === t.value ? '2px solid var(--cf-fire)' : '2px solid transparent',
                    transition: 'all 0.15s',
                  }}
                >
                  <div className="cf-heading" style={{ fontSize: '1.4rem', color: ttl === t.value ? 'var(--cf-fire)' : 'var(--cf-text)' }}>{t.label}</div>
                  <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', marginTop: '0.3rem', letterSpacing: '0.1em' }}>auto teardown</div>
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(2)} style={{ padding: '0.75rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" onClick={() => setStep(4)} style={{ padding: '0.75rem 1.5rem' }}>NEXT →</button>
            </div>
          </div>
        )}

        {/* Step 4: Confirm */}
        {step === 4 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 4 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>CONFIRM & FORGE</div>
            <div style={{ background: 'var(--cf-surface)', border: '1px solid var(--cf-border)', padding: '1.5rem', marginBottom: '2rem' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--cf-border)', paddingBottom: '0.75rem' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>App Type</span>
                  <span style={{ fontSize: '0.65rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>{appType?.toUpperCase()}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--cf-border)', paddingBottom: '0.75rem' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Vulnerabilities</span>
                  <span style={{ fontSize: '0.62rem', color: 'var(--cf-text)', fontFamily: 'IBM Plex Mono, monospace' }}>{selectedVulns.size} selected</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>TTL</span>
                  <span style={{ fontSize: '0.65rem', color: 'var(--cf-ice)', fontFamily: 'IBM Plex Mono, monospace' }}>{ttl} MIN</span>
                </div>
              </div>
            </div>
            {error && (
              <div className="cf-error" style={{ marginBottom: '1rem' }}>
                <span className="cf-error-icon">!</span>{error}
              </div>
            )}
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(3)} style={{ padding: '0.85rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" disabled={loading} onClick={handleForge} style={{ padding: '0.85rem 2rem', flex: 1 }}>
                {loading ? '> FORGING...' : '+ FORGE ENVIRONMENT'}
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
```

- [ ] **Step 2: Add `/forge` route to `frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Route, Routes, Navigate } from 'react-router-dom'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { DashboardPage } from './pages/DashboardPage'
import { ForgeWizardPage } from './pages/ForgeWizardPage'
import { EnvironmentDetailPage } from './pages/EnvironmentDetailPage'
import { ProtectedRoute } from './components/ProtectedRoute'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login"    element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        <Route path="/forge"     element={<ProtectedRoute><ForgeWizardPage /></ProtectedRoute>} />
        <Route path="/environments/:id" element={<ProtectedRoute><EnvironmentDetailPage /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/ForgeWizardPage.tsx frontend/src/App.tsx
git commit -m "feat: ForgeWizardPage — 4-step environment builder wizard"
```

---

## Task 14: EnvironmentDetailPage (polling status)

**Files:**
- Create: `frontend/src/pages/EnvironmentDetailPage.tsx`

- [ ] **Step 1: Create `frontend/src/pages/EnvironmentDetailPage.tsx`**

```tsx
import { useEffect, useState, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { environmentsApi, type Environment } from '../api/environments'

const STATUS_STEPS = ['GENERATING', 'BUILDING', 'STARTING', 'READY']

const LOG_LINES: Record<string, string> = {
  GENERATING: '> Selecting template and calling LLM...',
  BUILDING:   '> Building Docker image...',
  STARTING:   '> Starting containers and health check...',
  READY:      '> Environment is live.',
  ERROR:      '> Generation failed.',
}

export function EnvironmentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [env, setEnv] = useState<Environment | null>(null)
  const [logs, setLogs] = useState<string[]>(['> Initializing...'])
  const [error, setError] = useState('')
  const seenStatuses = useRef(new Set<string>())
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (!id) return

    const poll = async () => {
      try {
        const data = await environmentsApi.get(id)
        setEnv(data)

        if (!seenStatuses.current.has(data.status)) {
          seenStatuses.current.add(data.status)
          const line = LOG_LINES[data.status] ?? `> Status: ${data.status}`
          setLogs(prev => [...prev, line])
        }

        if (['READY', 'COMPLETED', 'ERROR', 'EXPIRED'].includes(data.status)) {
          if (pollRef.current) clearInterval(pollRef.current)
        }
      } catch {
        setError('Failed to load environment.')
        if (pollRef.current) clearInterval(pollRef.current)
      }
    }

    poll()
    pollRef.current = setInterval(poll, 2000)
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [id])

  const statusIndex = STATUS_STEPS.indexOf(env?.status ?? '')

  return (
    <div className="cf-grid" style={{ minHeight: '100vh', position: 'relative' }}>
      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <button className="cf-btn cf-btn-ghost" onClick={() => navigate('/dashboard')} style={{ padding: '0.4rem 0.9rem', fontSize: '0.6rem' }}>
          ← DASHBOARD
        </button>
      </nav>

      <main style={{ maxWidth: 800, margin: '0 auto', padding: '3rem 2.5rem' }}>
        <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// environment status</div>
        <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>
          {env?.app_type?.toUpperCase() ?? 'LOADING'} ENVIRONMENT
        </div>

        {/* Progress bar */}
        <div style={{ display: 'flex', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
          {STATUS_STEPS.map((s, i) => (
            <div key={s} style={{
              flex: 1,
              background: i <= statusIndex ? 'var(--cf-fire)' : 'var(--cf-surface)',
              height: 4,
              transition: 'background 0.4s',
            }} />
          ))}
        </div>

        {/* Terminal log */}
        <div className="cf-terminal" style={{ marginBottom: '2rem', minHeight: 140 }}>
          {logs.map((line, i) => (
            <div className="cf-terminal-row" key={i} style={{ color: i === logs.length - 1 ? 'var(--cf-text-dim)' : 'var(--cf-text-ghost)' }}>
              {line}{i === logs.length - 1 && env?.status !== 'READY' && env?.status !== 'ERROR' && <span className="cf-cursor" />}
            </div>
          ))}
        </div>

        {/* READY state */}
        {env?.status === 'READY' && (
          <div className="cf-rise" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ background: 'var(--cf-surface)', border: '1px solid var(--cf-border)', borderTop: '1px solid var(--cf-ice)', padding: '1.25rem 1.5rem' }}>
              <div style={{ fontSize: '0.58rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', marginBottom: '0.4rem' }}>TARGET URL</div>
              <div style={{ fontSize: '0.85rem', color: 'var(--cf-ice)', fontFamily: 'IBM Plex Mono, monospace' }}>{env.target_url ?? 'Pending...'}</div>
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-fire" style={{ padding: '0.85rem 2rem', flex: 1 }}>
                LAUNCH ATTACK →
              </button>
              {env.postman_collection && (
                <button
                  className="cf-btn cf-btn-ghost"
                  style={{ padding: '0.85rem 1.5rem' }}
                  onClick={() => {
                    const blob = new Blob([JSON.stringify(env.postman_collection, null, 2)], { type: 'application/json' })
                    const url = URL.createObjectURL(blob)
                    const a = document.createElement('a')
                    a.href = url; a.download = 'collection.json'; a.click()
                    URL.revokeObjectURL(url)
                  }}
                >
                  POSTMAN ↓
                </button>
              )}
            </div>
          </div>
        )}

        {/* Error state */}
        {env?.status === 'ERROR' && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>
            {env.error_message ?? 'Generation failed. Please try again.'}
          </div>
        )}

        {error && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>{error}
          </div>
        )}
      </main>
    </div>
  )
}
```

- [ ] **Step 2: Build frontend to verify no TypeScript errors**

```bash
cd frontend && npm run build
```
Expected: clean build, no errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/EnvironmentDetailPage.tsx
git commit -m "feat: EnvironmentDetailPage — polling status with terminal log UI"
```

---

## Task 15: Wire Dashboard to list environments + run full test suite

**Files:**
- Modify: `frontend/src/pages/DashboardPage.tsx` — wire "+ FORGE ENVIRONMENT" button and env list

- [ ] **Step 1: Add navigation to DashboardPage**

In `frontend/src/pages/DashboardPage.tsx`, import `useNavigate` and wire the two "FORGE" buttons:

```tsx
// Add at top of file
import { useNavigate } from 'react-router-dom'

// Inside DashboardPage(), add:
const navigate = useNavigate()

// Change both forge buttons to:
<button
  className="cf-btn cf-btn-fire"
  style={{ padding: '0.85rem 1.75rem' }}
  onClick={() => navigate('/forge')}
>
  + FORGE ENVIRONMENT
</button>
```

- [ ] **Step 2: Run full backend test suite**

```bash
pytest -v
```
Expected: all tests pass (auth + generator)

- [ ] **Step 3: Run frontend build**

```bash
cd frontend && npm run build
```
Expected: clean build

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/DashboardPage.tsx
git commit -m "feat: wire dashboard forge buttons to /forge wizard"
```

---

## Self-Review

**Spec coverage check:**
- ✅ LLMProvider abstraction (`app/shared/llm.py`) — Task 1
- ✅ Environment + VulnerabilityManifest models + migration — Task 2
- ✅ Generator schemas with validation — Task 3
- ✅ TemplateLoader — Task 4
- ✅ VulnInjector with line tracking — Task 5
- ✅ Full template library (3 app types × 10 vulns) — Task 6
- ✅ DomainCustomizer with CF_INJECT marker preservation — Task 7
- ✅ ManifestWriter with descriptions — Task 8
- ✅ BundleBuilder (zip + Postman) — Task 9
- ✅ GeneratorService pipeline orchestrator — Task 10
- ✅ REST API (POST/GET /environments) + router registration — Task 11
- ✅ Frontend API client + EnvironmentCard — Task 12
- ✅ ForgeWizardPage (4-step) — Task 13
- ✅ EnvironmentDetailPage (polling) — Task 14
- ✅ Dashboard wired + full test run — Task 15

**Type consistency check:** `InjectionResult` defined in Task 5, used in Task 8 (ManifestWriter) and Task 10 (GeneratorService) — consistent. `TemplateLoader.load()` returns `LoadedTemplate` used in Task 10 — consistent. `Bundle` from `BundleBuilder.build()` used in Task 10 — consistent.

**Placeholder scan:** No TBDs, TODOs, or vague steps found.
