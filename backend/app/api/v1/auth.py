from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.services.auth import AuthService
from app.schemas.auth import (
    PasswordChangeRequest,
    UserCreate,
    UserLogin,
    UserResponse,
    TokenResponse,
)
from app.schemas.response import ApiResponse
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError, ConflictError
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", response_model=ApiResponse[TokenResponse])
async def register(
    user_create: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    """用户注册（成功后直接返回 token，前端无需再登录一次）"""
    service = AuthService(db)
    user = await service.register(user_create)
    await db.commit()
    await db.refresh(user)
    token = create_access_token({"sub": str(user.id), "username": user.username})
    return ApiResponse(
        success=True,
        data=TokenResponse(
            access_token=token,
            expires_in=settings.token_expire_hours * 3600,
            user=UserResponse.model_validate(user),
        ),
        message="注册成功",
    )


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(
    credentials: UserLogin,
    db: AsyncSession = Depends(get_db),
):
    """用户登录"""
    service = AuthService(db)
    user, token = await service.login(credentials.username, credentials.password)
    return ApiResponse(
        success=True,
        data=TokenResponse(
            access_token=token,
            expires_in=settings.token_expire_hours * 3600,
            user=UserResponse.model_validate(user),
        ),
    )


@router.post("/password", response_model=ApiResponse[dict])
async def change_password(
    payload: PasswordChangeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """修改当前登录用户的密码（需提供原密码）"""
    service = AuthService(db)
    try:
        await service.change_password(
            current_user.id, payload.current_password, payload.new_password
        )
    except ValidationError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return ApiResponse.ok({"changed": True}, "密码已更新，请使用新密码重新登录")
