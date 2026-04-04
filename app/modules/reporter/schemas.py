from pydantic import BaseModel


class ReportFindingResponse(BaseModel):
    vuln_type: str
    owasp_id: str | None
    name: str | None
    severity: str | None
    confidence: float
    status: str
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
