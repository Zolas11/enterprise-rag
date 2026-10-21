from typing import List, Optional
import httpx
import hashlib
import numpy as np
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class Embedder:
    """Embedding 模型客户端，支持 Ollama、OpenAI 兼容 API、本地 sentence-transformers 和测试模式"""

    def __init__(
        self,
        base_url: str = None,
        model: str = None,
        api_key: str = None,
        batch_size: int = None,
        mock: bool = False,
    ):
        self.base_url = (base_url or settings.model_base_url).rstrip("/")
        self.model = model or settings.embedding_model
        self.api_key = api_key or settings.model_api_key
        self.batch_size = batch_size or settings.embedding_batch_size
        self.dimension = settings.embedding_dimension
        self.mock = mock or getattr(settings, "embedding_mock", False)

        self._client = httpx.AsyncClient(timeout=60.0)
        self._local_model = None

    def _get_local_model(self):
        """懒加载本地 sentence-transformers 模型"""
        if self._local_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._local_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
                logger.info("已加载本地 sentence-transformers 模型")
            except ImportError:
                logger.warning("sentence-transformers 未安装，无法使用本地 Embedding")
                raise
            except Exception as e:
                logger.error(f"加载本地模型失败: {e}")
                raise
        return self._local_model

    def _mock_embedding(self, text: str) -> List[float]:
        """生成基于字符 n-gram 的 TF 向量（用于无嵌入模型时的测试）

        使用字符 unigram + bigram 哈希到固定维度空间，
        共享相同字符组合的文本会产生正的余弦相似度。
        """
        vec = np.zeros(self.dimension, dtype=np.float32)

        # 清洗：去除空白和标点
        import re
        cleaned = re.sub(r'[\s\n\r\t，。、；：！？""''（）()【】\[\]{}<>《》\-_=+*#/\\|~`@]', '', text)
        chars = list(cleaned)
        if not chars:
            vec[0] = 1.0
            return vec.tolist()

        ngrams = []
        # unigrams
        ngrams.extend(chars)
        # bigrams
        for i in range(len(chars) - 1):
            ngrams.append(chars[i] + chars[i + 1])
        # trigrams（提升中文匹配精度）
        for i in range(len(chars) - 2):
            ngrams.append(chars[i] + chars[i + 1] + chars[i + 2])

        # 哈希到固定维度，使用 sublinear TF (1 + log(tf)) 降权高频项
        tf_map = {}
        for ng in ngrams:
            h = int(hashlib.md5(ng.encode()).hexdigest()[:8], 16)
            idx = h % self.dimension
            tf_map[idx] = tf_map.get(idx, 0) + 1

        for idx, tf in tf_map.items():
            vec[idx] = 1.0 + np.log(tf)  # sublinear TF

        # L2 归一化
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        else:
            vec[0] = 1.0
        return vec.tolist()

    async def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """调用 Embedding API，失败时回退到本地模型或模拟模式"""
        if self.mock:
            logger.info("使用模拟模式生成 Embedding")
            return [self._mock_embedding(text) for text in texts]

        try:
            if settings.model_service_type == "ollama":
                logger.debug(f"调用 Ollama Embedding API: {self.base_url}/api/embeddings, model: {self.model}")
                return await self._embed_ollama(texts)
            else:
                logger.debug(f"调用 OpenAI 兼容 Embedding API: {self.base_url}/embeddings, model: {self.model}")
                return await self._embed_openai(texts)
        except Exception as e:
            logger.warning(f"远程 Embedding 服务不可用: {e}")
            try:
                logger.info("尝试使用本地 sentence-transformers 模型")
                return await self._embed_local(texts)
            except Exception as e2:
                logger.warning(f"本地模型也不可用: {e2}")
                if not self.mock:
                    logger.info("回退到模拟模式")
                    return [self._mock_embedding(text) for text in texts]
                raise

    async def _embed_ollama(self, texts: List[str]) -> List[List[float]]:
        """Ollama Embedding API"""
        embeddings = []
        for text in texts:
            response = await self._client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": text},
            )
            response.raise_for_status()
            data = response.json()
            embeddings.append(data["embedding"])
        return embeddings

    async def _embed_openai(self, texts: List[str]) -> List[List[float]]:
        """OpenAI 兼容 Embedding API"""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        response = await self._client.post(
            f"{self.base_url}/embeddings",
            headers=headers,
            json={"model": self.model, "input": texts},
        )
        response.raise_for_status()
        data = response.json()
        return [item["embedding"] for item in data["data"]]

    async def _embed_local(self, texts: List[str]) -> List[List[float]]:
        """使用本地 sentence-transformers 生成向量"""
        model = self._get_local_model()
        import asyncio
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(None, model.encode, texts)
        return [emb.tolist() for emb in embeddings]

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        批量生成向量
        自动分批处理大量文本
        """
        if not texts:
            return []

        all_embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            try:
                embeddings = await self._embed_batch(batch)
                all_embeddings.extend(embeddings)
            except Exception as e:
                logger.error(f"Embedding 失败 (batch {i//self.batch_size}): {e}")
                raise

        return all_embeddings

    async def embed_query(self, text: str) -> List[float]:
        """生成单个查询的向量"""
        embeddings = await self.embed_texts([text])
        return embeddings[0] if embeddings else []

    async def close(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()