from pydantic import BaseModel, Field, ConfigDict
from typing import Generic, TypeVar, Optional
from datetime import datetime

T = TypeVar('T')


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None


class ApiResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(from_attributes=True)

    success: bool
    data: Optional[T] = None
    error: Optional[ErrorDetail] = None
    message: str = ""

    @classmethod
    def ok(cls, data: T, message: str = "成功") -> 'ApiResponse[T]':
        return cls(success=True, data=data, message=message)

    @classmethod
    def fail(cls, code: str, message: str, details: Optional[dict] = None) -> 'ApiResponse[T]':
        return cls(success=False, error=ErrorDetail(code=code, message=message, details=details))


class PaginatedData(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int