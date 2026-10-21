"""模型服务 API Key 的解析规则

优先级：**用户自填 Key > 服务端默认 Key（.env 的 MODEL_API_KEY）**

服务端默认 Key 属于部署者本人，只在用户没有配置自己的 Key 时兜底，
保证系统开箱即用；用户配置后即刻覆盖。
"""

from __future__ import annotations

from typing import Optional, Tuple

from app.core.config import settings
from app.core.crypto import decrypt_secret

SOURCE_USER = "user"
SOURCE_SERVER = "server"
SOURCE_NONE = "none"


def resolve_api_key(user: Optional[object]) -> Tuple[Optional[str], str]:
    """返回 (明文 Key, 来源)，来源为 user / server / none"""
    if user is not None:
        plain = decrypt_secret(getattr(user, "api_key_enc", None))
        if plain:
            return plain, SOURCE_USER

    if settings.model_api_key:
        return settings.model_api_key, SOURCE_SERVER

    return None, SOURCE_NONE
