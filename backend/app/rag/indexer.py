from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models import Document, DocumentChunk, DocumentStatus
from app.rag.loader import DocumentLoader
from app.rag.splitter import TextSplitter
from app.rag.embedder import Embedder
from app.rag.retriever import VectorStore

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class DocumentIndexer:
    """文档索引流水线：解析 -> 分块 -> Embedding -> 入库"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.loader = DocumentLoader()
        self.splitter = TextSplitter()
        self.embedder = Embedder()
        self.vector_store = VectorStore()

    async def index_document(self, document_id: int) -> bool:
        """
        完整的文档索引流程
        返回是否成功
        """
        doc = await self.db.get(Document, document_id)
        if not doc:
            logger.error(f"文档不存在: {document_id}")
            return False

        try:
            # 0. 先清理旧向量数据和数据库记录
            logger.info(f"清理旧向量数据: document_id={document_id}")
            self.vector_store.delete_document_chunks(doc.knowledge_base_id, doc.id)
            
            # 清理数据库中的旧 chunk 记录
            from sqlalchemy import delete
            await self.db.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == doc.id)
            )
            await self.db.flush()

            # 1. 更新状态为处理中
            doc.status = DocumentStatus.PROCESSING
            await self.db.flush()

            # 2. 解析文档
            logger.info(f"开始解析文档: {doc.file_name} (id={document_id})")
            pages = self.loader.load(doc.file_path)
            if not pages:
                raise ValueError("文档内容为空")

            # 3. 文本分块
            logger.info(f"文档解析完成，共 {len(pages)} 页，开始分块")
            chunks = self.splitter.split_document(
                pages=pages,
                document_id=doc.id,
                knowledge_base_id=doc.knowledge_base_id,
                file_name=doc.file_name,
            )
            if not chunks:
                raise ValueError("分块结果为空")

            logger.info(f"分块完成，共 {len(chunks)} 个块")

            # 4. 生成 Embedding
            logger.info(f"开始生成 Embedding...")
            texts = [chunk["content"] for chunk in chunks]
            embeddings = await self.embedder.embed_texts(texts)

            # 5. 写入向量库
            logger.info(f"Embedding 生成完成，写入向量库...")
            chroma_ids = self.vector_store.add_chunks(
                knowledge_base_id=doc.knowledge_base_id,
                chunks=chunks,
                embeddings=embeddings,
            )

            # 6. 保存 chunk 元数据到 PostgreSQL/SQLite
            for i, (chunk, chroma_id) in enumerate(zip(chunks, chroma_ids)):
                doc_chunk = DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk["metadata"]["global_chunk_index"],
                    content=chunk["content"],
                    page=chunk["metadata"].get("page"),
                    chroma_id=chroma_id,
                )
                self.db.add(doc_chunk)

            # 7. 更新文档状态
            doc.status = DocumentStatus.COMPLETED
            doc.chunk_count = len(chunks)
            doc.error_message = None

            await self.db.flush()
            logger.info(f"文档索引完成: {doc.file_name}, 共 {len(chunks)} 个块")
            return True

        except Exception as e:
            logger.exception(f"文档索引失败: {doc.file_name}, error: {e}")
            doc.status = DocumentStatus.FAILED
            doc.error_message = str(e)
            await self.db.flush()
            return False

    async def reindex_document(self, document_id: int) -> bool:
        """重新索引文档（先清理旧数据）"""
        doc = await self.db.get(Document, document_id)
        if not doc:
            return False

        # 1. 删除向量库中的旧数据
        deleted = self.vector_store.delete_document_chunks(doc.knowledge_base_id, doc.id)
        logger.info(f"清理旧向量数据: {deleted} 个块")

        # 2. 删除 SQLite 中的旧 chunk
        result = await self.db.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        old_chunks = result.scalars().all()
        for chunk in old_chunks:
            await self.db.delete(chunk)

        await self.db.flush()

        # 3. 重新索引
        return await self.index_document(document_id)

    async def close(self):
        await self.embedder.close()