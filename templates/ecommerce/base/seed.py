from passlib.context import CryptContext
from .database import SessionLocal

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

CUSTOMERS = [
    {"id": "cust-001", "email": "alice@shop.io", "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "cust-002", "email": "bob@shop.io",   "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "admin-001","email": "admin@shop.io",  "hashed_password": pwd.hash("admin123"),    "role": "admin",    "is_admin": True},
]
ORDERS = [
    {"id": "order-001", "owner_id": "cust-001", "total": 299.99, "status": "pending",  "promo_code": ""},
    {"id": "order-002", "owner_id": "cust-002", "total": 149.50, "status": "shipped",  "promo_code": ""},
]

async def seed_data():
    from .models import Customer, Order
    async with SessionLocal() as db:
        for c in CUSTOMERS:
            existing = await db.get(Customer, c["id"])
            if not existing:
                db.add(Customer(**c))
        for o in ORDERS:
            existing = await db.get(Order, o["id"])
            if not existing:
                db.add(Order(**o))
        await db.commit()
