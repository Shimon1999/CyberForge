import uuid
from typing import Annotated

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


# Dependency that provides both current user AND the db session they used
async def get_current_user_and_db(
    authorization: str = Header(...),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, AsyncSession]:
    if not authorization.startswith("Bearer "):
        raise UnauthorizedError("Missing Bearer token")
    token = authorization.removeprefix("Bearer ")
    service = AuthService(db)
    user = await service.get_user_by_token(token)
    return user, db


async def require_org_member(
    org_id: uuid.UUID,
    user_and_db: tuple[User, AsyncSession] = Depends(get_current_user_and_db),
) -> OrganizationMember:
    current_user, db = user_and_db
    service = AuthService(db)
    member = await service.get_org_member(org_id, current_user.id)
    if not member:
        raise ForbiddenError("Not a member of this organization")
    return member
