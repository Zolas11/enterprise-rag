from fastapi import APIRouter, Depends, Query, UploadFile, File, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated

from app.api.deps import get_db, get_current_user
from app.services.document import DocumentService
from app.schemas.document import (
    DocumentResponse,
    DocumentListResponse,
    DocumentReindexResponse,
    UploadDocumentResponse,
    DocumentResponseWrapper,
    DocumentListResponseWrapper,
    DocumentReindexResponseWrapper,
    UploadDocumentResponseWrapper,
)
from app.core.exceptions import NotFoundError, ValidationError, ConflictError
from app.core.logging import get_logger
from app.schemas.response import ApiResponse

logger = get_logger(__name__)

# 路由级鉴权：该 router 下所有接口都要求登录
router = APIRouter(
    prefix="/knowledge-bases/{kb_id}/documents",
    tags=["documents"],
    dependencies=[Depends(get_current_user)],
)


@router.post("", response_model=UploadDocumentResponseWrapper, status_code=status.HTTP_201_CREATED)
async def upload_document(
    kb_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
):
    service = DocumentService(db)
    try:
        content = await file.read()
        doc = await service.upload(kb_id, content, file.filename or "unknown")
        await db.commit()
        response_data = DocumentResponse.model_validate(doc)
        return ApiResponse.ok(UploadDocumentResponse(success=True, data=response_data), "上传成功")
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValidationError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except ConflictError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        await db.rollback()
        logger.exception(f"文档上传失败: {type(e).__name__}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"{type(e).__name__}: {e}")


@router.get("", response_model=DocumentListResponseWrapper)
async def list_documents(
    kb_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    service = DocumentService(db)
    items, total = await service.list(kb_id, page=page, page_size=page_size)
    total_pages = (total + page_size - 1) // page_size
    data = DocumentListResponse(
        items=[DocumentResponse.model_validate(doc) for doc in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
    return ApiResponse.ok(data)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    kb_id: int, doc_id: int, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = DocumentService(db)
    try:
        doc = await service.get_by_id(doc_id)
        if doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不属于该知识库")
        await service.delete(doc_id)
        await db.commit()
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/{doc_id}/reindex", response_model=DocumentReindexResponseWrapper)
async def reindex_document(
    kb_id: int, doc_id: int, db: Annotated[AsyncSession, Depends(get_db)]
):
    service = DocumentService(db)
    try:
        doc = await service.get_by_id(doc_id)
        if doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不属于该知识库")
        await service.reindex(doc_id)
        await db.commit()
        return ApiResponse.ok(DocumentReindexResponse(success=True, message="重新入库任务已提交"), "提交成功")
    except NotFoundError as e:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))