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
    traffic_simulator: bool = True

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
        return list(dict.fromkeys(v))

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
    created_by: uuid.UUID | None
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
