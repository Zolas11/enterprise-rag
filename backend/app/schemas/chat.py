from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Optional, List, Any
from datetime import datetime

from app.schemas.response import ApiResponse, PaginatedData


class Citation(BaseModel):
    chunk_id: str
    document_id: int
    file_name: str
    page: Optional[int] = None
    content: str

    @field_validator("chunk_id", mode="before")
    @classmethod
    def coerce_chunk_id(cls, v: Any) -> str:
        # 兼容历史数据中 chunk_id 为整数的情况
        return str(v) if v is not None else ""


class ChatSessionBase(BaseModel):
    title: Optional[str] = None


class ChatSessionCreate(ChatSessionBase):
    pass


class ChatSessionResponse(ChatSessionBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    messages: Optional[List["ChatMessageResponse"]] = None


class ChatSessionListResponse(BaseModel):
    items: List[ChatSessionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ChatMessageBase(BaseModel):
    role: str
    content: str


class ChatMessageResponse(ChatMessageBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: str
    citations: Optional[List[Citation]] = None
    latency: Optional[float] = None
    created_at: datetime


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    knowledge_base_id: int
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    answer: str
    citations: List[Citation]
    latency: float
    session_id: str
    # hit 表示"是否有依据作答"，与"是否检索到内容"解耦：拒答时为 false
    hit: bool
    refused: bool = False
    # 拒答原因：no_chunks / weak_retrieval / no_rerank_candidates / model_refused
    refusal_reason: Optional[str] = None
    # 检索命中的文档名（去重、按相关度排序）。拒答时 citations 为空，
    # 但仍可通过该字段观察检索层表现（评测 Hit@5/MRR 使用它）
    sources: List[str] = []


class ChatStreamChunk(BaseModel):
    content: Optional[str] = None
    citations: Optional[List[Citation]] = None
    done: bool = False


# 标准响应类型别名
ChatSessionResponseWrapper = ApiResponse[ChatSessionResponse]
ChatSessionListResponseWrapper = ApiResponse[PaginatedData[ChatSessionResponse]]
ChatMessageResponseWrapper = ApiResponse[ChatMessageResponse]
ChatResponseWrapper = ApiResponse[ChatResponse]