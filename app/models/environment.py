import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

_VALID_STATUSES = "('GENERATING','BUILDING','STARTING','READY','ATTACKING','COMPLETED','EXPIRED','ERROR')"


class Environment(Base):
    __tablename__ = "environments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    app_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="GENERATING", server_default="GENERATING")
    vuln_types: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    __table_args__ = (
        CheckConstraint(f"status IN {_VALID_STATUSES}", name="ck_environments_status"),
    )
    target_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ttl_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    ttl_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_bundle_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    postman_collection: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VulnerabilityManifest(Base):
    __tablename__ = "vulnerability_manifest"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    env_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("environments.id", ondelete="CASCADE"), nullable=False, index=True)

    # Identity
    vuln_id: Mapped[str | None] = mapped_column(String(20), nullable=True)   # e.g. VULN-001
    owasp_id: Mapped[str | None] = mapped_column(String(20), nullable=True)  # e.g. API1:2023
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cwe_id: Mapped[str | None] = mapped_column(String(20), nullable=True)    # e.g. CWE-639
    severity: Mapped[str | None] = mapped_column(String(20), nullable=True)  # CRITICAL|HIGH|MEDIUM|LOW

    # Location
    vuln_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    code_snippet: Mapped[str] = mapped_column(Text, nullable=False)

    # HTTP surface
    endpoint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    method: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Exploitation
    trigger: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_finding: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_posture_exercised: Mapped[bool | None] = mapped_column(nullable=True)

    # Kept for backward compat
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_hint: Mapped[str] = mapped_column(Text, nullable=False)
