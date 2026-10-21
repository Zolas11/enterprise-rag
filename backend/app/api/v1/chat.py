from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated, AsyncGenerator
import json

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.services.model_key import resolve_api_key
from app.services.chat import ChatService
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSessionResponse,
    ChatSessionListResponse,
    ChatMessageResponse,
    ChatStreamChunk,
    ChatResponseWrapper,
    ChatSessionResponseWrapper,
    ChatSessionListResponseWrapper,
    ChatMessageResponseWrapper,
)
from app.core.exceptions import NotFoundError
from app.schemas.response import ApiResponse

# 路由级鉴权：SSE 接口同样需要 Bearer token（前端 fetch 需手动带 Authorization）
router = APIRouter(
    prefix="/chat",
    tags=["chat"],
    dependencies=[Depends(get_current_user)],
)


@router.post("", response_model=ChatResponseWrapper)
async def chat(
    request: ChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
):
    """非流式问答"""
    # 优先使用当前用户在页面上配置的 Key，未配置则回退服务端默认
    api_key, _ = resolve_api_key(current_user)
    service = ChatService(db, api_key=api_key)
    try:
        response = await service.chat(request)
        await db.commit()
        return ApiResponse.ok(response)
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await service.close()


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
):
    """流式问答 (SSE)"""
    api_key, _ = resolve_api_key(current_user)
    service = ChatService(db, api_key=api_key)
    
    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            async for chunk in service.chat_stream(request):
                # SSE 格式: data: <json>\n\n
                yield f"data: {chunk.model_dump_json(exclude_none=True)}\n\n"
            
            # 发送结束标记
            yield "data: [DONE]\n\n"
            
            await db.commit()
        except Exception as e:
            await db.rollback()
            error_chunk = ChatStreamChunk(
                content=f"错误: {str(e)}",
                done=True
            )
            yield f"data: {error_chunk.model_dump_json(exclude_none=True)}\n\n"
            yield "data: [DONE]\n\n"
        finally:
            await service.close()
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
        },
    )


@router.get("/sessions", response_model=ChatSessionListResponseWrapper)
async def list_sessions(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """获取会话列表"""
    service = ChatService(db)
    try:
        items, total = await service.list_sessions(page=page, page_size=page_size)
        total_pages = (total + page_size - 1) // page_size
        data = ChatSessionListResponse(
            items=[ChatSessionResponse.model_validate(s) for s in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
        return ApiResponse.ok(data)
    finally:
        await service.close()


@router.post("/sessions", response_model=ChatSessionResponseWrapper, status_code=status.HTTP_201_CREATED)
async def create_session(
    db: Annotated[AsyncSession, Depends(get_db)],
    title: str = "新会话",
    knowledge_base_id: int = None,
):
    """创建新会话"""
    import uuid
    from app.models import ChatSession
    
    session = ChatSession(
        id=str(uuid.uuid4()),
        title=title,
        knowledge_base_id=knowledge_base_id,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return ApiResponse.ok(ChatSessionResponse.model_validate(session), "创建成功")


@router.get("/sessions/{session_id}", response_model=ChatSessionResponseWrapper)
async def get_session(
    session_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """获取会话详情（含消息）"""
    service = ChatService(db)
    try:
        session_data = await service.get_session_with_messages(session_id)
        if not session_data:
            raise HTTPException(status_code=404, detail="会话不存在")
        return ApiResponse.ok(ChatSessionResponse(**session_data))
    finally:
        await service.close()


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """删除会话"""
    service = ChatService(db)
    try:
        deleted = await service.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="会话不存在")
        await db.commit()
    finally:
        await service.close()