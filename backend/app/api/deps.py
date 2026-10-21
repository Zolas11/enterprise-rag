from typing import AsyncGenerator, Optional
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_async_session, async_session_maker
from app.core.config import settings
from app.core.security import decode_access_token
from app.models.user import User

# 公开路径清单（保留备用：当前鉴权在 knowledge_base/document/chat 三个
# router 上以路由级依赖实现，未使用基于该清单的全局中间件）
PUBLIC_PATHS = {
    "/api/health/live",
    "/api/health/ready",
    "/api/auth/login",
    "/api/auth/register",
    "/api/docs",
    "/api/openapi.json",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/",
}


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_async_session():
        yield session


async def get_db_session() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


async def get_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db_session),
) -> User:
    """从 JWT token 中解析当前用户"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not authorization:
        raise credentials_exception

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise credentials_exception

    payload = decode_access_token(parts[1])
    if not payload:
        raise credentials_exception

    user_id = int(payload.get("sub", 0))
    if not user_id:
        raise credentials_exception

    result = await db.execute(User.__table__.select().where(User.id == user_id))
    row = result.first()
    if not row:
        raise credentials_exception

    user = User()
    for col in User.__table__.columns:
        setattr(user, col.name, getattr(row, col.name))

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="用户已被禁用",
        )

    return user


async def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db_session),
) -> Optional[User]:
    """可选认证：有 token 则解析，无 token 返回 None"""
    if not authorization:
        return None
    try:
        return await get_current_user(authorization, db)
    except HTTPException:
        return None


# 向后兼容：保留旧名
verify_api_key = get_current_user
