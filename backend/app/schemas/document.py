from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime
from enum import Enum

from app.models.document import DocumentStatus
from app.schemas.response import ApiResponse, PaginatedData


class DocumentBase(BaseModel):
    file_name: str
    file_type: str
    file_size: int


class DocumentResponse(DocumentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    knowledge_base_id: int
    file_path: str
    status: DocumentStatus
    chunk_count: int
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class DocumentReindexResponse(BaseModel):
    success: bool
    message: str


class UploadDocumentResponse(BaseModel):
    success: bool
    data: DocumentResponse
    message: str = "上传成功"


# 标准响应类型别名
DocumentResponseWrapper = ApiResponse[DocumentResponse]
DocumentListResponseWrapper = ApiResponse[PaginatedData[DocumentResponse]]
DocumentReindexResponseWrapper = ApiResponse[DocumentReindexResponse]
UploadDocumentResponseWrapper = ApiResponse[UploadDocumentResponse]