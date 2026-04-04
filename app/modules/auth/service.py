import uuid
from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.modules.auth.schemas import (
    CreateOrgRequest,
    LoginRequest,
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
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Token has expired")
    except jwt.InvalidTokenError:
        raise UnauthorizedError("Invalid token")


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, req: RegisterRequest) -> UserResponse:
        existing = await self.db.scalar(select(User).where(User.email == req.email))
        if existing:
            raise ConflictError("Email already registered")

        user = User(email=req.email, hashed_password=_hash_password(req.password))
        self.db.add(user)
        await self.db.flush()

        slug = req.email.split("@")[0].lower().replace(".", "-")[:50]
        org = Organization(name=req.email.split("@")[0], slug=f"{slug}-{user.id.hex[:6]}")
        self.db.add(org)
        await self.db.flush()

        member = OrganizationMember(user_id=user.id, org_id=org.id, role="owner")
        self.db.add(member)
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise ConflictError("Email already registered")
        await self.db.refresh(user)
        resp = UserResponse.model_validate(user)
        resp.org_id = org.id
        return resp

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
        user_id = payload.get("sub")
        if not user_id:
            raise UnauthorizedError("Invalid token")
        user = await self.db.get(User, uuid.UUID(user_id))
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
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise ConflictError("Slug already taken")
        await self.db.refresh(org)
        return OrgResponse.model_validate(org)

    async def get_org_member(self, org_id: uuid.UUID, user_id: uuid.UUID) -> OrganizationMember | None:
        return await self.db.scalar(
            select(OrganizationMember).where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user_id,
            )
        )
