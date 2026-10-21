import os
import uuid
from pathlib import Path
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from typing import List, Optional, Tuple

from app.models import Document, DocumentChunk, DocumentStatus, KnowledgeBase
from app.schemas.document import DocumentResponse, DocumentListResponse
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError, ConflictError
from app.rag.indexer import DocumentIndexer

from app.core.logging import get_logger

logger = get_logger(__name__)


class DocumentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.upload_dir = Path(settings.upload_dir)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self._indexer = DocumentIndexer(db)

    def _get_kb_upload_dir(self, kb_id: int) -> Path:
        kb_dir = self.upload_dir / str(kb_id)
        kb_dir.mkdir(parents=True, exist_ok=True)
        return kb_dir

    def _get_file_extension(self, filename: str) -> str:
        return Path(filename).suffix.lower().lstrip(".")

    def _validate_file_type(self, file_type: str) -> None:
        allowed = {"pdf", "docx", "txt", "md", "xlsx", "pptx", "html"}
        if file_type not in allowed:
            raise ValidationError(f"不支持的文件类型: {file_type}，支持: {', '.join(allowed)}")

    def _validate_file_size(self, file_size: int) -> None:
        max_size = settings.max_file_size_mb * 1024 * 1024
        if file_size > max_size:
            raise ValidationError(f"文件大小超过限制: {settings.max_file_size_mb}MB")

    async def upload(
        self, kb_id: int, file_content: bytes, filename: str
    ) -> Document:
        kb = await self.db.get(KnowledgeBase, kb_id)
        if not kb:
            raise NotFoundError("知识库", kb_id)

        file_type = self._get_file_extension(filename)
        self._validate_file_type(file_type)
        self._validate_file_size(len(file_content))

        existing = await self.db.execute(
            select(Document).where(
                Document.knowledge_base_id == kb_id, Document.file_name == filename
            )
        )
        if existing.scalar_one_or_none():
            raise ConflictError(f"文档 '{filename}' 已存在")

        kb_dir = self._get_kb_upload_dir(kb_id)
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        file_path = kb_dir / unique_name

        with open(file_path, "wb") as f:
            f.write(file_content)

        doc = Document(
            knowledge_base_id=kb_id,
            file_name=filename,
            file_path=str(file_path),
            file_type=file_type,
            file_size=len(file_content),
            status=DocumentStatus.PENDING,
        )
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)

        # 异步索引：立即返回，后台处理文档索引
        import asyncio
        asyncio.create_task(self._index_document_async(doc.id))

        return doc

    async def _index_document_async(self, document_id: int) -> None:
        """异步索引文档（使用独立会话）"""
        from app.db.base import async_session_maker
        from app.rag.indexer import DocumentIndexer
        
        async with async_session_maker() as db:
            indexer = DocumentIndexer(db)
            try:
                logger.info(f"开始异步索引文档: {document_id}")
                success = await indexer.index_document(document_id)
                if success:
                    await db.commit()
                    logger.info(f"文档异步索引成功: {document_id}")
                else:
                    await db.rollback()
                    logger.error(f"文档异步索引失败: {document_id}")
            except Exception as e:
                await db.rollback()
                logger.exception(f"文档异步索引异常: {document_id}, error: {e}")
            finally:
                await indexer.close()

    async def get_by_id(self, doc_id: int) -> Document:
        result = await self.db.execute(
            select(Document)
            .options(selectinload(Document.chunks))
            .where(Document.id == doc_id)
        )
        doc = result.scalar_one_or_none()
        if not doc:
            raise NotFoundError("文档", doc_id)
        return doc

    async def list(
        self, kb_id: int, page: int = 1, page_size: int = 20
    ) -> Tuple[List[Document], int]:
        offset = (page - 1) * page_size

        count_result = await self.db.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        total = count_result.scalar() or 0

        result = await self.db.execute(
            select(Document)
            .where(Document.knowledge_base_id == kb_id)
            .order_by(Document.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = result.scalars().all()

        return list(items), total

    async def delete(self, doc_id: int) -> None:
        doc = await self.get_by_id(doc_id)

        # 删除向量库数据
        self._indexer.vector_store.delete_document_chunks(doc.knowledge_base_id, doc.id)

        if doc.file_path and os.path.exists(doc.file_path):
            try:
                os.remove(doc.file_path)
            except OSError:
                pass

        await self.db.delete(doc)
        await self.db.flush()

        await self._update_kb_document_count(doc.knowledge_base_id)

    async def reindex(self, doc_id: int) -> Document:
        doc = await self.get_by_id(doc_id)
        doc.status = DocumentStatus.PENDING
        doc.chunk_count = 0
        doc.error_message = None

        # 清理旧 chunks
        result = await self.db.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        )
        chunks = result.scalars().all()
        for chunk in chunks:
            await self.db.delete(chunk)

        await self.db.flush()
        await self.db.refresh(doc)

        # 异步触发重新索引
        import asyncio
        asyncio.create_task(self._index_document_async(doc_id))

        return doc

    async def update_status(
        self,
        doc_id: int,
        status: DocumentStatus,
        chunk_count: int = 0,
        error_message: Optional[str] = None,
    ) -> Document:
        doc = await self.get_by_id(doc_id)
        doc.status = status
        if chunk_count > 0:
            doc.chunk_count = chunk_count
        if error_message:
            doc.error_message = error_message
        await self.db.flush()
        await self.db.refresh(doc)

        if status == DocumentStatus.COMPLETED:
            await self._update_kb_document_count(doc.knowledge_base_id)

        return doc

    async def _update_kb_document_count(self, kb_id: int) -> None:
        # 统计该知识库下所有文档（不限状态），与前端文档列表总数一致
        result = await self.db.execute(
            select(func.count(Document.id)).where(
                Document.knowledge_base_id == kb_id,
            )
        )
        count = result.scalar() or 0

        kb = await self.db.get(KnowledgeBase, kb_id)
        if kb:
            kb.document_count = count
            await self.db.flush()