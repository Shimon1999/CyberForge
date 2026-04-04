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
async def me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select as _select
    from app.models.organization import OrganizationMember as _OM
    member = await db.scalar(_select(_OM).where(_OM.user_id == current_user.id))
    resp = UserResponse.model_validate(current_user)
    resp.org_id = member.org_id if member else None
    return resp


@orgs_router.post("", response_model=OrgResponse, status_code=201)
async def create_org(
    req: CreateOrgRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await AuthService(db).create_org(req.name, req.slug, current_user)
