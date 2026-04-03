from passlib.context import CryptContext
from sqlalchemy import text
from .database import SessionLocal

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

USERS = [
    {"id": "user-001", "email": "alice@bank.io", "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "user-002", "email": "bob@bank.io",   "hashed_password": pwd.hash("password123"), "role": "customer", "is_admin": False},
    {"id": "admin-001","email": "admin@bank.io",  "hashed_password": pwd.hash("admin123"),    "role": "admin",    "is_admin": True},
]
ACCOUNTS = [
    {"id": "acct-001", "owner_id": "user-001", "balance": 50000.0, "currency": "USD", "internal_credit_score": 720, "ssn_last4": "1234"},
    {"id": "acct-002", "owner_id": "user-002", "balance": 25000.0, "currency": "USD", "internal_credit_score": 680, "ssn_last4": "5678"},
]

async def seed_data():
    from .models import User, Account
    async with SessionLocal() as db:
        for u in USERS:
            existing = await db.get(User, u["id"])
            if not existing:
                db.add(User(**u))
        for a in ACCOUNTS:
            existing = await db.get(Account, a["id"])
            if not existing:
                db.add(Account(**a))
        await db.commit()
