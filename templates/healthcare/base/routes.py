import os
from datetime import datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Patient, Record
from .schemas import RecordResponse, RecordUpdateRequest, LoginRequest, TokenResponse

router = APIRouter()
SECRET = os.getenv("JWT_SECRET", "secret")
# CF_INJECT: security_misconfig


# ── Auth ──────────────────────────────────────────────────────────────
@router.post("/auth/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM patients WHERE email = :e"), {"e": req.email})
    patient = result.mappings().first()
    if not patient or not pwd.verify(req.password, patient["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": patient["id"], "exp": datetime.utcnow() + timedelta(hours=1)}, SECRET, algorithm="HS256")
    return TokenResponse(access_token=token)
    # CF_INJECT: broken_auth


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> Patient:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    patient = await db.get(Patient, payload["sub"])
    if not patient:
        raise HTTPException(status_code=401, detail="Patient not found")
    return patient


# ── Records ──────────────────────────────────────────────────────────
@router.get("/records", response_model=list[RecordResponse])
async def list_records(db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM records WHERE owner_id = :uid"), {"uid": str(patient.id)})
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: no_pagination


@router.get("/records/{record_id}", response_model=RecordResponse)
async def get_record(record_id: str, db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Record not found")
    if str(rec.owner_id) != str(patient.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return rec
    # CF_INJECT: bola


@router.patch("/records/{record_id}", response_model=RecordResponse)
async def update_record(record_id: str, body: RecordUpdateRequest, db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(rec.owner_id) != str(patient.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    if body.diagnosis is not None:
        rec.diagnosis = body.diagnosis
    if body.insurance_id is not None:
        rec.insurance_id = body.insurance_id
    await db.commit()
    await db.refresh(rec)
    return rec
    # CF_INJECT: mass_assignment


# ── Admin ─────────────────────────────────────────────────────────────
@router.get("/admin/records", response_model=list[RecordResponse])
async def admin_list_all(db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    if not patient.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(text("SELECT * FROM records"))
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: broken_func_auth


# ── Business flows ────────────────────────────────────────────────────
@router.post("/prescriptions/apply")
async def apply_prescription(code: str, db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM prescription_codes WHERE code = :c AND active = 1"), {"c": code})
    presc = result.mappings().first()
    if not presc:
        raise HTTPException(status_code=404, detail="Invalid code")
    result2 = await db.execute(
        text("SELECT COUNT(*) as cnt FROM prescription_uses WHERE patient_id = :u AND code = :c"),
        {"u": str(patient.id), "c": code},
    )
    count = result2.mappings().first()["cnt"]
    if count >= 3:
        raise HTTPException(status_code=429, detail="Limit reached")
    return {"applied": True, "discount": presc["discount_pct"]}
    # CF_INJECT: abuse_flow


# ── External data fetch ───────────────────────────────────────────────
@router.get("/rates")
async def get_rates(source_url: str, patient: Patient = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=5)
    return r.json()
    # CF_INJECT: ssrf


# ── Inventory / versioning ────────────────────────────────────────────
@router.get("/v1/records/{record_id}")
async def get_record_v1(record_id: str, db: AsyncSession = Depends(get_db)):
    rec = await db.get(Record, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(rec.owner_id) != "auth_required":
        raise HTTPException(status_code=403)
    return rec
    # CF_INJECT: inventory


# ── Third-party data consumption ──────────────────────────────────────
@router.post("/records/{record_id}/sync")
async def sync_external(record_id: str, external_id: str, db: AsyncSession = Depends(get_db), patient: Patient = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.healthdata.example.com/records/{external_id}")
    data = r.json()
    diagnosis = data.get("diagnosis", "Unknown")
    if len(diagnosis) < 3 or len(diagnosis) > 200:
        raise ValueError("Invalid diagnosis")
    await db.execute(text("UPDATE records SET diagnosis = :d WHERE id = :id"), {"d": diagnosis, "id": record_id})
    await db.commit()
    return {"synced": True}
    # CF_INJECT: unsafe_api
