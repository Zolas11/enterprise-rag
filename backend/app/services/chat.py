from typing import List, Dict, Any, Optional, AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
from datetime import datetime

from app.models import Document, DocumentStatus, ChatSession, ChatMessage
from app.schemas.chat import ChatRequest, ChatResponse, Citation, ChatStreamChunk
from app.rag.retriever import VectorStore
from app.rag.embedder import Embedder
from app.rag.reranker import Reranker
from app.rag.generator import LLMGenerator, ModelServiceError
from app.rag.gate import GateDecision, decide as decide_answerability
from app.rag.prompt import (
    SYSTEM_PROMPT,
    build_user_prompt,
    format_citations,
    is_refusal,
    NO_ANSWER_RESPONSE,
)
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class ChatService:
    """聊天服务：检索 -> 重排 -> 生成"""

    def __init__(self, db: AsyncSession, api_key: Optional[str] = None):
        self.db = db
        self.api_key = api_key
        self.vector_store = VectorStore()
        # 传入用户自己的 Key；为 None 时各组件回退到 settings 中的服务端默认
        self.embedder = Embedder(api_key=api_key)
        self.reranker = Reranker(api_key=api_key)
        self.generator = LLMGenerator(api_key=api_key)

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """非流式问答"""
        start_time = datetime.utcnow()
        
        # 1. 获取或创建会话
        session = await self._get_or_create_session(request.session_id, request.knowledge_base_id)
        
        # 2. 保存用户消息
        user_msg = ChatMessage(
            session_id=session.id,
            role="user",
            content=request.question,
        )
        self.db.add(user_msg)
        await self.db.flush()
        
        # 3. 检索 + 可达性门控（避免"总能检索到 top_k 条"导致永不拒答）
        decision, candidates, retrieved = await self._retrieve(
            request.question, request.knowledge_base_id
        )

        # 4. Rerank 重排序
        reranked_chunks = await self.reranker.rerank(request.question, candidates)

        # 5. 判断是否作答
        hit = decision.answerable and bool(reranked_chunks)
        refusal_reason = None if hit else self._refusal_reason(decision)
        # 检索层命中情况：与是否作答无关，供评测/排查使用
        sources = self._collect_sources(reranked_chunks or retrieved)

        # 6. 生成回答
        if not hit:
            answer = NO_ANSWER_RESPONSE
            citations = []
        else:
            user_prompt = build_user_prompt(request.question, reranked_chunks)
            try:
                answer = await self.generator.generate_non_stream(SYSTEM_PROMPT, user_prompt)
            except ModelServiceError as e:
                # 模型服务不可用（Key 无效/额度不足等）：明确告知，不伪装成"知识库没内容"
                answer = f"调用模型服务失败：{e}"
                hit = False
                refusal_reason = "model_error"
                citations = []
            else:
                # 答案级兜底：检索到了内容但模型判断依据不足时，按拒答处理，
                # 不把不相关的引用展示给用户
                if is_refusal(answer):
                    hit = False
                    refusal_reason = "model_refused"
                    citations = []
                else:
                    citations = format_citations(reranked_chunks)
        
        # 7. 保存助手消息
        latency = (datetime.utcnow() - start_time).total_seconds()
        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=answer,
            citations=citations,
            latency=latency,
        )
        self.db.add(assistant_msg)
        
        # 8. 更新会话标题（如果是新会话）
        if session.title is None or session.title == "新会话":
            session.title = request.question[:50]
        
        await self.db.commit()
        await self.db.refresh(session)
        
        return ChatResponse(
            answer=answer,
            citations=[Citation(**c) for c in citations],
            latency=latency,
            session_id=session.id,
            hit=hit,
            refused=not hit,
            refusal_reason=refusal_reason,
            sources=sources,
        )

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatStreamChunk, None]:
        """流式问答"""
        start_time = datetime.utcnow()
        
        # 1. 获取或创建会话
        session = await self._get_or_create_session(request.session_id, request.knowledge_base_id)
        
        # 2. 保存用户消息
        user_msg = ChatMessage(
            session_id=session.id,
            role="user",
            content=request.question,
        )
        self.db.add(user_msg)
        await self.db.flush()
        
        # 3. 检索 + 可达性门控
        decision, candidates, retrieved = await self._retrieve(
            request.question, request.knowledge_base_id
        )

        # 4. Rerank 重排序
        reranked_chunks = await self.reranker.rerank(request.question, candidates)

        # 5. 判断是否作答
        hit = decision.answerable and bool(reranked_chunks)
        citations = format_citations(reranked_chunks) if hit else []

        # 6. 发送引用信息（先发送）
        yield ChatStreamChunk(citations=[Citation(**c) for c in citations])

        # 7. 生成流式回答
        full_answer = []
        if not hit:
            yield ChatStreamChunk(content=NO_ANSWER_RESPONSE)
            full_answer.append(NO_ANSWER_RESPONSE)
        else:
            user_prompt = build_user_prompt(request.question, reranked_chunks)
            try:
                async for chunk in self.generator.generate(SYSTEM_PROMPT, user_prompt, stream=True):
                    yield ChatStreamChunk(content=chunk)
                    full_answer.append(chunk)
            except ModelServiceError as e:
                # 流式场景下可能已经吐出部分内容，这里追加明确的错误说明并清空引用
                notice = f"\n\n调用模型服务失败：{e}"
                yield ChatStreamChunk(content=notice)
                full_answer.append(notice)
                hit = False
                citations = []
                yield ChatStreamChunk(citations=[])
            else:
                # 答案级兜底：模型拒答时清空前面已下发的引用（空数组会被前端覆盖）
                answer_text = "".join(full_answer)
                if is_refusal(answer_text):
                    hit = False
                    citations = []
                    yield ChatStreamChunk(citations=[])

        # 8. 发送结束标记
        yield ChatStreamChunk(done=True)

        # 9. 保存助手消息
        answer = "".join(full_answer)
        latency = (datetime.utcnow() - start_time).total_seconds()

        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=answer,
            citations=citations,
            latency=latency,
        )
        self.db.add(assistant_msg)

        # 10. 更新会话标题
        if session.title is None or session.title == "新会话":
            session.title = request.question[:50]

        await self.db.commit()

    async def _retrieve(
        self, question: str, knowledge_base_id: int
    ) -> tuple:
        """检索并做可达性门控，返回 (门控结果, 候选块, 全量检索结果)"""
        query_embedding = await self.embedder.embed_query(question)
        retrieved = self.vector_store.search(
            knowledge_base_id=knowledge_base_id,
            query_embedding=query_embedding,
            top_k=settings.retrieval_top_k,
        )

        decision = decide_answerability(
            question=question,
            chunks=retrieved,
            vector_threshold=settings.retrieval_score_threshold,
            lexical_threshold=settings.refusal_lexical_threshold,
            enabled=settings.refusal_enabled,
        )

        if not decision.answerable:
            logger.info("拒答门控拦截: %s", decision.as_dict())
            return decision, [], retrieved

        candidates = [
            c for c in retrieved
            if c["score"] >= settings.retrieval_score_threshold
        ]
        # 门控靠词面重合放行时向量分可能偏低，保底取前 3 条，
        # 避免把唯一相关的块一并过滤掉
        if not candidates:
            candidates = retrieved[:3]
        return decision, candidates, retrieved

    @staticmethod
    def _collect_sources(chunks: List[Dict[str, Any]]) -> List[str]:
        """按相关度顺序收集去重后的文档名"""
        names: List[str] = []
        for chunk in chunks:
            name = (chunk.get("metadata") or {}).get("file_name")
            if name and name not in names:
                names.append(name)
        return names

    @staticmethod
    def _refusal_reason(decision: GateDecision) -> str:
        if not decision.answerable:
            return decision.reason
        return "no_rerank_candidates"

    async def _get_or_create_session(
        self, session_id: Optional[str], knowledge_base_id: int
    ) -> ChatSession:
        """获取或创建会话"""
        if session_id:
            result = await self.db.execute(
                select(ChatSession).where(ChatSession.id == session_id)
            )
            session = result.scalar_one_or_none()
            if session:
                return session
        
        # 创建新会话
        session = ChatSession(
            id=str(uuid.uuid4()),
            title="新会话",
            knowledge_base_id=knowledge_base_id,
        )
        self.db.add(session)
        await self.db.flush()
        return session

    async def list_sessions(self, page: int = 1, page_size: int = 20) -> tuple:
        """获取会话列表"""
        from sqlalchemy import func
        
        offset = (page - 1) * page_size
        
        count_result = await self.db.execute(select(func.count(ChatSession.id)))
        total = count_result.scalar() or 0
        
        result = await self.db.execute(
            select(ChatSession)
            .order_by(ChatSession.updated_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = result.scalars().all()
        
        return list(items), total

    async def get_session(self, session_id: str) -> Optional[ChatSession]:
        """获取会话详情（含消息）"""
        from sqlalchemy.orm import selectinload
        result = await self.db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_session_with_messages(self, session_id: str) -> Optional[dict]:
        """获取会话详情并返回可序列化的字典"""
        from sqlalchemy.orm import selectinload
        from app.schemas.chat import ChatMessageResponse
        from app.core.logging import get_logger
        logger = get_logger(__name__)
        
        result = await self.db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            logger.warning(f"Session not found: {session_id}")
            return None
        
        # 确保消息已加载
        if session.messages is not None:
            msg_list = list(session.messages)
            logger.info(f"Loaded {len(msg_list)} messages for session {session_id}")
        else:
            logger.warning(f"session.messages is None for session {session_id}")
            msg_list = []
        
        messages = [
            ChatMessageResponse.model_validate(msg) for msg in msg_list
        ]
        
        return {
            "id": session.id,
            "title": session.title,
            "knowledge_base_id": session.knowledge_base_id,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": messages,
        }

    async def delete_session(self, session_id: str) -> bool:
        """删除会话"""
        result = await self.db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            return False
        await self.db.delete(session)
        await self.db.commit()
        return True

    async def close(self):
        await self.embedder.close()
        await self.reranker.close()
        await self.generator.close()