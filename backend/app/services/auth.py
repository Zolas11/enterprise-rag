from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.models.user import User
from app.schemas.auth import UserCreate, UserResponse, TokenResponse
from app.core.security import hash_password, verify_password, create_access_token
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError, ConflictError
from app.core.logging import get_logger

logger = get_logger(__name__)


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, user_create: UserCreate) -> User:
        # 检查用户名是否已存在
        result = await self.db.execute(
            select(User).where(User.username == user_create.username)
        )
        if result.scalar_one_or_none():
            raise ConflictError(f"用户名 '{user_create.username}' 已存在")

        # 检查邮箱是否已存在
        result = await self.db.execute(
            select(User).where(User.email == user_create.email)
        )
        if result.scalar_one_or_none():
            raise ConflictError(f"邮箱 '{user_create.email}' 已存在")

        user = User(
            username=user_create.username,
            email=user_create.email,
            hashed_password=hash_password(user_create.password),
            is_active=True,
            is_admin=False,
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        logger.info(f"用户注册成功: {user.username}")
        return user

    async def login(self, username: str, password: str) -> tuple[User, str]:
        result = await self.db.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()
        if not user:
            raise NotFoundError("用户", username)
        if not user.is_active:
            raise ValidationError("用户已被禁用")
        if not verify_password(password, user.hashed_password):
            raise ValidationError("用户名或密码错误")

        token = create_access_token({"sub": str(user.id), "username": user.username})
        logger.info(f"用户登录成功: {user.username}")
        return user, token

    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def change_password(
        self, user_id: int, current_password: str, new_password: str
    ) -> User:
        """修改自己的密码：必须校验原密码"""
        user = await self.get_user_by_id(user_id)
        if not user:
            raise NotFoundError("用户", str(user_id))
        if not verify_password(current_password, user.hashed_password):
            raise ValidationError("当前密码不正确")
        if current_password == new_password:
            raise ValidationError("新密码不能与当前密码相同")

        user.hashed_password = hash_password(new_password)
        await self.db.commit()
        await self.db.refresh(user)
        logger.info(f"用户修改密码成功: {user.username}")
        return user
