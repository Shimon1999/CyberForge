from passlib.context import CryptContext
from .database import SessionLocal

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

PATIENTS = [
    {"id": "pat-001", "email": "alice@hospital.io", "hashed_password": pwd.hash("password123"), "role": "patient", "is_admin": False},
    {"id": "pat-002", "email": "bob@hospital.io",   "hashed_password": pwd.hash("password123"), "role": "patient", "is_admin": False},
    {"id": "doc-001", "email": "dr.smith@hospital.io", "hashed_password": pwd.hash("password123"), "role": "doctor", "is_admin": True},
]
RECORDS = [
    {"id": "rec-001", "owner_id": "pat-001", "diagnosis": "Hypertension", "insurance_id": "INS-1234", "treatment_notes": ""},
    {"id": "rec-002", "owner_id": "pat-002", "diagnosis": "Diabetes",     "insurance_id": "INS-5678", "treatment_notes": ""},
]

async def seed_data():
    from .models import Patient, Record
    async with SessionLocal() as db:
        for p in PATIENTS:
            existing = await db.get(Patient, p["id"])
            if not existing:
                db.add(Patient(**p))
        for r in RECORDS:
            existing = await db.get(Record, r["id"])
            if not existing:
                db.add(Record(**r))
        await db.commit()
