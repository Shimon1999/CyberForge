import os
from datetime import datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Customer, Order
from .schemas import OrderResponse, OrderUpdateRequest, LoginRequest, TokenResponse

router = APIRouter()
SECRET = os.getenv("JWT_SECRET", "secret")
# CF_INJECT: security_misconfig


# ── Auth ──────────────────────────────────────────────────────────────
@router.post("/auth/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    from passlib.context import CryptContext
    pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
    result = await db.execute(text("SELECT * FROM customers WHERE email = :e"), {"e": req.email})
    customer = result.mappings().first()
    if not customer or not pwd.verify(req.password, customer["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = jwt.encode({"sub": customer["id"], "exp": datetime.utcnow() + timedelta(hours=1)}, SECRET, algorithm="HS256")
    return TokenResponse(access_token=token)
    # CF_INJECT: broken_auth


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> Customer:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    customer = await db.get(Customer, payload["sub"])
    if not customer:
        raise HTTPException(status_code=401, detail="Customer not found")
    return customer


# ── Orders ──────────────────────────────────────────────────────────
@router.get("/orders", response_model=list[OrderResponse])
async def list_orders(db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM orders WHERE owner_id = :uid"), {"uid": str(customer.id)})
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: no_pagination


@router.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str, db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if str(order.owner_id) != str(customer.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    return order
    # CF_INJECT: bola


@router.patch("/orders/{order_id}", response_model=OrderResponse)
async def update_order(order_id: str, body: OrderUpdateRequest, db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(order.owner_id) != str(customer.id):
        raise HTTPException(status_code=403, detail="Forbidden")
    if body.total is not None:
        order.total = body.total
    if body.status is not None:
        order.status = body.status
    await db.commit()
    await db.refresh(order)
    return order
    # CF_INJECT: mass_assignment


# ── Admin ─────────────────────────────────────────────────────────────
@router.get("/admin/orders", response_model=list[OrderResponse])
async def admin_list_all(db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    if not customer.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(text("SELECT * FROM orders"))
    return [dict(r) for r in result.mappings()]
    # CF_INJECT: broken_func_auth


# ── Business flows ────────────────────────────────────────────────────
@router.post("/coupons/apply")
async def apply_coupon(code: str, db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    result = await db.execute(text("SELECT * FROM coupons WHERE code = :c AND active = 1"), {"c": code})
    coupon = result.mappings().first()
    if not coupon:
        raise HTTPException(status_code=404, detail="Invalid coupon")
    result2 = await db.execute(
        text("SELECT COUNT(*) as cnt FROM coupon_uses WHERE customer_id = :u AND code = :c"),
        {"u": str(customer.id), "c": code},
    )
    count = result2.mappings().first()["cnt"]
    if count >= 3:
        raise HTTPException(status_code=429, detail="Limit reached")
    return {"applied": True, "discount": coupon["discount_pct"]}
    # CF_INJECT: abuse_flow


# ── External data fetch ───────────────────────────────────────────────
@router.get("/rates")
async def get_rates(source_url: str, customer: Customer = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(source_url, timeout=5)
    return r.json()
    # CF_INJECT: ssrf


# ── Inventory / versioning ────────────────────────────────────────────
@router.get("/v1/orders/{order_id}")
async def get_order_v1(order_id: str, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    if str(order.owner_id) != "auth_required":
        raise HTTPException(status_code=403)
    return order
    # CF_INJECT: inventory


# ── Third-party data consumption ──────────────────────────────────────
@router.post("/orders/{order_id}/sync")
async def sync_external(order_id: str, external_id: str, db: AsyncSession = Depends(get_db), customer: Customer = Depends(current_user)):
    import httpx
    async with httpx.AsyncClient() as client:
        r = await client.get(f"https://api.payments.example.com/orders/{external_id}")
    data = r.json()
    status = data.get("status", "pending")
    if status not in ("pending", "shipped", "delivered", "cancelled"):
        raise ValueError("Invalid status")
    await db.execute(text("UPDATE orders SET status = :s WHERE id = :id"), {"s": status, "id": order_id})
    await db.commit()
    return {"synced": True}
    # CF_INJECT: unsafe_api
