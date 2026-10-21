from typing import List, Dict, Any, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class VectorStore:
    """ChromaDB 向量存储封装"""

    def __init__(
        self,
        persist_dir: str = None,
        collection_prefix: str = None,
    ):
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        self.collection_prefix = collection_prefix or settings.chroma_collection_prefix

        self._client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    def _get_collection_name(self, knowledge_base_id: int) -> str:
        return f"{self.collection_prefix}{knowledge_base_id}"

    def get_or_create_collection(self, knowledge_base_id: int):
        """获取或创建集合"""
        name = self._get_collection_name(knowledge_base_id)
        try:
            return self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
                embedding_function=None,  # 禁用默认 embedding function
            )
        except Exception as e:
            logger.exception(f"获取/创建集合失败: {e}")
            raise

    def add_chunks(
        self,
        knowledge_base_id: int,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ) -> List[str]:
        """
        批量添加文档块到向量库
        返回 chroma_ids
        """
        if not chunks or not embeddings:
            return []

        try:
            collection = self.get_or_create_collection(knowledge_base_id)
        except Exception as e:
            logger.exception(f"获取/创建集合失败: {e}")
            raise

        ids = []
        documents = []
        metadatas = []

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            chunk_id = f"{chunks[0]['metadata'].get('document_id', 'unknown')}_{chunk['metadata'].get('global_chunk_index', i)}"
            ids.append(chunk_id)
            documents.append(chunk["content"])
            metadatas.append(chunk["metadata"])

        try:
            collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
            logger.info(f"成功添加 {len(ids)} 个文档块到向量库")
            return ids
        except Exception as e:
            logger.exception(f"向量库添加文档块失败: {e}")
            raise

    def search(
        self,
        knowledge_base_id: int,
        query_embedding: List[float],
        top_k: int = 10,
        filter_metadata: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """向量检索"""
        collection = self.get_or_create_collection(knowledge_base_id)

        where = filter_metadata or {}
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where if where else None,
            include=["documents", "metadatas", "distances"],
        )

        chunks = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                chunks.append({
                    "id": results["ids"][0][i],
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i],
                    "score": 1 - results["distances"][0][i],  # cosine similarity
                })
        return chunks

    def delete_document_chunks(self, knowledge_base_id: int, document_id: int) -> int:
        """删除文档的所有块"""
        collection = self.get_or_create_collection(knowledge_base_id)

        # 尝试多种查询方式删除文档块
        total_deleted = 0

        # 尝试 1: 整数 document_id
        results = collection.get(
            where={"document_id": {"$eq": document_id}},
            include=["metadatas"],
        )
        if results["ids"]:
            collection.delete(ids=results["ids"])
            total_deleted += len(results["ids"])

        # 尝试 2: 字符串 document_id
        results = collection.get(
            where={"document_id": {"$eq": str(document_id)}},
            include=["metadatas"],
        )
        if results["ids"]:
            collection.delete(ids=results["ids"])
            total_deleted += len(results["ids"])

        # 尝试 3: 手动过滤所有数据
        all_results = collection.get(include=["metadatas"])
        ids_to_delete = []
        for i, metadata in enumerate(all_results.get("metadatas", [])):
            if metadata and metadata.get("document_id") in (document_id, str(document_id)):
                ids_to_delete.append(all_results["ids"][i])
        
        if ids_to_delete:
            collection.delete(ids=ids_to_delete)
            total_deleted += len(ids_to_delete)

        if total_deleted > 0:
            logger.info(f"删除文档 {document_id} 的向量数据: {total_deleted} 个块")
        
        return total_deleted

    def delete_collection(self, knowledge_base_id: int) -> bool:
        """删除整个知识库集合"""
        name = self._get_collection_name(knowledge_base_id)
        try:
            self._client.delete_collection(name)
            return True
        except Exception:
            return False

    def get_collection_stats(self, knowledge_base_id: int) -> Dict[str, Any]:
        """获取集合统计信息"""
        try:
            collection = self.get_or_create_collection(knowledge_base_id)
            count = collection.count()
            return {"knowledge_base_id": knowledge_base_id, "chunk_count": count}
        except Exception:
            return {"knowledge_base_id": knowledge_base_id, "chunk_count": 0}

    def close(self):
        pass  # PersistentClient 无需显式关闭