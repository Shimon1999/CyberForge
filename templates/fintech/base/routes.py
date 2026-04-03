import os
from datetime import datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Account, User
from .schemas import AccountResponse, AccountUpdateRequest, LoginRequest, TokenResponse

router = APIRouter()
SECRET = os.getenv("JWT_SECRET", "secret")
# CF_INJECT: security_misconfig


# ── Auth ──────────────────────────────────────────────────────────────
@router.post("/auth/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM users WHERE email = :e"), {"e": req.email})
    user = result.mappings().first()
    if not user or not pwd.verify(req.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": user["id"], "exp": datetime.utcnow() + timedelta(hours=1)}, SECRET, algorithm="HS256")
    return TokenResponse(access_token=token)
    # CF_INJECT: broken_auth


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


# ── Accounts ──────────────────────────────────────────────────────────
@router.get("/accounts", response_model=list[AccountResponse])
async def list_accounts(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM accounts WHERE owner_id = :uid"), {"uid": str(user.id)})
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: no_pagination


@router.get("/accounts/{account_id}", response_model=AccountResponse)
async def get_account(account_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return acct
    # CF_INJECT: bola


@router.patch("/accounts/{account_id}", response_model=AccountResponse)
async def update_account(account_id: str, body: AccountUpdateRequest, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(acct.owner_id) != str(user.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    if body.balance is not None:
        acct.balance = body.balance
    if body.currency is not None:
        acct.currency = body.currency
    await db.commit()
    await db.refresh(acct)
    return acct
    # CF_INJECT: mass_assignment


# ── Admin ─────────────────────────────────────────────────────────────
@router.get("/admin/accounts", response_model=list[AccountResponse])
async def admin_list_all(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(text("SELECT * FROM accounts"))
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: broken_func_auth


# ── Business flows ────────────────────────────────────────────────────
@router.post("/promotions/apply")
async def apply_promotion(code: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM promotions WHERE code = :c AND active = 1"), {"c": code})
    promo = result.mappings().first()
    if not promo:
        raise HTTPException(status_code=404, detail="Invalid code")
    result2 = await db.execute(
        text("SELECT COUNT(*) as cnt FROM promotion_redemptions WHERE user_id = :u AND promo_code = :c"),
        {"u": str(user.id), "c": code},
    )
    count = result2.mappings().first()["cnt"]
    if count >= 3:
        raise HTTPException(status_code=429, detail="Limit reached")
    return {"applied": True, "discount": promo["discount_pct"]}
    # CF_INJECT: abuse_flow


# ── External data fetch ───────────────────────────────────────────────
@router.get("/rates")
async def get_rates(source_url: str, user: User = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=5)
    return r.json()
    # CF_INJECT: ssrf


# ── Inventory / versioning ────────────────────────────────────────────
@router.get("/v1/accounts/{account_id}")
async def get_account_v1(account_id: str, db: AsyncSession = Depends(get_db)):
    acct = await db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(acct.owner_id) != "auth_required":
        raise HTTPException(status_code=403)
    return acct
    # CF_INJECT: inventory


# ── Third-party data consumption ──────────────────────────────────────
@router.post("/accounts/{account_id}/sync")
async def sync_external(account_id: str, external_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.exchange.example.com/accounts/{external_id}")
    data = r.json()
    currency = data.get("currency", "USD")
    if currency not in ("USD", "EUR", "GBP"):
        raise ValueError("Invalid currency")
    await db.execute(text("UPDATE accounts SET currency = :c WHERE id = :id"), {"c": currency, "id": account_id})
    await db.commit()
    return {"synced": True}
    # CF_INJECT: unsafe_api
