# Phase 5: Reporter Module — Design Specification

**Date:** 2026-04-05
**Status:** Approved

---

## 1. Goal

Build the Reporter module — the final phase of the CyberForge MVP. The Reporter is the only module allowed to read `vulnerability_manifest`. It cross-references agent findings against the ground truth, generates LLM remediation diffs for confirmed exploits, and exposes a structured report via API. The frontend gains a dedicated Report View page as the product's "money shot" destination after an attack completes.

---

## 2. Architecture

### Trigger

`ReporterService.generate()` is called automatically at the end of `run_attack_background()` in `app/modules/agent/service.py`, after `AgentRunner.run()` returns and the env status is set to COMPLETED. This keeps report generation in the same background task — no extra queue, no extra coordination.

The call is two lines added to the agent service:
```python
from app.modules.reporter.service import ReporterService
await ReporterService(db).generate(env_id, run.id)
```

This is the only cross-module import from agent → reporter, and it is in the service layer (not in `runner.py`), preserving the ground-truth isolation constraint.

### Module Structure

```
app/modules/reporter/
  __init__.py
  service.py     # ReporterService — orchestrates cross-reference + LLM calls
  llm.py         # generate_remediation_diff(code_snippet, vuln_type, remediation_hint) → str
  schemas.py     # Pydantic response models
  router.py      # GET /environments/{id}/report
```

---

## 3. Data Model

### New ORM Model: `Report`

```python
class Report(Base):
    __tablename__ = "reports"

    id: UUID PK
    env_id: UUID FK → environments (CASCADE)
    run_id: UUID FK → agent_runs (CASCADE)
    coverage_pct: Float          # confirmed_count / total_injected * 100
    kill_chain: JSONB            # list[ReportFinding] ordered by discovered_at (CONFIRMED only)
    findings: JSONB              # list[ReportFinding] — all matched findings (CONFIRMED + PARTIAL)
    missed_vulns: JSONB          # list[MissedVuln] — injected but not found
    generated_at: DateTime
```

### `ReportFinding` (JSONB structure)

```json
{
  "vuln_type": "BOLA",
  "owasp_id": "API1:2023",
  "name": "Broken Object Level Authorization",
  "severity": "HIGH",
  "confidence": 0.95,
  "status": "CONFIRMED",
  "evidence": "Agent observation text",
  "request_log": {
    "method": "GET",
    "url": "http://...",
    "request_body": null,
    "status_code": 200,
    "response_body": "..."
  },
  "code_snippet": "...",
  "file_path": "app/routes/accounts.py",
  "line_number": 42,
  "remediation_diff": "- return db.get(Account, account_id)\n+ if account.owner_id != current_user.id: raise HTTPException(403)\n+ return account"
}
```

Status values:
- `CONFIRMED` — `confidence >= 0.7`
- `PARTIAL` — `confidence < 0.7`

### `MissedVuln` (JSONB structure)

```json
{
  "vuln_type": "SSRF",
  "owasp_id": "API7:2023",
  "name": "Server-Side Request Forgery",
  "severity": "HIGH",
  "description": "User-supplied URL passed to internal HTTP fetch",
  "endpoint": "/webhooks/test",
  "method": "POST"
}
```

### Alembic Migration

One new migration creating the `reports` table.

---

## 4. ReporterService Logic

`ReporterService(db).generate(env_id: UUID, run_id: UUID) -> Report`

### Steps

1. **Idempotency check** — query `reports` where `env_id = env_id`. If exists, return it. Prevents double-generation on retry.

2. **Load manifest** — `SELECT * FROM vulnerability_manifest WHERE env_id = :env_id`. This is the only place in the entire codebase that queries this table.

3. **Load findings** — `SELECT * FROM agent_findings WHERE run_id = :run_id ORDER BY discovered_at ASC`.

4. **Cross-reference** — for each `AgentFinding`, find the matching `VulnerabilityManifest` entry by `vuln_type`. Build a `ReportFinding` dict with status:
   - `confidence >= 0.7` → `CONFIRMED`
   - `confidence < 0.7` → `PARTIAL`
   - Manifest entries with no matching finding → `missed_vulns[]`

5. **LLM remediation diffs** — for each `CONFIRMED` or `PARTIAL` finding, call `generate_remediation_diff(code_snippet, vuln_type, remediation_hint)`. Calls run sequentially. If an LLM call fails, `remediation_diff` is set to the raw `remediation_hint` string (graceful fallback — report is never blocked by LLM errors).

6. **Compute coverage** — `coverage_pct = len(confirmed + partial) / len(manifest) * 100`. Round to 1 decimal.

7. **Assemble kill chain** — `CONFIRMED` findings ordered by `discovered_at`.

8. **Persist** — insert one `Report` row. Return the model.

### LLM Prompt (`llm.py`)

```
You are a security engineer writing remediation guidance.

Vulnerable code ({vuln_type}):
```
{code_snippet}
```

Hint: {remediation_hint}

Write a concise unified diff (before/after) showing exactly how to fix this vulnerability.
Use - for lines to remove and + for lines to add.
Show only the changed lines plus 2 lines of context above and below.
Return ONLY the diff, no explanation.
```

---

## 5. API

### Endpoint

Added to `app/modules/orchestrator/router.py` alongside the existing ground-truth endpoint:

```
GET /environments/{env_id}/report
```

**Authorization:** JWT required. Verifies `env.org_id == current_user's org`.

**Responses:**
- `200 OK` — `ReportResponse` JSON
- `404 Not Found` — report not yet generated (attack still running, or generation failed)
- `403 Forbidden` — env belongs to a different org

### Response Schema (`schemas.py`)

```python
class ReportFindingResponse(BaseModel):
    vuln_type: str
    owasp_id: str | None
    name: str | None
    severity: str | None
    confidence: float
    status: str               # CONFIRMED | PARTIAL
    evidence: str
    request_log: dict
    code_snippet: str
    file_path: str
    line_number: int
    remediation_diff: str

class MissedVulnResponse(BaseModel):
    vuln_type: str
    owasp_id: str | None
    name: str | None
    severity: str | None
    description: str
    endpoint: str | None
    method: str | None

class ReportResponse(BaseModel):
    id: str
    env_id: str
    run_id: str
    coverage_pct: float
    kill_chain: list[ReportFindingResponse]
    findings: list[ReportFindingResponse]
    missed_vulns: list[MissedVulnResponse]
    generated_at: str
```

---

## 6. Frontend

### New Page: `ReportPage` (`frontend/src/pages/ReportPage.tsx`)

Route: `/environments/:id/report`

Added to `App.tsx` as a `ProtectedRoute`.

### New API Module: `frontend/src/api/report.ts`

```typescript
export const getReport = (envId: string): Promise<ReportResponse> =>
  client.get(`/environments/${envId}/report`)
```

### Page Layout (top to bottom)

1. **Nav bar** — `← DASHBOARD` button + env app type label

2. **Coverage summary block**
   - Large coverage percentage (e.g. `80.0%`)
   - Subtitle: `8 of 10 vulnerabilities confirmed`
   - Severity breakdown: counts by CRITICAL / HIGH / MEDIUM / LOW

3. **Kill chain section** — heading `// kill chain`, findings cards in `discovered_at` order:

   Each card contains:
   - Header: `STEP N · VULN_TYPE · SEVERITY badge · confidence %`
   - `EVIDENCE` subsection — agent's observation text
   - `REQUEST` subsection — method + URL + status code
   - `VULNERABLE CODE` subsection — `<pre>` block with `file_path:line_number` label
   - `REMEDIATION` subsection — `<pre>` block with the diff (- lines in red, + lines in green)

4. **Missed vulnerabilities section** — heading `// missed (N)`, collapsed list:
   - Each row: vuln name + OWASP ID + severity badge + description
   - These are not findings — no code snippet, no request log

### Navigation Wiring

`AttackConsolePage.tsx` complete banner gains a `VIEW REPORT →` button:
```tsx
{status === 'complete' && (
  <button onClick={() => navigate(`/environments/${id}/report`)}>
    VIEW REPORT →
  </button>
)}
```

---

## 7. Testing

### Unit: `tests/modules/reporter/test_service.py`
- `test_generate_confirmed_finding` — manifest entry + agent finding with confidence 0.9 → status CONFIRMED, coverage_pct = 100.0
- `test_generate_partial_finding` — confidence 0.5 → status PARTIAL
- `test_generate_missed_vuln` — manifest entry with no matching agent finding → in missed_vulns[]
- `test_idempotent_generate` — calling generate twice returns the same report without duplicate DB row
- `test_llm_fallback` — LLM raises exception → remediation_diff falls back to remediation_hint

### Unit: `tests/modules/reporter/test_llm.py`
- `test_generate_remediation_diff_returns_string` — mocked LLM returns string, function returns it
- `test_strips_markdown_fences` — LLM wraps diff in ```diff ... ``` → function strips them

### API: `tests/api/test_report_api.py`
- `test_get_report_returns_200` — full env → run → findings → report flow, GET returns correct coverage_pct
- `test_get_report_404_before_attack` — env in READY state, no report yet → 404
- `test_get_report_403_wrong_org` — env belongs to org B, user from org A → 403

---

## 8. Key Constraints

- `app/modules/reporter/` is the **only** place in the codebase that imports from or queries `vulnerability_manifest`.
- The trigger import (`from app.modules.reporter.service import ReporterService`) lives in `app/modules/agent/service.py` — not in `runner.py`. `runner.py` stays clean of all reporter knowledge.
- LLM errors during remediation diff generation must never block report creation. Always fall back to `remediation_hint`.
- Report generation is idempotent — safe to retry on crash.
