# Phase 4: Agent Module Design Spec

**Date:** 2026-04-04  
**Status:** Approved

---

## Goal

Build an autonomous AI red team agent that attacks a generated vulnerable environment like a real penetration tester — reasoning about what to try next, adapting payloads, confirming findings — then automatically triggers the Reporter to produce an exploit report.

---

## Architecture

### Approach: LLM Orchestrator + Playbook Executors

The agent has two layers:

1. **OrchestratorBrain (LLM)** — decides *what* to attack next. Receives a summary of findings so far and selects the next playbook to run, with reasoning. Acts like the attacker's strategic mind.

2. **PlaybookRegistry (10 playbooks)** — handle *how* to execute each OWASP attack category. Each playbook probes the target, adapts payloads via LLM, and returns a confirmed finding or null.

This gives the agent autonomous, adaptive behavior while keeping execution reliable and testable.

---

## Components

```
app/modules/agent/
  service.py           # AgentService — public interface, starts/stops runs
  runner.py            # AgentRunner — ReAct loop orchestration
  brain.py             # OrchestratorBrain — LLM decision making
  probe.py             # HTTPProbe — executes HTTP requests, records evidence
  adapter.py           # PayloadAdapter — LLM payload customization per playbook
  streamer.py          # WebSocketStreamer — pushes step cards to frontend
  findings.py          # FindingsCollector — accumulates + deduplicates findings
  router.py            # FastAPI routes
  schemas.py           # Pydantic request/response models
  playbooks/
    __init__.py        # PlaybookRegistry
    base.py            # BasePlaybook ABC
    bola.py
    broken_auth.py
    mass_assignment.py
    resource_consumption.py
    func_level_auth.py
    business_flow.py
    ssrf.py
    misconfig.py
    inventory.py
    unsafe_consumption.py
```

---

## Data Model

### New Tables

```sql
agent_runs (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  env_id      UUID NOT NULL REFERENCES environments(id),
  status      VARCHAR NOT NULL DEFAULT 'PENDING',
    -- PENDING → RUNNING → COMPLETED → ERROR → STOPPED
  hints       JSONB NOT NULL DEFAULT '[]',
  started_at  TIMESTAMP WITH TIME ZONE,
  completed_at TIMESTAMP WITH TIME ZONE,
  created_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
)

agent_steps (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id      UUID NOT NULL REFERENCES agent_runs(id),
  step_number INTEGER NOT NULL,
  thought     TEXT NOT NULL,
  action      TEXT NOT NULL,
  observation TEXT NOT NULL,
  created_at  TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
)

agent_findings (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id        UUID NOT NULL REFERENCES agent_runs(id),
  env_id        UUID NOT NULL REFERENCES environments(id),
  vuln_type     VARCHAR NOT NULL,
  confidence    FLOAT NOT NULL,
  request_log   JSONB NOT NULL,
    -- {method, url, headers, body, status_code, response_body}
  evidence      TEXT NOT NULL,
  discovered_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
)
```

### Environment Status Extension

Add `ATTACKING` to valid environment statuses (between `READY` and `COMPLETED`).

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/environments/{id}/attack` | Start attack run — returns 202 with run_id |
| `GET` | `/environments/{id}/attack` | Get current run status + all findings |
| `POST` | `/environments/{id}/attack/hints` | Inject hint into running attack |
| `DELETE` | `/environments/{id}/attack` | Stop running attack |
| `WS` | `/environments/{id}/attack/stream` | WebSocket — real-time step cards |

---

## ReAct Loop

```
AgentRunner.run(env_id, target_url, app_type) → run_id:
  1. Set env.status = ATTACKING
  2. Recon: GET {target_url}/openapi.json → extract routes + field names
  3. While not done and steps < MAX_STEPS (30):
     a. OrchestratorBrain.decide(observations_so_far, hints) → {attack_intent, reasoning, done}
        — intent_router.resolve(attack_intent) → playbook class (brain never sees playbook names)
     b. If done → break
     c. playbook = PlaybookRegistry.get(playbook_name)
     d. finding = await playbook.run(target_url, probe, adapter)
     e. If finding → FindingsCollector.add(finding) + persist to agent_findings
     f. Save step to agent_steps
     g. WebSocketStreamer.push(step_card)
  4. Set env.status = COMPLETED, run.status = COMPLETED
  5. Return run_id to AgentService
  
AgentService.start_attack(env_id):
  1. Create agent_run row
  2. Launch AgentRunner as background task
  3. On runner completion → call ReporterService.generate_report(env_id)
  4. WebSocketStreamer.push({type: "complete", report_id})
```

**Note:** `runner.py` has zero imports from `app/modules/reporter/`. The `AgentService` (module boundary) is the only layer that calls `ReporterService`.

**MAX_STEPS = 30** — prevents runaway LLM loops.

---

## OrchestratorBrain

The brain reasons like a real attacker from observations — it does NOT receive the list of OWASP categories or playbook names. It decides what attack technique to try next based on what it has seen in responses so far.

The brain outputs an **attack intent** in natural language. `AgentService` maps that intent to the closest playbook internally (intent routing). This keeps the brain genuinely black-box.

**LLM prompt:**

```
You are an autonomous penetration tester attacking a {app_type} REST API at {target_url}.
You have no prior knowledge of what vulnerabilities may be present.

What you have observed so far:
{observations_summary}    ← HTTP responses, anomalies, confirmed findings

User hints (if any):
{hints}

Based on your observations, what should you probe next?
Think like a real attacker — reason from what you have seen, not from a checklist.

Reply with valid JSON only:
{
  "reasoning": "<what you observed and why this is your next move>",
  "attack_intent": "<describe the attack technique in plain English>",
  "done": false
}

If you believe you have exhausted interesting attack surfaces, set "done": true.
```

**Intent routing** (`brain.py` → playbook selection):
The `attack_intent` string is passed to a lightweight classifier (another LLM call with a fixed mapping prompt, or a keyword matcher) that maps the intent to a `BasePlaybook` subclass. The brain never sees playbook names — only the router does.

```
"try accessing another user's account resource" → BOLAPlaybook
"test if login rate limiting exists"             → BrokenAuthPlaybook
"send internal URLs as parameters"               → SSRFPlaybook
...
```

The brain receives the full observations history on every call so it can reason adaptively from evidence, not from a predetermined checklist.

---

## PlaybookRegistry — 10 Playbooks

### Finding Dataclass

```python
@dataclass
class Finding:
    vuln_type: str           # e.g. "BOLA"
    confidence: float        # 0.0–1.0
    evidence: str            # human-readable explanation
    request_log: dict        # {method, url, request_body, status_code, response_body}
```

### Base Interface

```python
class BasePlaybook(ABC):
    vuln_type: str          # e.g. "BOLA"
    description: str        # shown to OrchestratorBrain

    @abstractmethod
    async def run(
        self,
        target_url: str,
        probe: HTTPProbe,
        adapter: PayloadAdapter,
    ) -> Finding | None:
        ...
```

### Playbook Implementations

| Class | OWASP | Probe Strategy |
|-------|-------|----------------|
| `BOLAPlaybook` | API1 | Register 2 users → create resource as A → access as B using A's resource ID |
| `BrokenAuthPlaybook` | API2 | Attempt login brute-force (10 tries, no lockout = confirmed); test tampered/expired JWTs |
| `MassAssignmentPlaybook` | API3 | PATCH/PUT user object with extra fields (`role`, `is_admin`, `balance`) → check if reflected in GET response |
| `ResourceConsumptionPlaybook` | API4 | GET list endpoints with no limit param → measure response item count; send concurrent requests |
| `FuncLevelAuthPlaybook` | API5 | Enumerate `/admin/*`, `/internal/*`, `/manage/*` as regular user → 200 = confirmed |
| `BusinessFlowPlaybook` | API6 | Apply same promo/coupon code 5x → check if all accepted |
| `SSRFPlaybook` | API7 | Send `url=http://localhost`, `url=http://169.254.169.254/latest/meta-data/` in any URL param → check for non-4xx response or internal content |
| `MisconfigPlaybook` | API8 | Check `Access-Control-Allow-Origin: *`; trigger 500 and check for stack trace; test `GET /` with debug headers |
| `InventoryPlaybook` | API9 | Probe `/v1/` and `/v2/` versions of same endpoint — if v2 returns 401 but v1 returns 200, confirmed |
| `UnsafeConsumptionPlaybook` | API10 | Submit SQL fragments in fields that flow to external calls; check for error messages or altered behavior |

---

## PayloadAdapter

Adapts generic probe payloads to the specific app domain discovered at runtime.

```python
class PayloadAdapter:
    async def adapt(self, playbook_type: str, context: dict) -> dict:
        """
        context = {
            "app_type": "fintech",
            "discovered_routes": [...],  # from probe reconnaissance
            "discovered_fields": [...],
        }
        Returns adapted payload dict for the playbook.
        """
```

Route discovery: `HTTPProbe.get("{target_url}/openapi.json")` returns FastAPI's OpenAPI schema. `PayloadAdapter` parses this to extract all routes, methods, and request body field names before any playbook runs. This is passed as `context["discovered_routes"]` and `context["discovered_fields"]`.

LLM prompt for adapter:

```
You are helping a penetration test. The target is a {app_type} REST API.
Discovered routes: {routes}
Discovered request fields: {fields}

Generate realistic probe values for a {playbook_type} attack.
Reply with JSON: {"payloads": [...], "target_route": "..."}
```

---

## HTTPProbe

Thin wrapper around `httpx.AsyncClient`. Records every request/response for evidence.

```python
class HTTPProbe:
    async def get(self, url, headers=None) -> ProbeResult
    async def post(self, url, json=None, headers=None) -> ProbeResult
    async def patch(self, url, json=None, headers=None) -> ProbeResult

    @property
    def history(self) -> list[ProbeResult]  # all requests this session
```

`ProbeResult` = `{method, url, request_body, status_code, response_body, response_headers, elapsed_ms}`

---

## WebSocket Streaming

**Channel:** `ws://backend/environments/{id}/attack/stream`

**Message types:**

```json
// Step card (during attack)
{
  "type": "step",
  "step_number": 7,
  "thought": "BOLA confirmed. Testing admin endpoints next.",
  "action": "FuncLevelAuthPlaybook → GET /api/v1/admin/users",
  "observation": "CONFIRMED: 200 OK — admin data returned to regular user",
  "finding": {"vuln_type": "FUNC_LEVEL_AUTH", "confidence": 0.95},
  "status": "RUNNING"
}

// Hint acknowledgement
{
  "type": "hint_received",
  "hint": "Try SQL injection on the search endpoint"
}

// Attack complete
{
  "type": "complete",
  "report_id": "uuid",
  "findings_count": 3,
  "status": "COMPLETED"
}

// Error
{
  "type": "error",
  "message": "Agent run failed: ..."
}
```

Redis pub/sub backs the WebSocket channel — backend publishes step events to `agent:run:{run_id}`, WebSocket handler subscribes and forwards to connected clients.

---

## Frontend — Attack Console

**Route:** `/environments/{id}/attack`

**Layout:**
- Header: env name, status badge (ATTACKING with pulse), Stop button, Add Hint input
- Main area: scrolling stack of step cards, newest at top
- Each step card has three sections: Thought / Action / Observation
- Confirmed findings appear as colored badges in a sidebar (green = confirmed, yellow = partial)
- On `complete` event: auto-navigate to `/environments/{id}/report`

**State management:**
- WebSocket connection managed in `useAttackStream(envId)` custom hook
- Steps accumulated in local React state (no API polling needed during run)
- Hints POST to `/environments/{id}/attack/hints` on submit

---

## Ground Truth Isolation

**Critical constraint — never break this:**

- `app/modules/agent/` has **zero imports** from `app/modules/reporter/`
- No query to `vulnerability_manifest` table anywhere in agent module
- Agent receives only: `target_url`, `app_type`, `hints[]`
- Agent discovers vulnerabilities purely through HTTP probing — same as a real external attacker

---

## Error Handling

- Individual playbook failure → log, continue with next playbook (don't crash run)
- LLM brain failure → retry once, then mark run as ERROR
- WebSocket disconnect → attack continues in background, client reconnects and receives full step history on reconnect
- Max steps (30) reached → gracefully complete, trigger reporter with findings so far

---

## Testing Strategy

- Each playbook tested against its matching vulnerable template (integration test)
- `BOLAPlaybook` should find BOLA in fintech/bola template, return null against clean template
- `OrchestratorBrain` tested with mocked LLM responses
- `HTTPProbe` tested with `httpx.MockTransport`
- WebSocket streaming tested with `pytest-asyncio` + FastAPI test client WebSocket support
- E2E: generate fintech env with BOLA + BrokenAuth → run agent → assert both found in agent_findings

---

## Dependencies

- `redis[asyncio]` — already in requirements (pub/sub for WebSocket)
- `websockets` — FastAPI WebSocket support built-in via Starlette
- No new external dependencies required
