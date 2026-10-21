from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated

from app.api.deps import get_db, get_current_user
from app.services.knowledge_base import KnowledgeBaseService
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeBaseResponse,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponseWrapper,
    KnowledgeBaseListResponseWrapper,
)
from app.core.exceptions import NotFoundError, ConflictError
from app.schemas.response import ApiResponse

# 路由级鉴权：该 router 下所有接口都要求登录，新增接口自动生效
router = APIRouter(
    prefix="/knowledge-bases",
    tags=["knowledge-bases"],
    dependencies=[Depends(get_current_user)],
)


@router.post("", response_model=KnowledgeBaseResponseWrapper, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    data: KnowledgeBaseCreate, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = KnowledgeBaseService(db)
    try:
        kb = await service.create(data)
        await db.commit()
        return ApiResponse.ok(KnowledgeBaseResponse.model_validate(kb), "创建成功")
    except ConflictError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.get("", response_model=KnowledgeBaseListResponseWrapper)
async def list_knowledge_bases(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    service = KnowledgeBaseService(db)
    items, total = await service.list(page=page, page_size=page_size)
    total_pages = (total + page_size - 1) // page_size
    data = KnowledgeBaseListResponse(
        items=[KnowledgeBaseResponse.model_validate(kb) for kb in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
    return ApiResponse.ok(data)


@router.get("/{kb_id}", response_model=KnowledgeBaseResponseWrapper)
async def get_knowledge_base(
    kb_id: int, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = KnowledgeBaseService(db)
    try:
        kb = await service.get_by_id(kb_id)
        return ApiResponse.ok(KnowledgeBaseResponse.model_validate(kb))
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/{kb_id}", response_model=KnowledgeBaseResponseWrapper)
async def update_knowledge_base(
    kb_id: int, data: KnowledgeBaseUpdate, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = KnowledgeBaseService(db)
    try:
        kb = await service.update(kb_id, data)
        await db.commit()
        return ApiResponse.ok(KnowledgeBaseResponse.model_validate(kb), "更新成功")
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ConflictError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    kb_id: int, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = KnowledgeBaseService(db)
    try:
        await service.delete(kb_id)
        await db.commit()
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))