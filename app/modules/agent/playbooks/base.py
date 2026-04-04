from abc import ABC, abstractmethod
from app.modules.agent.findings import Finding
from app.modules.agent.probe import HTTPProbe


class BasePlaybook(ABC):
    vuln_type: str      # e.g. "BOLA" — used by intent router
    description: str    # what this playbook does in plain English

    @abstractmethod
    async def run(
        self,
        target_url: str,
        probe: HTTPProbe,
        context: dict,  # {app_type, discovered_routes, discovered_fields}
    ) -> Finding | None:
        """Probe the target and return a Finding if vulnerability confirmed, else None."""
        ...
