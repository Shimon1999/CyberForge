# Phase 2: Generator Module — Design Specification

**Date:** 2026-04-03
**Status:** Approved
**Phase:** 2 of 5

---

## Goal

Build the Generator module: the core of CyberForge. Accept a generation request from the user → load a template skeleton → customize business domain via LLM → inject selected vulnerabilities at marker points → write the ground truth manifest to the database → produce a zipped source bundle and Postman collection.

Also includes: the `environments` and `vulnerability_manifest` DB models, the Alembic migration, the REST API endpoint, async polling support, and the Environment Builder wizard UI.

---

## Architecture

### Approach: Staged Pipeline with Discrete Components

`GeneratorService` orchestrates four single-responsibility components in sequence. Each component is independently testable. The LLM call is isolated in `DomainCustomizer` so it can be mocked in all other component tests.

```
POST /environments
      │
      ▼
GeneratorService.generate(app_type, vuln_types, ttl_minutes, org_id, user_id)
      │
      ├─► TemplateLoader       — reads base skeleton + vuln snippets from disk
      ├─► DomainCustomizer     — LLM call: renames entities, fields, error messages
      ├─► VulnInjector         — finds # CF_INJECT: <vuln> markers, inserts snippets
      ├─► ManifestWriter       — writes vulnerability_manifest rows to DB
      └─► BundleBuilder        — zips source, generates Postman collection JSON
```

Returns immediately with `{ env_id, status: "GENERATING" }`. Frontend polls `GET /environments/{id}` for status updates (async with polling — WebSocket streaming added in Phase 4).

---

## Template Structure

```
templates/
  fintech/
    base/
      main.py          # FastAPI app entrypoint
      routes.py        # All API routes (contains CF_INJECT markers)
      models.py        # SQLAlchemy ORM models
      database.py      # DB engine + session
      schemas.py       # Pydantic request/response models
      seed.py          # Mock PII data seeder
    vulns/
      bola.py                  # API1: no ownership check snippet
      broken_auth.py           # API2: no rate limit, weak JWT secret
      mass_assignment.py       # API3: full object return + mass assign
      no_pagination.py         # API4: no pagination/rate limits
      broken_func_auth.py      # API5: admin routes accessible by users
      abuse_flow.py            # API6: unlimited coupon redemption
      ssrf.py                  # API7: URL param to internal HTTP fetch
      security_misconfig.py    # API8: debug on, open CORS, verbose errors
      inventory.py             # API9: /v1/ still active alongside /v2/
      unsafe_api.py            # API10: third-party response in raw SQL
    meta.json          # Entity names, domain description, seed data shape
  healthcare/          # same structure — entities: Patient, Record, Prescription
  ecommerce/           # same structure — entities: Product, Order, Coupon
```

### meta.json shape (per app type)

```json
{
  "app_type": "fintech",
  "entities": { "primary": "Account", "secondary": "Transaction", "user": "User" },
  "domain_description": "A banking API for managing accounts and wire transfers",
  "seed_data": {
    "users": [{ "email": "alice@bank.io", "role": "customer" }],
    "resources": [{ "id": "acct-001", "balance": 50000 }]
  }
}
```

---

## Marker Injection Mechanism

Base template files contain `# CF_INJECT: <vuln_id>` markers at the exact location where a vulnerability should be placed. The marker line itself is replaced by the vuln snippet.

**Example — base/routes.py (clean):**
```python
@router.get("/accounts/{account_id}")
async def get_account(account_id: str, user=Depends(current_user), db=...):
    # CF_INJECT: bola
    acct = await db.get(Account, account_id)
    if acct.owner_id != user.id:
        raise ForbiddenError()
    return acct
```

**vulns/bola.py (snippet file — content replaces the marker line):**
```python
    # VULNERABLE: no ownership check (API1 - BOLA)
    # Any authenticated user can access any account by ID
    acct = await db.get(Account, account_id)
    return acct
```

**Rules:**
- Each marker is a single comment line: `# CF_INJECT: <vuln_id>`
- The marker is replaced by the entire content of `vulns/<vuln_id>.py`
- A file may contain multiple markers (different vuln types)
- If a requested vuln has no marker in a file, it is skipped for that file
- `VulnInjector` tracks the final line number of each injection for `ManifestWriter`

---

## LLM Customization

**`DomainCustomizer`** makes a single LLM call per generation request. It receives:
- The full customized source code (post-template-load, pre-injection)
- The `meta.json` entity names and domain description
- A system prompt instructing the LLM to rename entities and rewrite narrative strings only

**What the LLM changes:**
- Entity class names and variable names (e.g., `Account` → `Patient`, `transaction` → `prescription`)
- Field names in schemas (e.g., `balance` → `insurance_id`)
- User-facing strings: error messages, response descriptions, docstrings, comments
- Route path strings (e.g., `/accounts` → `/patients`) — but NOT the Python route function logic

**What the LLM must NOT change:**
- Function signatures and argument names used internally
- `CF_INJECT` marker comments (must survive intact for `VulnInjector`)
- Import statements
- Database column names in `models.py` (these are seeded)

**System prompt strategy:** Structured output — LLM returns a JSON map of `{ "filename": "customized_content" }` for each file. This avoids parsing free-form LLM output.

---

## Ground Truth Manifest

`ManifestWriter` writes one row per injected vulnerability after `VulnInjector` completes. The line number is computed by `VulnInjector` after injection (counts actual lines in the final file).

```python
# vulnerability_manifest row
{
    "env_id": env_id,
    "vuln_type": "BOLA",                          # canonical vuln ID
    "file_path": "app/routes.py",                 # relative to bundle root
    "line_number": 42,                            # first line of injected snippet
    "code_snippet": "    # VULNERABLE: no ownership...\n    acct = await db...",
    "description": "No ownership check on GET /accounts/{id}",
    "remediation_hint": "Check acct.owner_id == current_user.id before returning"
}
```

**Critical:** This table is written once per environment and never updated. Only `reporter/service.py` reads from it.

---

## Database Models (new in Phase 2)

### Environment

```python
class Environment(Base):
    __tablename__ = "environments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    app_type: Mapped[str]                    # fintech | healthcare | ecommerce
    status: Mapped[str] = mapped_column(default="GENERATING")
    vuln_types: Mapped[list] = mapped_column(JSONB)   # ["BOLA", "BROKEN_AUTH", ...]
    target_url: Mapped[str | None]
    ttl_minutes: Mapped[int]
    ttl_expires_at: Mapped[datetime | None]
    source_bundle_path: Mapped[str | None]
    postman_collection: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
```

### VulnerabilityManifest

```python
class VulnerabilityManifest(Base):
    __tablename__ = "vulnerability_manifest"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    env_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("environments.id"), index=True)
    vuln_type: Mapped[str]
    file_path: Mapped[str]
    line_number: Mapped[int]
    code_snippet: Mapped[str]
    description: Mapped[str]
    remediation_hint: Mapped[str]
```

---

## REST API

### `POST /environments` — create and start generation

```
Request body:
  app_type: "fintech" | "healthcare" | "ecommerce"
  vuln_types: ["BOLA", "BROKEN_AUTH", ...]   # 1-10 items
  ttl_minutes: 30 | 60 | 120 | 240

Response 202:
  env_id: uuid
  status: "GENERATING"
  created_at: datetime
```

The endpoint creates the `Environment` row (status=GENERATING), fires `GeneratorService.generate()` as a background task (`fastapi.BackgroundTasks`), and returns 202 immediately.

### `GET /environments/{id}` — poll status

```
Response 200:
  env_id, status, app_type, vuln_types, target_url, ttl_expires_at,
  postman_collection, error_message, created_at
```

### `GET /environments` — list org environments

```
Query params: status (optional filter), limit (default 20), offset (default 0)
Response 200: { items: [...], total: int }
```

---

## File Structure (Phase 2 additions)

```
app/
  models/
    environment.py           # Environment + VulnerabilityManifest ORM models
  modules/
    generator/
      __init__.py
      service.py             # GeneratorService — orchestrates pipeline
      template_loader.py     # TemplateLoader — reads from templates/ directory
      domain_customizer.py   # DomainCustomizer — LLM entity/copy rename
      vuln_injector.py       # VulnInjector — CF_INJECT marker replacement
      manifest_writer.py     # ManifestWriter — writes to vulnerability_manifest
      bundle_builder.py      # BundleBuilder — zip + Postman collection
      router.py              # POST /environments, GET /environments, GET /environments/{id}
      schemas.py             # CreateEnvironmentRequest, EnvironmentResponse, etc.

templates/
  fintech/
    base/                    # 5 files: main.py routes.py models.py database.py schemas.py seed.py
    vulns/                   # 10 snippet files, one per OWASP category
    meta.json
  healthcare/                # same structure
  ecommerce/                 # same structure

migrations/
  versions/
    <hash>_add_environments_and_manifest.py   # new Alembic migration

frontend/src/
  pages/
    ForgeWizardPage.tsx       # 4-step wizard: app type → vulns → TTL → confirm
    EnvironmentDetailPage.tsx # polling page shown while GENERATING/BUILDING/STARTING
  api/
    environments.ts           # createEnvironment(), getEnvironment(), listEnvironments()
  components/
    EnvironmentCard.tsx       # card for dashboard environment list

tests/
  modules/
    generator/
      test_template_loader.py
      test_vuln_injector.py
      test_domain_customizer.py   # uses mocked LLMProvider
      test_manifest_writer.py
      test_generator_service.py   # integration: full pipeline with mocked LLM
  api/
    test_environments_api.py      # POST /environments, GET /environments/{id}
```

---

## Frontend: Environment Builder Wizard

4-step wizard at `/forge`:

| Step | Content |
|---|---|
| 1 — App Type | 3 cards: Fintech / Healthcare / E-Commerce with domain description |
| 2 — Vulnerabilities | Checklist of all 10 OWASP API Top 10 categories with descriptions. "Select All" toggle. |
| 3 — TTL | 4 options: 30 min / 1h / 2h / 4h |
| 4 — Confirm & Forge | Summary of selections + fire button. On submit → poll `/environments/{id}` → redirect to Environment Detail on READY |

**Environment Detail page** (polling state): shows environment status with animated terminal-style log lines (`GENERATING... → BUILDING... → READY`). On READY: shows target URL, Postman download button, "Launch Attack" button.

---

## Testing Strategy

- `TemplateLoader`: assert it reads correct files for each app_type, raises on unknown app_type
- `VulnInjector`: assert marker is replaced with snippet content; assert line number tracking is correct; assert files without the marker are unchanged
- `DomainCustomizer`: mock `LLMProvider`, assert LLM receives correct prompt, assert output files are applied to source dict
- `ManifestWriter`: assert correct rows written per injection, assert `env_id` FK is set
- `GeneratorService` (integration): mock LLM, run full pipeline, assert manifest rows exist and bundle zip contains expected files
- API: `POST /environments` returns 202 + env_id; `GET /environments/{id}` returns correct status

---

## Key Decisions

1. **`BackgroundTasks` not Celery for Phase 2** — generation is 5-15s, happens inside the request lifecycle with FastAPI's built-in background tasks. Celery/Redis workers added in Phase 3 when container startup (20-60s) requires durable queuing.
2. **Structured LLM output (JSON)** — LLM returns `{ filename: content }` map, not free-form text. More reliable parsing, easier to test.
3. **Snippets are Python source fragments** — not patch files, not diffs. `VulnInjector` does simple string replacement on the marker line. No git tooling required.
4. **Line number computed post-injection** — `VulnInjector` counts lines in the final file after all injections. ManifestWriter receives `(vuln_type, file_path, line_number)` tuples.
5. **`GENERATING` status set before background task starts** — ensures the poll endpoint always finds the row even if the task is queued but not yet running.
