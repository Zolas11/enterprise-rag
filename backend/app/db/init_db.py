import logging
from sqlalchemy import select, text

from app.db.base import init_db, close_db, async_session_maker, engine
from app.models.user import User
from app.core.security import hash_password
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


async def _ensure_user_columns() -> None:
    """轻量迁移：老库的 user 表缺少 api_key_enc 列时补上

    ``create_all`` 只建新表、不会给已有表加列，SQLite 也没有 ALTER 之外的
    便捷写法，这里用 PRAGMA 检查后按需 ADD COLUMN（幂等）。
    """
    if engine.dialect.name != "sqlite":
        logger.info("非 SQLite 数据库，跳过 api_key_enc 自动迁移（请使用 alembic）")
        return

    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info('user')"))
        columns = {row[1] for row in result.fetchall()}
        if "api_key_enc" not in columns:
            await conn.execute(text("ALTER TABLE user ADD COLUMN api_key_enc VARCHAR(512)"))
            logger.info("已为 user 表新增 api_key_enc 列")


async def _ensure_admin_user() -> None:
    """首次启动时自动创建管理员账户（幂等：已存在则跳过）"""
    if not settings.admin_username:
        return
    async with async_session_maker() as db:
        existing = await db.execute(
            select(User).where(User.username == settings.admin_username)
        )
        if existing.scalar_one_or_none():
            logger.info(f"Admin user '{settings.admin_username}' already exists, skip creation")
            return
        # 拒绝用空值/占位符创建账号：避免产生密码写在 README 或模板里的可预测账号
        pwd = settings.admin_password or ""
        if not pwd or pwd.upper().startswith(("CHANGE_ME", "PLACEHOLDER", "YOUR_")):
            logger.error(
                "ADMIN_PASSWORD 未配置或仍是占位符，已跳过管理员创建。"
                "请先在 .env 中设置一个强密码后重启服务。"
            )
            return
        admin = User(
            username=settings.admin_username,
            email=settings.admin_email,
            hashed_password=hash_password(settings.admin_password),
            is_active=True,
            is_admin=True,
        )
        db.add(admin)
        await db.commit()
        logger.info(f"Admin user '{settings.admin_username}' created successfully")


async def initialize_database() -> None:
    logger.info("Initializing database...")
    try:
        await init_db()
        await _ensure_user_columns()
        await _ensure_admin_user()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise


async def shutdown_database() -> None:
    logger.info("Shutting down database...")
    try:
        await close_db()
        logger.info("Database shut down successfully")
    except Exception as e:
        logger.error(f"Error during database shutdown: {e}")