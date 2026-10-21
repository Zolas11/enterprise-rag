"""拒答门控信号诊断 / 阈值标定（离线，不启动服务）

对评测集每条问题计算并打印：
  vec   - ChromaDB 余弦相似度最高分
  jac   - n-gram Jaccard 原始值最高分（未归一化）
  cov   - 最佳块对问题 trigram 的覆盖率

随后直接调用生产代码 ``app.rag.gate.decide`` 复跑一遍判定，
输出应答/拒答混淆矩阵，用于标定 RETRIEVAL_SCORE_THRESHOLD。

用法：
  (venv) python -m eval.diagnose_gate --kb 15
  (venv) python -m eval.diagnose_gate --kb 15 --vec-threshold 0.18 --lexical-threshold 0.15
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.core.sqlite_patch  # noqa: F401  Chroma 需要 sqlite>=3.35，必须先打补丁

from app.core.config import settings
from app.rag.embedder import Embedder
from app.rag.gate import best_lexical_coverage, decide
from app.rag.retriever import VectorStore

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"
PUNCT = re.compile(r'[\s\n\r\t，。、；：！？""' r"''" r"（）()【】\[\]{}<>《》\-_=+*#/\\|~`@]")


def trigrams(text: str) -> set:
    chars = list(PUNCT.sub("", text))
    return {chars[i] + chars[i + 1] + chars[i + 2] for i in range(len(chars) - 2)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kb", type=int, required=True)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--vec-threshold", type=float, default=None,
                        help="默认取 settings.retrieval_score_threshold")
    parser.add_argument("--lexical-threshold", type=float, default=None,
                        help="默认取 settings.refusal_lexical_threshold")
    args = parser.parse_args()

    vec_thr = args.vec_threshold if args.vec_threshold is not None else settings.retrieval_score_threshold
    lex_thr = args.lexical_threshold if args.lexical_threshold is not None else settings.refusal_lexical_threshold

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    embedder = Embedder()
    store = VectorStore()

    print(f"mock_embedding={settings.embedding_mock}  "
          f"vec_threshold={vec_thr}  lexical_threshold={lex_thr}\n")
    print(f"{'id':<5}{'应答':<5}{'vec':>8}{'jac':>9}{'cov':>8}{'判定':>7}{'一致':>6}")
    print("-" * 48)

    confusion = {"tp": 0, "tn": 0, "fp": 0, "fn": 0}  # 以"应该作答"为正类
    for q in dataset:
        emb = embedder._mock_embedding(q["question"])
        chunks = store.search(
            knowledge_base_id=args.kb, query_embedding=emb, top_k=args.top_k
        )
        qg = trigrams(q["question"])
        best_vec = max((c["score"] for c in chunks), default=0.0)
        best_jac = max((jaccard(qg, trigrams(c["content"])) for c in chunks), default=0.0)
        best_cov = best_lexical_coverage(q["question"], chunks)

        decision = decide(
            question=q["question"],
            chunks=chunks,
            vector_threshold=vec_thr,
            lexical_threshold=lex_thr,
            enabled=settings.refusal_enabled,
        )

        expected = "答" if q["should_answer"] else "拒"
        got = "答" if decision.answerable else "拒"
        ok = "✓" if expected == got else "✗"
        if q["should_answer"] and decision.answerable:
            confusion["tp"] += 1
        elif q["should_answer"]:
            confusion["fn"] += 1
        elif decision.answerable:
            confusion["fp"] += 1
        else:
            confusion["tn"] += 1

        print(f"{q['id']:<5}{expected:<5}{best_vec:>8.4f}{best_jac:>9.4f}{best_cov:>8.3f}{got:>6}{ok:>6}")

    should = sum(1 for q in dataset if q["should_answer"])
    reject = len(dataset) - should
    print("\n--- 混淆矩阵（应作答=正类）---")
    print(f"正确作答 {confusion['tp']}/{should}   误拒 {confusion['fn']}/{should}")
    print(f"正确拒答 {confusion['tn']}/{reject}   误答 {confusion['fp']}/{reject}")
    print(f"拒答准确率 {confusion['tn'] / reject * 100:.1f}%   误拒率 {confusion['fn'] / should * 100:.1f}%")

    import asyncio
    asyncio.run(embedder.close())


if __name__ == "__main__":
    main()
