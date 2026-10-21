"""模型服务设置（API Key 由用户在页面上自助填写）"""

import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.core.crypto import encrypt_secret, mask_secret
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.response import ApiResponse
from app.schemas.settings import (
    ApiKeyUpdate,
    ApiKeyVerifyRequest,
    ApiKeyVerifyResponse,
    ModelSettingsResponse,
)
from app.services.model_key import resolve_api_key

logger = get_logger(__name__)

router = APIRouter(prefix="/settings", tags=["设置"])


def _build_response(user: User) -> ModelSettingsResponse:
    api_key, source = resolve_api_key(user)

    # 只回传脱敏值，任何情况下都不下发明文 Key。
    # （早期版本对管理员回传过明文用于"预填"，等于把部署者的 Key 暴露给
    #   所有能登录管理员账号的人，已移除。）
    return ModelSettingsResponse(
        service_type=settings.model_service_type,
        base_url=settings.model_base_url,
        model=settings.llm_model,
        source=source,
        masked_key=mask_secret(api_key),
        server_key_available=bool(settings.model_api_key),
        is_admin=bool(user.is_admin),
    )


@router.get("/model", response_model=ApiResponse[ModelSettingsResponse])
async def get_model_settings(current_user: User = Depends(get_current_user)):
    """获取当前生效的模型服务配置与 Key 来源"""
    return ApiResponse.ok(_build_response(current_user))


@router.put("/api-key", response_model=ApiResponse[ModelSettingsResponse])
async def save_api_key(
    payload: ApiKeyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """保存当前用户自己的 API Key（加密落库）"""
    api_key = payload.api_key.strip()
    if not api_key:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="API Key 不能为空")

    row = await db.get(User, current_user.id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")

    row.api_key_enc = encrypt_secret(api_key)
    await db.commit()
    await db.refresh(row)

    logger.info(f"用户 {row.username} 更新了自己的模型 API Key")
    return ApiResponse.ok(_build_response(row), "保存成功")


@router.delete("/api-key", response_model=ApiResponse[ModelSettingsResponse])
async def clear_api_key(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """清除自己的 API Key，回退到服务端默认 Key"""
    row = await db.get(User, current_user.id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")

    row.api_key_enc = None
    await db.commit()
    await db.refresh(row)

    logger.info(f"用户 {row.username} 清除了自己的模型 API Key")
    return ApiResponse.ok(_build_response(row), "已清除")


@router.post("/api-key/verify", response_model=ApiResponse[ApiKeyVerifyResponse])
async def verify_api_key(
    payload: ApiKeyVerifyRequest,
    current_user: User = Depends(get_current_user),
):
    """测试 API Key 是否可用（请求模型服务的列表接口）

    不传 api_key 时校验当前生效的 Key，便于"先测试再保存"。
    """
    api_key = (payload.api_key or "").strip()
    if not api_key:
        api_key, _ = resolve_api_key(current_user)

    if not api_key and settings.model_service_type != "ollama":
        return ApiResponse.ok(ApiKeyVerifyResponse(ok=False, message="尚未配置 API Key"))

    base_url = (settings.model_base_url or "").rstrip("/")
    start = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if settings.model_service_type == "ollama":
                # Ollama 本地服务不校验 Key，这里只探活
                resp = await client.get(f"{base_url}/api/tags")
            else:
                resp = await client.get(
                    f"{base_url}/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
    except Exception as e:
        latency = (time.perf_counter() - start) * 1000
        logger.warning(f"API Key 校验连接失败: {type(e).__name__}: {e}")
        return ApiResponse.ok(
            ApiKeyVerifyResponse(
                ok=False, message=f"无法连接模型服务（{type(e).__name__}）", latency_ms=round(latency, 1)
            )
        )

    latency = (time.perf_counter() - start) * 1000

    if resp.status_code == 200:
        return ApiResponse.ok(
            ApiKeyVerifyResponse(ok=True, message="Key 可用", latency_ms=round(latency, 1))
        )
    if resp.status_code in (401, 403):
        return ApiResponse.ok(
            ApiKeyVerifyResponse(ok=False, message="Key 无效或无权限", latency_ms=round(latency, 1))
        )
    return ApiResponse.ok(
        ApiKeyVerifyResponse(
            ok=False, message=f"模型服务返回 HTTP {resp.status_code}", latency_ms=round(latency, 1)
        )
    )
