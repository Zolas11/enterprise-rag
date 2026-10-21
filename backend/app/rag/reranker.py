from typing import List, Dict, Any, Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class Reranker:
    """Reranker 重排序模型，支持 Ollama、OpenAI 兼容 API 和本地模型"""

    def __init__(
        self,
        base_url: str = None,
        model: str = None,
        api_key: str = None,
        top_k: int = None,
        mock: bool = False,
    ):
        self.base_url = (base_url or settings.reranker_base_url or settings.model_base_url).rstrip("/")
        self.model = model or settings.reranker_model
        self.api_key = api_key or settings.reranker_api_key
        self.top_k = top_k or settings.reranker_top_k
        self.mock = mock or getattr(settings, "reranker_mock", False)

        self._client = httpx.AsyncClient(timeout=60.0)
        self._local_model = None

    def _get_local_model(self):
        """懒加载本地 reranker 模型"""
        if self._local_model is None:
            try:
                from sentence_transformers import CrossEncoder
                self._local_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
                logger.info("已加载本地 CrossEncoder reranker 模型")
            except ImportError:
                logger.warning("sentence-transformers 未安装，无法使用本地 Reranker")
                raise
            except Exception as e:
                logger.error(f"加载本地 reranker 模型失败: {e}")
                raise
        return self._local_model

    def _mock_rerank(self, query: str, documents: List[str]) -> List[float]:
        """基于字符 n-gram 重叠度的模拟重排序（用于无模型环境）

        返回 **未归一化** 的 Jaccard 相似度。早期实现按本次结果的 max 归一化，
        导致每个查询的最高分恒为 1.0，绝对分数信息被抹平，任何依赖
        "相关度是否足够高"的判断（如拒答门控）都会失效。
        """
        import re

        def get_ngrams(text: str) -> set:
            cleaned = re.sub(r'[\s\n\r\t，。、；：！？""' r"''" r"（）()【】\[\]{}<>《》\-_=+*#/\\|~`@]", "", text)
            chars = list(cleaned)
            grams = set()
            for i in range(len(chars) - 2):
                grams.add(chars[i] + chars[i + 1] + chars[i + 2])
            return grams

        query_grams = get_ngrams(query)
        if not query_grams:
            return [0.0] * len(documents)

        scores = []
        for doc in documents:
            doc_grams = get_ngrams(doc)
            if not doc_grams:
                scores.append(0.0)
                continue
            overlap = len(query_grams & doc_grams)
            jaccard = overlap / len(query_grams | doc_grams)
            scores.append(jaccard)

        return scores

    @retry(
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(3),
    )
    async def _rerank_batch(
        self, query: str, documents: List[str]
    ) -> List[float]:
        """调用 Reranker API"""
        if self.mock:
            return self._mock_rerank(query, documents)

        try:
            if settings.model_service_type == "ollama":
                return await self._rerank_ollama(query, documents)
            else:
                return await self._rerank_openai(query, documents)
        except Exception as e:
            logger.warning(f"远程 Reranker 服务不可用: {e}")
            try:
                return await self._rerank_local(query, documents)
            except Exception as e2:
                logger.warning(f"本地 reranker 也不可用: {e2}")
                if not self.mock:
                    logger.info("回退到模拟模式")
                    return self._mock_rerank(query, documents)
                raise

    async def _rerank_ollama(self, query: str, documents: List[str]) -> List[float]:
        """Ollama Reranker API (需要支持 rerank 的模型)"""
        scores = []
        for doc in documents:
            response = await self._client.post(
                f"{self.base_url}/api/rerank",
                json={"model": self.model, "query": query, "document": doc},
            )
            response.raise_for_status()
            data = response.json()
            scores.append(data.get("score", 0.5))
        return scores

    async def _rerank_openai(self, query: str, documents: List[str]) -> List[float]:
        """OpenAI 兼容 Reranker API (如 Cohere, Jina AI 等)"""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        response = await self._client.post(
            f"{self.base_url}/rerank",
            headers=headers,
            json={"model": self.model, "query": query, "documents": documents, "top_n": len(documents)},
        )
        response.raise_for_status()
        data = response.json()
        # 假设返回格式: {"results": [{"index": 0, "relevance_score": 0.9}, ...]}
        results = data.get("results", [])
        scores = [0.0] * len(documents)
        for r in results:
            idx = r.get("index", 0)
            score = r.get("relevance_score", 0.5)
            if 0 <= idx < len(scores):
                scores[idx] = score
        return scores

    async def _rerank_local(self, query: str, documents: List[str]) -> List[float]:
        """使用本地 CrossEncoder 生成分数"""
        model = self._get_local_model()
        import asyncio
        import math
        loop = asyncio.get_event_loop()
        pairs = [(query, doc) for doc in documents]
        scores = await loop.run_in_executor(None, model.predict, pairs)
        # CrossEncoder 输出未归一化 logits（可为负），sigmoid 映射到 [0,1]
        # 才能与向量分融合、并支持绝对阈值判断
        return [1.0 / (1.0 + math.exp(-float(s))) for s in scores]

    async def rerank(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        top_k: int = None,
    ) -> List[Dict[str, Any]]:
        """
        对检索结果重排序
        chunks: [{"content": "...", "metadata": {...}, "score": 0.8}, ...]
        返回重排序后的 chunks 列表
        """
        if not chunks:
            return []

        top_k = top_k or self.top_k
        documents = [chunk["content"] for chunk in chunks]

        scores = await self._rerank_batch(query, documents)

        # 合并分数并排序；rerank 分数裁剪到 [0,1]，避免 logits 量级压制向量分
        for chunk, score in zip(chunks, scores):
            rerank_score = min(1.0, max(0.0, float(score)))
            vector_score = float(chunk.get("score", 0.0))
            chunk["rerank_score"] = rerank_score
            # 综合分数：重排更可靠，权重略高于向量分
            chunk["final_score"] = vector_score * 0.4 + rerank_score * 0.6

        # 按综合分数降序排序
        reranked = sorted(chunks, key=lambda x: x["final_score"], reverse=True)
        return reranked[:top_k]

    async def close(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()