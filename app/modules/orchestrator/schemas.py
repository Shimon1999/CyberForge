import uuid
from datetime import datetime

from pydantic import BaseModel


class TeardownResponse(BaseModel):
    id: str
    status: str


class GroundTruthVuln(BaseModel):
    vuln_id: str | None
    owasp_id: str | None
    name: str | None
    cwe_id: str | None
    severity: str | None
    file: str
    line: int
    endpoint: str | None
    method: str | None
    trigger: str | None
    expected_finding: str | None
    is_posture_exercised: bool | None

    model_config = {"from_attributes": True}


class GroundTruthResponse(BaseModel):
    env_id: uuid.UUID
    app_type: str
    generated_at: datetime
    vulnerabilities: list[GroundTruthVuln]
