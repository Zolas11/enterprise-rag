"""API Key 的加密存储工具

用户的模型服务 API Key 保存在 ``user.api_key_enc`` 字段中，落库前用
Fernet（对称加密）加密，密钥由 ``SECRET_KEY`` 派生。

注意：加密只能防止数据库文件被直接翻看时明文泄露；拿到 ``SECRET_KEY``
且能读取数据库的人仍可解密。生产环境请务必替换默认 ``SECRET_KEY``。
"""

from __future__ import annotations

import base64
import hashlib
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plain: str) -> str:
    """加密明文密钥，返回可直接存库的字符串"""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: Optional[str]) -> Optional[str]:
    """解密；密钥损坏或 SECRET_KEY 变更时返回 None（视为未配置）"""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as e:
        logger.warning(f"API Key 解密失败（SECRET_KEY 可能已变更）: {type(e).__name__}")
        return None


def mask_secret(plain: Optional[str]) -> str:
    """脱敏展示，如 sk-abcd****wxyz"""
    if not plain:
        return ""
    value = plain.strip()
    if len(value) <= 8:
        return "****"
    return f"{value[:6]}****{value[-4:]}"
