"""答案可达性门控（拒答判定）

历史问题：原实现用 ``hit = len(reranked_chunks) > 0`` 判断是否作答，
而检索阶段几乎总会返回 top_k 条结果，于是任何问题（包括知识库完全
没有的话题）都会被当作"命中"，拒答率恒为 0。

本模块用两个互补信号判断"检索到的内容是否足以作答"：

1. ``vector`` —— 向量检索的余弦相似度最高分。语义相关，但绝对值强依赖
   embedding 模型（bge-m3 与 n-gram mock 的分布完全不同），因此阈值必须
   随模型模式调整。
2. ``coverage`` —— 最佳文档块对问题字符三元组的覆盖率。纯词面信号，
   与模型无关，用于识别"连字面都不沾边"的问题。

判定采用 **AND 拒答**：只有两个信号同时偏弱才拒答。
这样单个信号失效时（例如 mock 向量噪声大、或同义改写导致词面无重合）
不会把有答案的问题误拒——误拒比误答更伤体验。

注意：门控只做"够不够格进入生成"的粗筛。真正的拒答还依赖 LLM 依据
Prompt 输出固定话术，由 ``prompt.is_refusal`` 做答案级兜底（见 chat 服务）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

# 清洗：去掉空白与中英文标点，避免标点撑起无意义的 n-gram
_PUNCT_RE = re.compile(r'[\s\n\r\t，。、；：！？""' r"''" r"（）()【】\[\]{}<>《》\-_=+*#/\\|~`@]")

REASON_OK = "ok"
REASON_NO_CHUNKS = "no_chunks"
REASON_WEAK_RETRIEVAL = "weak_retrieval"


def _clean(text: str) -> str:
    return _PUNCT_RE.sub("", text or "")


def trigrams(text: str) -> set:
    """字符三元组集合（中文无需分词，三元组已足够区分话题）"""
    chars = list(_clean(text))
    return {chars[i] + chars[i + 1] + chars[i + 2] for i in range(len(chars) - 2)}


def lexical_coverage(question: str, text: str) -> float:
    """问题的三元组有多大比例出现在 text 中，取值 [0, 1]"""
    q_grams = trigrams(question)
    if not q_grams:
        return 0.0
    return len(q_grams & trigrams(text)) / len(q_grams)


def best_lexical_coverage(question: str, chunks: Sequence[Dict[str, Any]]) -> float:
    if not chunks:
        return 0.0
    return max(lexical_coverage(question, c.get("content", "")) for c in chunks)


@dataclass
class GateDecision:
    """门控结果，便于日志排查与接口回传"""

    answerable: bool
    reason: str
    best_vector_score: float = 0.0
    best_lexical_coverage: float = 0.0
    vector_threshold: float = 0.0
    lexical_threshold: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "answerable": self.answerable,
            "reason": self.reason,
            "best_vector_score": round(self.best_vector_score, 4),
            "best_lexical_coverage": round(self.best_lexical_coverage, 4),
            "vector_threshold": self.vector_threshold,
            "lexical_threshold": self.lexical_threshold,
        }


def decide(
    question: str,
    chunks: Sequence[Dict[str, Any]],
    vector_threshold: float,
    lexical_threshold: float,
    enabled: bool = True,
) -> GateDecision:
    """判断检索结果是否足以作答

    Args:
        question: 用户原始问题
        chunks: 检索结果，需含 ``content`` 与 ``score``
        vector_threshold: 向量分下限（建议按 embedding 模型标定）
        lexical_threshold: 词面覆盖率下限
        enabled: 关闭后仅按"是否检索到内容"判断（回退旧行为）
    """
    if not chunks:
        return GateDecision(False, REASON_NO_CHUNKS, 0.0, 0.0, vector_threshold, lexical_threshold)

    best_vec = max(float(c.get("score", 0.0)) for c in chunks)
    best_cov = best_lexical_coverage(question, chunks)

    if not enabled:
        return GateDecision(True, REASON_OK, best_vec, best_cov, vector_threshold, lexical_threshold)

    if best_vec < vector_threshold and best_cov < lexical_threshold:
        return GateDecision(
            False, REASON_WEAK_RETRIEVAL, best_vec, best_cov, vector_threshold, lexical_threshold
        )

    return GateDecision(True, REASON_OK, best_vec, best_cov, vector_threshold, lexical_threshold)
