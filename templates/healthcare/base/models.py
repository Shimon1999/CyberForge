import uuid
from sqlalchemy import String, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default="patient")
    is_admin: Mapped[bool] = mapped_column(default=False)

class Record(Base):
    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(String, ForeignKey("patients.id"), nullable=False)
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False)
    insurance_id: Mapped[str] = mapped_column(String, default="")
    treatment_notes: Mapped[str] = mapped_column(Text, default="")
