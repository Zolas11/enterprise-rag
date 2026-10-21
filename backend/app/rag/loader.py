from pathlib import Path
from typing import List, Dict, Any
import html
import re
import fitz  # PyMuPDF
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation

from app.core.logging import get_logger

logger = get_logger(__name__)


class DocumentLoader:
    """文档解析器，支持 PDF、DOCX、TXT、MD、XLSX、PPTX、HTML"""

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".xlsx", ".pptx", ".html"}

    @classmethod
    def load(cls, file_path: str) -> List[Dict[str, Any]]:
        """
        解析文档，返回页面列表
        每个页面包含: page_number, content, metadata
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        suffix = path.suffix.lower()
        if suffix not in cls.SUPPORTED_EXTENSIONS:
            raise ValueError(f"不支持的文件类型: {suffix}")

        if suffix == ".pdf":
            return cls._load_pdf(file_path)
        elif suffix == ".docx":
            return cls._load_docx(file_path)
        elif suffix == ".txt":
            return cls._load_txt(file_path)
        elif suffix == ".md":
            return cls._load_md(file_path)
        elif suffix == ".xlsx":
            return cls._load_xlsx(file_path)
        elif suffix == ".pptx":
            return cls._load_pptx(file_path)
        elif suffix == ".html":
            return cls._load_html(file_path)

    @classmethod
    def _load_pdf(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 PDF，保留页码，对扫描件尝试 OCR"""
        pages = []
        try:
            doc = fitz.open(file_path)
            for page_num, page in enumerate(doc, start=1):
                text = page.get_text("text")
                if text.strip():
                    pages.append({
                        "page_number": page_num,
                        "content": text,
                        "metadata": {"source": file_path, "page": page_num}
                    })
                else:
                    # 无文本层，可能是扫描件，尝试 OCR
                    ocr_text = cls._ocr_page(page)
                    if ocr_text.strip():
                        pages.append({
                            "page_number": page_num,
                            "content": ocr_text,
                            "metadata": {"source": file_path, "page": page_num, "ocr": True}
                        })
            doc.close()
        except Exception as e:
            logger.error(f"PDF 解析失败: {file_path}, error: {e}")
            raise
        return pages

    @classmethod
    def _ocr_page(cls, page) -> str:
        """对扫描件页面进行 OCR（需要 pytesseract + Tesseract OCR 引擎）"""
        try:
            import pytesseract
            from PIL import Image
            import io

            # 渲染页面为图片（300 DPI）
            mat = fitz.Matrix(300/72, 300/72)
            pix = page.get_pixmap(matrix=mat)
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))
            text = pytesseract.image_to_string(img, lang="chi_sim+eng")
            logger.info(f"OCR 成功提取文本，长度: {len(text)}")
            return text
        except ImportError:
            logger.warning("pytesseract/Pillow 未安装，无法对扫描件进行 OCR")
            return ""
        except Exception as e:
            logger.warning(f"OCR 失败: {e}")
            return ""

    @classmethod
    def _load_docx(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 DOCX，按段落分割，模拟页码"""
        pages = []
        try:
            doc = DocxDocument(file_path)
            full_text = []
            for para in doc.paragraphs:
                if para.text.strip():
                    full_text.append(para.text)

            content = "\n\n".join(full_text)
            if content.strip():
                pages.append({
                    "page_number": 1,
                    "content": content,
                    "metadata": {"source": file_path, "page": 1}
                })
        except Exception as e:
            logger.error(f"DOCX 解析失败: {file_path}, error: {e}")
            raise
        return pages

    @classmethod
    def _load_txt(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 TXT"""
        pages = []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            if content.strip():
                pages.append({
                    "page_number": 1,
                    "content": content,
                    "metadata": {"source": file_path, "page": 1}
                })
        except UnicodeDecodeError:
            # 尝试其他编码
            for encoding in ["gbk", "gb2312", "latin-1"]:
                try:
                    with open(file_path, "r", encoding=encoding) as f:
                        content = f.read()
                    if content.strip():
                        pages.append({
                            "page_number": 1,
                            "content": content,
                            "metadata": {"source": file_path, "page": 1}
                        })
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise ValueError(f"无法解码文件: {file_path}")
        except Exception as e:
            logger.error(f"TXT 解析失败: {file_path}, error: {e}")
            raise
        return pages

    @classmethod
    def _load_md(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 Markdown，与 TXT 处理一致"""
        return cls._load_txt(file_path)

    @classmethod
    def _load_xlsx(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 XLSX，遍历所有 sheet 提取单元格文本，每个 sheet 作为一页"""
        pages = []
        try:
            wb = load_workbook(file_path, data_only=True, read_only=True)
            for sheet_idx, sheet in enumerate(wb.worksheets, start=1):
                cell_texts = []
                for row in sheet.iter_rows(values_only=True):
                    for cell in row:
                        if cell is not None:
                            text = str(cell).strip()
                            if text:
                                cell_texts.append(text)
                content = "\n".join(cell_texts)
                if content.strip():
                    pages.append({
                        "page_number": sheet_idx,
                        "content": content,
                        "metadata": {"source": file_path, "page": sheet_idx}
                    })
            wb.close()
        except Exception as e:
            logger.error(f"XLSX 解析失败: {file_path}, error: {e}")
            raise
        return pages

    @classmethod
    def _load_pptx(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 PPTX，提取每张幻灯片的文本框内容，每张幻灯片作为一页"""
        pages = []
        try:
            prs = Presentation(file_path)
            for slide_idx, slide in enumerate(prs.slides, start=1):
                text_parts = []
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for para in shape.text_frame.paragraphs:
                            text = para.text.strip()
                            if text:
                                text_parts.append(text)
                content = "\n".join(text_parts)
                if content.strip():
                    pages.append({
                        "page_number": slide_idx,
                        "content": content,
                        "metadata": {"source": file_path, "page": slide_idx}
                    })
        except Exception as e:
            logger.error(f"PPTX 解析失败: {file_path}, error: {e}")
            raise
        return pages

    @classmethod
    def _load_html(cls, file_path: str) -> List[Dict[str, Any]]:
        """解析 HTML，去除标签提取纯文本"""
        pages = []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw = f.read()
            # 去除 script/style 块
            raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", raw, flags=re.IGNORECASE | re.DOTALL)
            # 去除所有 HTML 标签
            text = re.sub(r"<[^>]+>", "", raw)
            # 解析 HTML 实体
            text = html.unescape(text)
            # 压缩空白
            content = re.sub(r"\s+", " ", text).strip()
            if content:
                pages.append({
                    "page_number": 1,
                    "content": content,
                    "metadata": {"source": file_path, "page": 1}
                })
        except UnicodeDecodeError:
            for encoding in ["gbk", "gb2312", "latin-1"]:
                try:
                    with open(file_path, "r", encoding=encoding) as f:
                        raw = f.read()
                    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", raw, flags=re.IGNORECASE | re.DOTALL)
                    text = re.sub(r"<[^>]+>", "", raw)
                    text = html.unescape(text)
                    content = re.sub(r"\s+", " ", text).strip()
                    if content:
                        pages.append({
                            "page_number": 1,
                            "content": content,
                            "metadata": {"source": file_path, "page": 1}
                        })
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise ValueError(f"无法解码文件: {file_path}")
        except Exception as e:
            logger.error(f"HTML 解析失败: {file_path}, error: {e}")
            raise
        return pages
