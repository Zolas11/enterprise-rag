from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from typing import List, Optional, Tuple
from uuid import uuid4
from datetime import datetime

from app.models import KnowledgeBase, Document, DocumentStatus
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseUpdate
from app.core.exceptions import NotFoundError, ConflictError


class KnowledgeBaseService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: KnowledgeBaseCreate) -> KnowledgeBase:
        existing = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.name == data.name)
        )
        if existing.scalar_one_or_none():
            raise ConflictError(f"知识库 '{data.name}' 已存在")

        kb = KnowledgeBase(name=data.name, description=data.description)
        self.db.add(kb)
        await self.db.flush()
        await self.db.refresh(kb)
        return kb

    async def get_by_id(self, kb_id: int) -> KnowledgeBase:
        result = await self.db.execute(
            select(KnowledgeBase)
            .options(selectinload(KnowledgeBase.documents))
            .where(KnowledgeBase.id == kb_id)
        )
        kb = result.scalar_one_or_none()
        if not kb:
            raise NotFoundError("知识库", kb_id)
        return kb

    async def list(
        self, page: int = 1, page_size: int = 20
    ) -> Tuple[List[KnowledgeBase], int]:
        offset = (page - 1) * page_size

        count_result = await self.db.execute(select(func.count(KnowledgeBase.id)))
        total = count_result.scalar() or 0

        # 实时计算每个知识库的文档数（不依赖 document_count 缓存字段）
        doc_count_subq = (
            select(func.count(Document.id).label("doc_cnt"))
            .where(Document.knowledge_base_id == KnowledgeBase.id)
            .scalar_subquery()
        )
        result = await self.db.execute(
            select(
                KnowledgeBase,
                doc_count_subq,
            )
            .order_by(KnowledgeBase.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.all()
        items: List[KnowledgeBase] = []
        for kb, doc_cnt in rows:
            kb.document_count = int(doc_cnt or 0)
            items.append(kb)

        return items, total

    async def update(self, kb_id: int, data: KnowledgeBaseUpdate) -> KnowledgeBase:
        kb = await self.get_by_id(kb_id)

        if data.name is not None and data.name != kb.name:
            existing = await self.db.execute(
                select(KnowledgeBase).where(
                    KnowledgeBase.name == data.name, KnowledgeBase.id != kb_id
                )
            )
            if existing.scalar_one_or_none():
                raise ConflictError(f"知识库 '{data.name}' 已存在")
            kb.name = data.name

        if data.description is not None:
            kb.description = data.description

        await self.db.flush()
        await self.db.refresh(kb)
        return kb

    async def delete(self, kb_id: int) -> None:
        kb = await self.get_by_id(kb_id)
        await self.db.delete(kb)
        await self.db.flush()

    async def update_document_count(self, kb_id: int) -> None:
        # 统计该知识库下所有文档（不限状态），与前端文档列表总数一致
        result = await self.db.execute(
            select(func.count(Document.id)).where(
                Document.knowledge_base_id == kb_id,
            )
        )
        count = result.scalar() or 0

        await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        kb = await self.get_by_id(kb_id)
        kb.document_count = count
        await self.db.flush()