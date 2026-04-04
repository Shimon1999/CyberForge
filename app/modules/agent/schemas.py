import uuid
from datetime import datetime
from pydantic import BaseModel


class StartAttackRequest(BaseModel):
    hints: list[str] = []


class AgentRunResponse(BaseModel):
    id: uuid.UUID
    env_id: uuid.UUID
    status: str
    hints: list[str]
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentFindingResponse(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    env_id: uuid.UUID
    vuln_type: str
    confidence: float
    request_log: dict
    evidence: str
    discovered_at: datetime

    model_config = {"from_attributes": True}


class AttackStatusResponse(BaseModel):
    run: AgentRunResponse
    findings: list[AgentFindingResponse]


class AddHintRequest(BaseModel):
    hint: str


class TrafficConfigRequest(BaseModel):
    attacker_ratio: float  # 0.0–1.0
