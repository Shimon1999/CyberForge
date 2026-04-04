import importlib

from app.modules.agent.playbooks.base import BasePlaybook

_registry: dict[str, type[BasePlaybook]] = {}


def register(cls: type[BasePlaybook]) -> type[BasePlaybook]:
    _registry[cls.vuln_type] = cls
    return cls


def get_all() -> list[BasePlaybook]:
    playbook_modules = [
        "app.modules.agent.playbooks.bola",
        "app.modules.agent.playbooks.broken_auth",
        "app.modules.agent.playbooks.mass_assignment",
        "app.modules.agent.playbooks.resource_consumption",
        "app.modules.agent.playbooks.func_level_auth",
        "app.modules.agent.playbooks.business_flow",
        "app.modules.agent.playbooks.ssrf",
        "app.modules.agent.playbooks.misconfig",
        "app.modules.agent.playbooks.inventory",
        "app.modules.agent.playbooks.unsafe_consumption",
    ]
    for mod in playbook_modules:
        try:
            importlib.import_module(mod)
        except ImportError:
            pass
    return [cls() for cls in _registry.values()]


def get_by_vuln_type(vuln_type: str) -> BasePlaybook | None:
    get_all()  # ensure all playbooks are registered
    cls = _registry.get(vuln_type)
    return cls() if cls else None
