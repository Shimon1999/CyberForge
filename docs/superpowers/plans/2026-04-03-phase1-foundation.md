# Phase 1: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Scaffold the full CyberForge project structure — FastAPI backend, React SPA frontend, Docker Compose dev environment, PostgreSQL, Redis, and a working Auth module (register, login, JWT, orgs/teams) with full test coverage.

**Architecture:** Modular monolith — FastAPI app with an `auth` module exposing a `AuthService` class, injected via FastAPI `Depends()`. All config from environment variables via pydantic-settings. Async SQLAlchemy 2.x with Alembic migrations.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy 2.x (async), Alembic, Pydantic v2, python-jose (JWT), passlib[bcrypt], Redis 7, PostgreSQL 15, React 18, TypeScript, Vite, TailwindCSS, Pytest, pytest-asyncio, httpx

---

## File Map

### Backend

| File | Responsibility |
|---|---|
| `app/main.py` | FastAPI app factory, router registration, global exception handler |
| `app/config.py` | All settings via pydantic-settings (reads from env vars) |
| `app/database.py` | Async SQLAlchemy engine, session factory, Base |
| `app/models/__init__.py` | Re-exports all models (so Alembic autogenerates correctly) |
| `app/models/user.py` | User ORM model |
| `app/models/organization.py` | Organization + OrganizationMember + APIToken ORM models |
| `app/shared/exceptions.py` | Typed app exceptions + global HTTP exception handler |
| `app/shared/deps.py` | FastAPI dependency: `get_db`, `get_current_user`, `require_org_member` |
| `app/modules/auth/schemas.py` | Pydantic v2 request/response schemas for auth endpoints |
| `app/modules/auth/service.py` | AuthService: register, login, refresh, create_org, invite_member |
| `app/modules/auth/router.py` | FastAPI router: POST /auth/register, /auth/login, /auth/refresh, /orgs |
| `migrations/env.py` | Alembic async env (generated + configured) |
| `alembic.ini` | Alembic config pointing to migrations/ |
| `requirements.txt` | All Python dependencies pinned |
| `docker-compose.yml` | Postgres, Redis services for local dev |
| `.env.example` | Template for required environment variables |

### Tests

| File | Covers |
|---|---|
| `tests/conftest.py` | Pytest fixtures: async DB session, test client, seeded test user/org |
| `tests/modules/auth/test_register.py` | User registration — success, duplicate email, validation |
| `tests/modules/auth/test_login.py` | Login — success, wrong password, JWT structure, refresh token |
| `tests/modules/auth/test_orgs.py` | Org creation, member invite, role enforcement |

### Frontend

| File | Responsibility |
|---|---|
| `frontend/package.json` | Dependencies: React 18, TypeScript, Vite, TailwindCSS, react-router-dom, axios |
| `frontend/vite.config.ts` | Vite config with API proxy to localhost:8000 |
| `frontend/tailwind.config.js` | TailwindCSS config |
| `frontend/src/main.tsx` | React entry point |
| `frontend/src/App.tsx` | Router setup (BrowserRouter, routes) |
| `frontend/src/api/client.ts` | Axios instance with base URL + JWT interceptor (auto-attach + refresh) |
| `frontend/src/api/auth.ts` | API functions: register(), login(), refreshToken() |
| `frontend/src/hooks/useAuth.ts` | Auth state hook: user, login(), logout(), isLoading |
| `frontend/src/pages/LoginPage.tsx` | Login form with error handling |
| `frontend/src/pages/RegisterPage.tsx` | Registration form |
| `frontend/src/pages/DashboardPage.tsx` | Placeholder dashboard (protected route) |
| `frontend/src/components/ProtectedRoute.tsx` | Redirects to /login if not authenticated |

---

## Task 1: Project Scaffold + Docker Compose

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `requirements.txt`
- Create: `app/__init__.py`, `app/main.py`, `app/config.py`

- [ ] **Step 1: Create the directory structure**

```bash
mkdir -p app/models app/modules/auth app/shared migrations tests/modules/auth
touch app/__init__.py app/models/__init__.py app/modules/__init__.py
touch app/modules/auth/__init__.py app/shared/__init__.py tests/__init__.py
touch tests/modules/__init__.py tests/modules/auth/__init__.py
```

- [ ] **Step 2: Create `requirements.txt`**

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
alembic==1.13.1
pydantic-settings==2.2.1
pydantic[email]==2.7.1
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
redis==5.0.4
httpx==0.27.0
pytest==8.2.0
pytest-asyncio==0.23.6
pytest-httpx==0.30.0
python-multipart==0.0.9
```

- [ ] **Step 3: Create `docker-compose.yml`**

```yaml
version: "3.9"

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_USER: cyberforge
      POSTGRES_PASSWORD: cyberforge
      POSTGRES_DB: cyberforge
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U cyberforge"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
```

- [ ] **Step 4: Create `.env.example`**

```
DATABASE_URL=postgresql+asyncpg://cyberforge:cyberforge@localhost/cyberforge
REDIS_URL=redis://localhost:6379
JWT_SECRET_KEY=change-me-to-a-long-random-secret
JWT_REFRESH_SECRET_KEY=change-me-to-another-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
ANTHROPIC_API_KEY=sk-ant-placeholder
DOCKER_HOST=unix:///var/run/docker.sock
BASE_DOMAIN=localhost
DEPLOYMENT_MODE=cloud
```

- [ ] **Step 5: Create `app/config.py`**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str

    jwt_secret_key: str
    jwt_refresh_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    anthropic_api_key: str = ""
    docker_host: str = "unix:///var/run/docker.sock"
    base_domain: str = "localhost"
    deployment_mode: str = "cloud"


settings = Settings()
```

- [ ] **Step 6: Create `app/database.py`**

```python
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
```

- [ ] **Step 7: Create `app/shared/exceptions.py`**

```python
from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail


class NotFoundError(AppError):
    def __init__(self, detail: str = "Not found"):
        super().__init__(404, detail)


class ConflictError(AppError):
    def __init__(self, detail: str = "Conflict"):
        super().__init__(409, detail)


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Unauthorized"):
        super().__init__(401, detail)


class ForbiddenError(AppError):
    def __init__(self, detail: str = "Forbidden"):
        super().__init__(403, detail)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
```

- [ ] **Step 8: Create `app/main.py`**

```python
from fastapi import FastAPI

from app.shared.exceptions import AppError, app_error_handler


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0")
    app.add_exception_handler(AppError, app_error_handler)
    return app


app = create_app()


@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 9: Start Docker services and verify**

```bash
cp .env.example .env
docker compose up -d
docker compose ps
```

Expected: both `postgres` and `redis` show as `healthy`.

- [ ] **Step 10: Install dependencies and start server**

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Expected: server starts, `curl http://localhost:8000/health` returns `{"status":"ok"}`.

- [ ] **Step 11: Commit**

```bash
git init
echo ".env" >> .gitignore
echo "__pycache__/" >> .gitignore
echo ".pytest_cache/" >> .gitignore
echo "*.pyc" >> .gitignore
git add docker-compose.yml .env.example requirements.txt app/ .gitignore
git commit -m "feat: project scaffold, config, DB engine, exception handler"
```

---

## Task 2: ORM Models

**Files:**
- Create: `app/models/user.py`
- Create: `app/models/organization.py`
- Modify: `app/models/__init__.py`

- [ ] **Step 1: Create `app/models/user.py`**

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 2: Create `app/models/organization.py`**

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrganizationMember(Base):
    __tablename__ = "organization_members"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="member")  # owner | admin | member
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class APIToken(Base):
    __tablename__ = "api_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 3: Update `app/models/__init__.py`**

```python
from app.models.organization import APIToken, Organization, OrganizationMember
from app.models.user import User

__all__ = ["User", "Organization", "OrganizationMember", "APIToken"]
```

- [ ] **Step 4: Commit**

```bash
git add app/models/
git commit -m "feat: User, Organization, OrganizationMember, APIToken ORM models"
```

---

## Task 3: Alembic Migrations

**Files:**
- Create: `alembic.ini`
- Create: `migrations/env.py`
- Create: `migrations/versions/` (first migration generated)

- [ ] **Step 1: Initialize Alembic**

```bash
alembic init migrations
```

- [ ] **Step 2: Replace `migrations/env.py` entirely**

```python
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import settings
from app.database import Base
import app.models  # noqa: F401 — ensures all models are registered

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: Generate the initial migration**

```bash
alembic revision --autogenerate -m "initial schema"
```

Expected: creates `migrations/versions/<hash>_initial_schema.py` with `op.create_table` calls for all 4 tables.

- [ ] **Step 4: Run the migration**

```bash
alembic upgrade head
```

Expected output ends with: `Running upgrade  -> <hash>, initial schema`

- [ ] **Step 5: Verify tables exist**

```bash
docker compose exec postgres psql -U cyberforge -c "\dt"
```

Expected: lists `users`, `organizations`, `organization_members`, `api_tokens`.

- [ ] **Step 6: Commit**

```bash
git add alembic.ini migrations/
git commit -m "feat: Alembic async migrations, initial schema"
```

---

## Task 4: Auth Schemas + Service

**Files:**
- Create: `app/modules/auth/schemas.py`
- Create: `app/modules/auth/service.py`
- Create: `app/shared/deps.py`

- [ ] **Step 1: Create `app/modules/auth/schemas.py`**

```python
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class CreateOrgRequest(BaseModel):
    name: str
    slug: str


class OrgResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime

    model_config = {"from_attributes": True}


class OrgMemberResponse(BaseModel):
    user_id: uuid.UUID
    org_id: uuid.UUID
    role: str
    joined_at: datetime

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: Create `app/modules/auth/service.py`**

```python
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.modules.auth.schemas import (
    CreateOrgRequest,
    LoginRequest,
    OrgMemberResponse,
    OrgResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.shared.exceptions import ConflictError, NotFoundError, UnauthorizedError

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _hash_password(password: str) -> str:
    return pwd_context.hash(password)


def _verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _create_token(data: dict, secret: str, expire_delta: timedelta) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + expire_delta
    return jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)


def _decode_token(token: str, secret: str) -> dict:
    try:
        return jwt.decode(token, secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        raise UnauthorizedError("Invalid or expired token")


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, req: RegisterRequest) -> UserResponse:
        existing = await self.db.scalar(select(User).where(User.email == req.email))
        if existing:
            raise ConflictError("Email already registered")

        user = User(email=req.email, hashed_password=_hash_password(req.password))
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return UserResponse.model_validate(user)

    async def login(self, req: LoginRequest) -> TokenResponse:
        user = await self.db.scalar(select(User).where(User.email == req.email))
        if not user or not _verify_password(req.password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password")

        access_token = _create_token(
            {"sub": str(user.id), "type": "access"},
            settings.jwt_secret_key,
            timedelta(minutes=settings.access_token_expire_minutes),
        )
        refresh_token = _create_token(
            {"sub": str(user.id), "type": "refresh"},
            settings.jwt_refresh_secret_key,
            timedelta(days=settings.refresh_token_expire_days),
        )
        return TokenResponse(access_token=access_token, refresh_token=refresh_token)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        payload = _decode_token(refresh_token, settings.jwt_refresh_secret_key)
        if payload.get("type") != "refresh":
            raise UnauthorizedError("Invalid token type")

        user_id = payload.get("sub")
        user = await self.db.get(User, uuid.UUID(user_id))
        if not user:
            raise UnauthorizedError("User not found")

        access_token = _create_token(
            {"sub": str(user.id), "type": "access"},
            settings.jwt_secret_key,
            timedelta(minutes=settings.access_token_expire_minutes),
        )
        new_refresh = _create_token(
            {"sub": str(user.id), "type": "refresh"},
            settings.jwt_refresh_secret_key,
            timedelta(days=settings.refresh_token_expire_days),
        )
        return TokenResponse(access_token=access_token, refresh_token=new_refresh)

    async def get_user_by_token(self, token: str) -> User:
        payload = _decode_token(token, settings.jwt_secret_key)
        if payload.get("type") != "access":
            raise UnauthorizedError("Invalid token type")
        user = await self.db.get(User, uuid.UUID(payload["sub"]))
        if not user:
            raise UnauthorizedError("User not found")
        return user

    async def create_org(self, name: str, slug: str, owner: User) -> OrgResponse:
        existing = await self.db.scalar(select(Organization).where(Organization.slug == slug))
        if existing:
            raise ConflictError("Slug already taken")

        org = Organization(name=name, slug=slug)
        self.db.add(org)
        await self.db.flush()

        member = OrganizationMember(user_id=owner.id, org_id=org.id, role="owner")
        self.db.add(member)
        await self.db.commit()
        await self.db.refresh(org)
        return OrgResponse.model_validate(org)

    async def get_org_member(self, org_id: uuid.UUID, user_id: uuid.UUID) -> OrganizationMember | None:
        return await self.db.scalar(
            select(OrganizationMember).where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user_id,
            )
        )
```

- [ ] **Step 3: Create `app/shared/deps.py`**

```python
import uuid

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.organization import OrganizationMember
from app.models.user import User
from app.modules.auth.service import AuthService
from app.shared.exceptions import ForbiddenError, UnauthorizedError


async def get_current_user(
    authorization: str = Header(...),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization.startswith("Bearer "):
        raise UnauthorizedError("Missing Bearer token")
    token = authorization.removeprefix("Bearer ")
    service = AuthService(db)
    return await service.get_user_by_token(token)


async def require_org_member(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMember:
    service = AuthService(db)
    member = await service.get_org_member(org_id, current_user.id)
    if not member:
        raise ForbiddenError("Not a member of this organization")
    return member
```

- [ ] **Step 4: Commit**

```bash
git add app/modules/auth/schemas.py app/modules/auth/service.py app/shared/deps.py
git commit -m "feat: AuthService with register, login, JWT refresh, org creation"
```

---

## Task 5: Auth Router

**Files:**
- Create: `app/modules/auth/router.py`
- Modify: `app/main.py`

- [ ] **Step 1: Create `app/modules/auth/router.py`**

```python
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.schemas import (
    CreateOrgRequest,
    LoginRequest,
    OrgResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.modules.auth.service import AuthService
from app.shared.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])
orgs_router = APIRouter(prefix="/orgs", tags=["orgs"])


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).register(req)


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).login(req)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).refresh(req.refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    return current_user


@orgs_router.post("", response_model=OrgResponse, status_code=201)
async def create_org(
    req: CreateOrgRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await AuthService(db).create_org(req.name, req.slug, current_user)
```

- [ ] **Step 2: Update `app/main.py` to register routers**

```python
from fastapi import FastAPI

from app.modules.auth.router import orgs_router, router as auth_router
from app.shared.exceptions import AppError, app_error_handler


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0")
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(auth_router)
    app.include_router(orgs_router)
    return app


app = create_app()


@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 3: Verify endpoints with curl**

```bash
# Register
curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}' | python3 -m json.tool

# Login
curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}' | python3 -m json.tool
```

Expected: register returns `{id, email, created_at}`, login returns `{access_token, refresh_token, token_type}`.

- [ ] **Step 4: Commit**

```bash
git add app/modules/auth/router.py app/main.py
git commit -m "feat: auth + orgs REST endpoints"
```

---

## Task 6: Auth Tests

**Files:**
- Create: `tests/conftest.py`
- Create: `tests/modules/auth/test_register.py`
- Create: `tests/modules/auth/test_login.py`
- Create: `tests/modules/auth/test_orgs.py`
- Create: `pytest.ini`

- [ ] **Step 1: Create `pytest.ini`**

```ini
[pytest]
asyncio_mode = auto
```

- [ ] **Step 2: Create `tests/conftest.py`**

```python
import asyncio
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.modules.auth.service import _hash_password

TEST_DB_URL = "postgresql+asyncpg://cyberforge:cyberforge@localhost/cyberforge_test"

test_engine = create_async_engine(TEST_DB_URL)
TestSessionLocal = async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_test_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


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
```

- [ ] **Step 3: Create `tests/modules/auth/test_register.py`**

```python
import pytest


@pytest.mark.asyncio
async def test_register_success(client):
    resp = await client.post("/auth/register", json={"email": "new@example.com", "password": "pass1234"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "new@example.com"
    assert "id" in body
    assert "hashed_password" not in body


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    payload = {"email": "dup@example.com", "password": "pass1234"}
    await client.post("/auth/register", json=payload)
    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 409
    assert "already registered" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_register_invalid_email(client):
    resp = await client.post("/auth/register", json={"email": "not-an-email", "password": "pass1234"})
    assert resp.status_code == 422
```

- [ ] **Step 4: Run register tests — expect PASS**

First create the test database:
```bash
docker compose exec postgres psql -U cyberforge -c "CREATE DATABASE cyberforge_test;"
```

Then run:
```bash
pytest tests/modules/auth/test_register.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Create `tests/modules/auth/test_login.py`**

```python
import pytest
from jose import jwt

from app.config import settings


@pytest.mark.asyncio
async def test_login_success(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "wrong"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_email(client):
    resp = await client.post("/auth/login", json={"email": "nobody@example.com", "password": "pass"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_access_token_contains_user_id(client, test_user):
    resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    token = resp.json()["access_token"]
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    assert payload["sub"] == str(test_user.id)
    assert payload["type"] == "access"


@pytest.mark.asyncio
async def test_refresh_token_flow(client, test_user):
    login_resp = await client.post("/auth/login", json={"email": test_user.email, "password": "password123"})
    refresh_token = login_resp.json()["refresh_token"]

    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_me_endpoint(client, test_user, auth_headers):
    resp = await client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == test_user.email


@pytest.mark.asyncio
async def test_me_without_token(client):
    resp = await client.get("/auth/me")
    assert resp.status_code in (401, 422)
```

- [ ] **Step 6: Run login tests — expect PASS**

```bash
pytest tests/modules/auth/test_login.py -v
```

Expected: 7 passed.

- [ ] **Step 7: Create `tests/modules/auth/test_orgs.py`**

```python
import pytest


@pytest.mark.asyncio
async def test_create_org_success(client, auth_headers):
    resp = await client.post("/orgs", json={"name": "Acme Security", "slug": "acme"}, headers=auth_headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["slug"] == "acme"
    assert body["name"] == "Acme Security"


@pytest.mark.asyncio
async def test_create_org_duplicate_slug(client, auth_headers):
    await client.post("/orgs", json={"name": "First", "slug": "unique-slug-1"}, headers=auth_headers)
    resp = await client.post("/orgs", json={"name": "Second", "slug": "unique-slug-1"}, headers=auth_headers)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_create_org_requires_auth(client):
    resp = await client.post("/orgs", json={"name": "No Auth", "slug": "no-auth"})
    assert resp.status_code in (401, 422)
```

- [ ] **Step 8: Run org tests — expect PASS**

```bash
pytest tests/modules/auth/test_orgs.py -v
```

Expected: 3 passed.

- [ ] **Step 9: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all 13 tests pass.

- [ ] **Step 10: Commit**

```bash
git add tests/ pytest.ini
git commit -m "test: full auth test suite — register, login, JWT, orgs"
```

---

## Task 7: React Frontend Scaffold

**Files:** All files under `frontend/`

- [ ] **Step 1: Scaffold React + Vite + TypeScript**

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend && npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
npm install react-router-dom axios
```

- [ ] **Step 2: Configure `frontend/tailwind.config.js`**

```js
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: {} },
  plugins: [],
}
```

- [ ] **Step 3: Replace `frontend/src/index.css`**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

- [ ] **Step 4: Create `frontend/vite.config.ts`**

```ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/auth': 'http://localhost:8000',
      '/orgs': 'http://localhost:8000',
    }
  }
})
```

- [ ] **Step 5: Create `frontend/src/api/client.ts`**

```ts
import axios from 'axios'

const client = axios.create({ baseURL: '' })

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true
      const refresh = localStorage.getItem('refresh_token')
      if (refresh) {
        try {
          const { data } = await axios.post('/auth/refresh', { refresh_token: refresh })
          localStorage.setItem('access_token', data.access_token)
          localStorage.setItem('refresh_token', data.refresh_token)
          original.headers.Authorization = `Bearer ${data.access_token}`
          return client(original)
        } catch {
          localStorage.clear()
          window.location.href = '/login'
        }
      }
    }
    return Promise.reject(error)
  }
)

export default client
```

- [ ] **Step 6: Create `frontend/src/api/auth.ts`**

```ts
import client from './client'

export interface User { id: string; email: string; created_at: string }
export interface TokenResponse { access_token: string; refresh_token: string; token_type: string }

export const authApi = {
  register: (email: string, password: string) =>
    client.post<User>('/auth/register', { email, password }),

  login: (email: string, password: string) =>
    client.post<TokenResponse>('/auth/login', { email, password }),

  me: () => client.get<User>('/auth/me'),
}
```

- [ ] **Step 7: Create `frontend/src/hooks/useAuth.ts`**

```ts
import { useState, useEffect, useCallback } from 'react'
import { authApi, User } from '../api/auth'

export function useAuth() {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (!token) { setIsLoading(false); return }
    authApi.me()
      .then(({ data }) => setUser(data))
      .catch(() => localStorage.clear())
      .finally(() => setIsLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const { data } = await authApi.login(email, password)
    localStorage.setItem('access_token', data.access_token)
    localStorage.setItem('refresh_token', data.refresh_token)
    const me = await authApi.me()
    setUser(me.data)
  }, [])

  const logout = useCallback(() => {
    localStorage.clear()
    setUser(null)
  }, [])

  return { user, isLoading, login, logout }
}
```

- [ ] **Step 8: Create `frontend/src/components/ProtectedRoute.tsx`**

```tsx
import { Navigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  if (isLoading) return <div className="flex items-center justify-center h-screen">Loading...</div>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}
```

- [ ] **Step 9: Create `frontend/src/pages/LoginPage.tsx`**

```tsx
import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await login(email, password)
      navigate('/dashboard')
    } catch {
      setError('Invalid email or password')
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      <div className="bg-gray-900 p-8 rounded-lg shadow-lg w-full max-w-md">
        <h1 className="text-2xl font-bold text-white mb-6">CyberForge</h1>
        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="email" value={email} onChange={e => setEmail(e.target.value)}
            placeholder="Email" required
            className="w-full px-4 py-2 bg-gray-800 text-white rounded border border-gray-700 focus:outline-none focus:border-green-500"
          />
          <input
            type="password" value={password} onChange={e => setPassword(e.target.value)}
            placeholder="Password" required
            className="w-full px-4 py-2 bg-gray-800 text-white rounded border border-gray-700 focus:outline-none focus:border-green-500"
          />
          {error && <p className="text-red-400 text-sm">{error}</p>}
          <button type="submit"
            className="w-full py-2 bg-green-600 hover:bg-green-500 text-white font-semibold rounded transition">
            Sign In
          </button>
        </form>
        <p className="text-gray-400 text-sm mt-4">
          No account? <Link to="/register" className="text-green-400 hover:underline">Register</Link>
        </p>
      </div>
    </div>
  )
}
```

- [ ] **Step 10: Create `frontend/src/pages/RegisterPage.tsx`**

```tsx
import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { authApi } from '../api/auth'
import { useAuth } from '../hooks/useAuth'

export function RegisterPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await authApi.register(email, password)
      await login(email, password)
      navigate('/dashboard')
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Registration failed')
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      <div className="bg-gray-900 p-8 rounded-lg shadow-lg w-full max-w-md">
        <h1 className="text-2xl font-bold text-white mb-6">Create Account</h1>
        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="email" value={email} onChange={e => setEmail(e.target.value)}
            placeholder="Email" required
            className="w-full px-4 py-2 bg-gray-800 text-white rounded border border-gray-700 focus:outline-none focus:border-green-500"
          />
          <input
            type="password" value={password} onChange={e => setPassword(e.target.value)}
            placeholder="Password" required minLength={8}
            className="w-full px-4 py-2 bg-gray-800 text-white rounded border border-gray-700 focus:outline-none focus:border-green-500"
          />
          {error && <p className="text-red-400 text-sm">{error}</p>}
          <button type="submit"
            className="w-full py-2 bg-green-600 hover:bg-green-500 text-white font-semibold rounded transition">
            Create Account
          </button>
        </form>
        <p className="text-gray-400 text-sm mt-4">
          Have an account? <Link to="/login" className="text-green-400 hover:underline">Sign in</Link>
        </p>
      </div>
    </div>
  )
}
```

- [ ] **Step 11: Create `frontend/src/pages/DashboardPage.tsx`**

```tsx
import { useAuth } from '../hooks/useAuth'

export function DashboardPage() {
  const { user, logout } = useAuth()

  return (
    <div className="min-h-screen bg-gray-950 text-white p-8">
      <div className="max-w-4xl mx-auto">
        <div className="flex justify-between items-center mb-8">
          <h1 className="text-3xl font-bold">CyberForge</h1>
          <div className="flex items-center gap-4">
            <span className="text-gray-400 text-sm">{user?.email}</span>
            <button onClick={logout}
              className="px-4 py-1 text-sm text-gray-400 border border-gray-700 rounded hover:border-gray-500">
              Sign out
            </button>
          </div>
        </div>
        <div className="bg-gray-900 rounded-lg p-8 text-center text-gray-500">
          <p className="text-lg">No environments yet.</p>
          <p className="text-sm mt-2">Environment builder coming in Phase 3.</p>
        </div>
      </div>
    </div>
  )
}
```

- [ ] **Step 12: Create `frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Route, Routes, Navigate } from 'react-router-dom'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { DashboardPage } from './pages/DashboardPage'
import { ProtectedRoute } from './components/ProtectedRoute'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/dashboard" element={
          <ProtectedRoute><DashboardPage /></ProtectedRoute>
        } />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 13: Update `frontend/src/main.tsx`**

```tsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
```

- [ ] **Step 14: Start frontend and verify**

```bash
cd frontend && npm run dev
```

Open http://localhost:5173 — should show login page. Register a user, login, land on dashboard, see your email, sign out returns to login.

- [ ] **Step 15: Commit**

```bash
cd frontend
git add .
git commit -m "feat: React SPA with auth pages, protected routes, JWT interceptor"
```

---

## Phase 1 Complete — Verification Checklist

- [ ] `pytest tests/ -v` — all 13 tests pass
- [ ] `curl http://localhost:8000/health` → `{"status":"ok"}`
- [ ] Register → Login → Dashboard → Logout flow works in browser
- [ ] `alembic current` shows the current migration head
- [ ] `docker compose ps` — postgres and redis healthy

**Next:** Phase 2 plan — Generator module (vulnerability templates + LLM customization).
