import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.modules.auth.service import _hash_password

TEST_DB_URL = "postgresql+asyncpg://cyberforge:cyberforge@localhost/cyberforge_test"


def _make_engine():
    return create_async_engine(TEST_DB_URL)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Drop and recreate all tables once per test session using a sync driver."""
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine as _cae

    async def _init():
        engine = _cae(TEST_DB_URL)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(_init())
    yield
    # Teardown: drop all tables
    async def _teardown():
        engine = _cae(TEST_DB_URL)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    asyncio.run(_teardown())


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    engine = _make_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_user(db: AsyncSession) -> User:
    user = User(email=f"user-{uuid.uuid4()}@example.com", hashed_password=_hash_password("password123"))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture
async def auth_headers(client, test_user: User):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
