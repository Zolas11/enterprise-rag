from typing import List, Dict, Any
import re
from string import Template

from app.core.logging import get_logger

logger = get_logger(__name__)

# 剔除拒答话术后，剩余实质内容少于该字符数才判定为拒答
_MIN_RESIDUAL_CHARS = 20


# 系统 Prompt
SYSTEM_PROMPT = """你是企业内部知识库问答助手。

回答规则：
1. 只能依据提供的参考资料作答，不得使用常识、推理或外部知识补充。
2. 只要任意一段参考资料能回答问题，就必须作答；不要因为资料里夹杂了无关内容就拒答。
3. 只有在所有参考资料都与问题无关、或完全不含所需信息时，才只输出这一句：「知识库中未找到相关依据，无法确认该问题的答案。」
4. 资料中的数值或规则存在歧义（如区间重叠、仅覆盖部分情形）时，按资料原文作答并注明适用范围，不要自行推断或取整。
5. 不得编造制度、流程、时间、金额等信息。
6. 回答时引用来源（格式：[文档名, 第X页]）；拒答时不要引用来源。
7. 如果多个文档存在冲突，优先使用当前有效版本，并提示用户。"""

# 用户问题 Prompt 模板
USER_PROMPT_TEMPLATE = Template("""参考以下知识库内容回答问题：

$context

问题：$question

请根据上述内容回答，并在回答中引用来源（格式：[文档名, 第X页]）。
只要其中任意一段能回答问题就请作答；如果上述内容与问题完全无关，才输出「知识库中未找到相关依据，无法确认该问题的答案。」""")

# 引用格式化
CITATION_TEMPLATE = "[{file_name}, 第{page}页]"

# 无答案回复（也是模型拒答时应输出的唯一内容）
NO_ANSWER_RESPONSE = "知识库中未找到相关依据，无法确认该问题的答案。"

# 拒答话术标记：用于答案级兜底判定（检索到了内容但模型判断不足以作答）
REFUSAL_MARKERS = (
    "知识库中未找到相关依据",
    "知识库中没有相关依据",
    "未找到相关依据",
    "没有找到相关依据",
    "知识库中无相关",
    "无法确认该问题的答案",
)

# 判定时忽略的空白与标点
_NOISE_RE = re.compile(r"[\s　，。、；：！？,.;:!?\"'“”‘’（）()\[\]【】《》\-—*_]")


def is_refusal(answer: str) -> bool:
    """判断回答是否为拒答

    不能简单用 ``marker in answer``：知识库本身可能就在讲"未找到相关依据"
    （例如产品手册的排障章节），这类正常回答会引用该话术，被误判成拒答后
    连正确引用也会被清空。

    因此改为：把拒答话术从答案中剔除后，看还剩多少实质内容——
    剩余不足 ``_MIN_RESIDUAL_CHARS`` 个字符才视为拒答。
    """
    text = (answer or "").strip()
    if not text:
        return True

    residue = text
    for marker in REFUSAL_MARKERS:
        residue = residue.replace(marker, "")
    residue = _NOISE_RE.sub("", residue)

    return len(residue) < _MIN_RESIDUAL_CHARS


def build_context(chunks: List[Dict[str, Any]]) -> str:
    """构建上下文"""
    context_parts = []
    for i, chunk in enumerate(chunks):
        metadata = chunk.get("metadata", {})
        file_name = metadata.get("file_name", "未知文档")
        page = metadata.get("page")
        content = chunk.get("content", "")
        
        citation = f"[来源{i+1}] {file_name}"
        if page:
            citation += f" 第{page}页"
        citation += f"\n{content}"
        context_parts.append(citation)
    
    return "\n\n---\n\n".join(context_parts)


def build_user_prompt(question: str, chunks: List[Dict[str, Any]]) -> str:
    """构建用户 Prompt"""
    context = build_context(chunks)
    return USER_PROMPT_TEMPLATE.substitute(context=context, question=question)


def format_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """格式化引用信息用于前端展示"""
    citations = []
    for chunk in chunks:
        metadata = chunk.get("metadata", {})
        chunk_id = metadata.get("chroma_id") or metadata.get("global_chunk_index")
        citations.append({
            "chunk_id": str(chunk_id) if chunk_id is not None else "",
            "document_id": metadata.get("document_id"),
            "file_name": metadata.get("file_name", "未知文档"),
            "page": metadata.get("page"),
            "content": chunk.get("content", "")[:500],  # 截取前500字符
            "score": chunk.get("final_score", chunk.get("score", 0)),
        })
    return citations


def extract_citations_from_answer(answer: str, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从回答中提取引用（简单实现，实际可用正则匹配 [来源X] 格式）"""
    # 这里简化处理，返回所有用过的 chunks 的引用信息
    return format_citations(chunks)