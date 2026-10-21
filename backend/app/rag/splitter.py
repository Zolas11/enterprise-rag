from typing import List, Dict, Any
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class TextSplitter:
    """文本分块器，按段落分割，保留上下文重叠"""

    def __init__(
        self,
        chunk_size: int = None,
        chunk_overlap: int = None,
        separators: List[str] = None,
    ):
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap
        self.separators = separators or ["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""]

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=self.separators,
            length_function=len,
            is_separator_regex=False,
        )

    def split_text(self, text: str) -> List[str]:
        """分割纯文本"""
        if not text or not text.strip():
            return []
        return self.splitter.split_text(text)

    def split_pages(self, pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        分割页面列表，保留页码元数据
        输入: [{"page_number": 1, "content": "...", "metadata": {...}}, ...]
        输出: [{"content": "...", "metadata": {"page": 1, ...}}, ...]
        """
        chunks = []
        for page in pages:
            page_content = page["content"]
            page_number = page["page_number"]
            base_metadata = page.get("metadata", {})

            page_chunks = self.split_text(page_content)
            for i, chunk_text in enumerate(page_chunks):
                chunks.append({
                    "content": chunk_text,
                    "metadata": {
                        **base_metadata,
                        "page": page_number,
                        "chunk_index": i,
                    }
                })
        return chunks

    def split_document(
        self,
        pages: List[Dict[str, Any]],
        document_id: int,
        knowledge_base_id: int,
        file_name: str,
    ) -> List[Dict[str, Any]]:
        """
        完整的文档分块流程，添加文档级元数据
        """
        chunks = self.split_pages(pages)
        for i, chunk in enumerate(chunks):
            chunk["metadata"].update({
                "document_id": document_id,
                "knowledge_base_id": knowledge_base_id,
                "file_name": file_name,
                "global_chunk_index": i,
            })
        return chunks