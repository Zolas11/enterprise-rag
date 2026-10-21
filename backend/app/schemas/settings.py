from typing import Optional

from pydantic import BaseModel, Field


class ModelSettingsResponse(BaseModel):
    """当前生效的模型服务配置

    刻意不回传任何明文 Key：页面上的输入框始终为空，只展示脱敏值。
    这样任何人打开设置页都拿不到别人的 Key（包括服务端默认 Key）。
    """

    service_type: str
    base_url: str
    model: str
    # 当前 Key 来源：user（本人填写）/ server（服务端默认）/ none（未配置）
    source: str
    # 脱敏展示，如 sk-abcd****wxyz；没有 Key 时为空串
    masked_key: str = ""
    server_key_available: bool = False
    is_admin: bool = False


class ApiKeyUpdate(BaseModel):
    api_key: str = Field(..., min_length=8, max_length=512, description="模型服务 API Key")


class ApiKeyVerifyRequest(BaseModel):
    # 不传则校验当前生效的 Key
    api_key: Optional[str] = Field(default=None, max_length=512)


class ApiKeyVerifyResponse(BaseModel):
    ok: bool
    message: str
    latency_ms: float = 0.0
