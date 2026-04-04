from dataclasses import dataclass


@dataclass
class Finding:
    vuln_type: str      # e.g. "BOLA"
    confidence: float   # 0.0–1.0
    evidence: str       # human-readable explanation
    request_log: dict   # {method, url, request_body, status_code, response_body}

    def to_dict(self) -> dict:
        return {
            "vuln_type": self.vuln_type,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "request_log": self.request_log,
        }


class FindingsCollector:
    def __init__(self) -> None:
        self._findings: dict[str, Finding] = {}  # keyed by vuln_type

    def add(self, finding: Finding) -> None:
        existing = self._findings.get(finding.vuln_type)
        if existing is None or finding.confidence > existing.confidence:
            self._findings[finding.vuln_type] = finding

    def all(self) -> list[Finding]:
        return list(self._findings.values())

    def has(self, vuln_type: str) -> bool:
        return vuln_type in self._findings
