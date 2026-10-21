"""
RAG 系统量化测评脚本

用法:
  (venv) python -m eval.evaluate --kb 15
  (venv) python -m eval.evaluate --kb 15 --no-llm   # 跳过 LLM 生成，只测检索层

指标:
  - 检索层: Hit@5, MRR, 拒答准确率, 误拒率
  - 性能层: 端到端延迟 P50/P95, 检索耗时
  - 生成层(可选): 调用真实 LLM 时额外统计平均延迟
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx

# 确保能 import app.*
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"

# 测试用账号（由 init_db._ensure_admin_user 自动创建）
# 密码不硬编码：优先取 EVAL_PASSWORD 环境变量，否则读后端配置（.env / 代码默认值）
ADMIN_USERNAME = os.getenv("EVAL_USERNAME", "admin")


def _resolve_password() -> str:
    if os.getenv("EVAL_PASSWORD"):
        return os.environ["EVAL_PASSWORD"]
    try:
        from app.core.config import settings

        return settings.admin_password
    except Exception:
        return ""


ADMIN_PASSWORD = _resolve_password()
BASE_URL = os.getenv("EVAL_BASE_URL", "http://localhost:8000/api")


def load_dataset() -> list[dict]:
    with DATASET_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def login() -> str:
    if not ADMIN_PASSWORD:
        raise SystemExit(
            "测评账号密码为空：请设置环境变量 EVAL_PASSWORD，或在 backend/.env 中配置 ADMIN_PASSWORD"
        )
    resp = httpx.post(
        f"{BASE_URL}/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["data"]["access_token"]


async def ask_one(
    client: httpx.AsyncClient,
    token: str,
    kb_id: int,
    question: str,
    skip_llm: bool,
) -> dict[str, Any]:
    """调用 /chat（非流式），返回 {answer, citations, latency_ms, hit, error}"""
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"question": question, "knowledge_base_id": kb_id}

    t0 = time.perf_counter()
    try:
        # 非流式接口
        resp = await client.post(
            f"{BASE_URL}/chat",
            headers=headers,
            json=payload,
            timeout=120.0,
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        if resp.status_code != 200:
            return {
                "answer": "",
                "citations": [],
                "latency_ms": latency_ms,
                "hit": False,
                "error": f"HTTP {resp.status_code}: {resp.text[:200]}",
            }
        data = resp.json().get("data", {})
        citations = data.get("citations", [])
        # sources 为检索命中的文档名，拒答时仍会返回；
        # 旧版后端没有该字段，回退到 citations
        sources = data.get("sources") or [c.get("file_name", "") for c in citations]
        return {
            "answer": data.get("answer", ""),
            "citations": citations,
            "sources": sources,
            "latency_ms": latency_ms,
            "hit": data.get("hit", False),
            "refused": data.get("refused", False),
            "refusal_reason": data.get("refusal_reason"),
            "error": None,
        }
    except Exception as e:
        return {
            "answer": "",
            "citations": [],
            "sources": [],
            "latency_ms": (time.perf_counter() - t0) * 1000,
            "hit": False,
            "refused": False,
            "refusal_reason": None,
            "error": f"{type(e).__name__}: {e}",
        }


def _stem(name: str) -> str:
    """取文件名主体（去路径 + 去扩展名），用于跨 .md/.txt 比对"""
    return os.path.splitext(os.path.basename(name))[0]


def eval_retrieval(results: list[dict], dataset: list[dict]) -> dict:
    """计算检索层指标"""
    total = len(results)
    hit_at_5 = 0        # 正确文档出现在引用中
    mrr_sum = 0.0        # 平均倒数排名
    reject_correct = 0  # should_answer=false 且系统正确拒答
    reject_total = 0
    false_reject = 0     # should_answer=true 但系统错误拒答
    false_answer = 0     # should_answer=false 但系统误答

    for r, q in zip(results, dataset):
        # 检索层指标基于 sources（拒答时仍保留），不受作答与否影响；
        # 作答层指标基于 hit
        sources = r.get("sources") or [c.get("file_name", "") for c in r["citations"]]
        if q["should_answer"]:
            if not r["hit"]:
                false_reject += 1
            gold_stem = _stem(q["gold_doc"])
            src_stems = [_stem(s) for s in sources]
            if gold_stem in src_stems:
                hit_at_5 += 1
            for i, s in enumerate(src_stems):
                if s == gold_stem:
                    mrr_sum += 1.0 / (i + 1)
                    break
        else:
            reject_total += 1
            if not r["hit"]:
                reject_correct += 1
            else:
                false_answer += 1

    should_count = sum(1 for q in dataset if q["should_answer"])
    reject_count = total - should_count

    return {
        "total_questions": total,
        "should_answer_count": should_count,
        "reject_count": reject_count,
        "Hit@5": f"{hit_at_5}/{should_count} = {hit_at_5 / should_count * 100:.1f}%" if should_count else "N/A",
        "Hit@5_pct": round(hit_at_5 / should_count * 100, 1) if should_count else 0,
        "MRR": round(mrr_sum / should_count, 3) if should_count else 0,
        "拒答准确率": f"{reject_correct}/{reject_count} = {reject_correct / reject_count * 100:.1f}%" if reject_count else "N/A",
        "拒答准确率_pct": round(reject_correct / reject_count * 100, 1) if reject_count else 0,
        "误拒率": f"{false_reject}/{should_count} = {false_reject / should_count * 100:.1f}%" if should_count else "N/A",
        "误拒率_pct": round(false_reject / should_count * 100, 1) if should_count else 0,
        "误答率": f"{false_answer}/{reject_count} = {false_answer / reject_count * 100:.1f}%" if reject_count else "N/A",
        "误答率_pct": round(false_answer / reject_count * 100, 1) if reject_count else 0,
    }


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def eval_perf(results: list[dict]) -> dict:
    lats = sorted(r["latency_ms"] for r in results)
    return {
        "延迟P50(ms)": round(percentile(lats, 0.5), 1),
        "延迟P95(ms)": round(percentile(lats, 0.95), 1),
        "延迟平均(ms)": round(sum(lats) / len(lats), 1) if lats else 0,
        "延迟最大(ms)": round(max(lats), 1) if lats else 0,
    }


async def main():
    parser = argparse.ArgumentParser(description="RAG 系统量化测评")
    parser.add_argument("--kb", type=int, required=True, help="知识库 ID")
    parser.add_argument("--no-llm", action="store_true", help="跳过 LLM 生成（只看检索层）")
    parser.add_argument("--limit", type=int, help="只跑前 N 条问题（调试用）")
    parser.add_argument("--ids", type=str, help="只跑指定题号，逗号分隔，如 q01,q28,q30")
    parser.add_argument("--output", type=str, help="结果 JSON 输出路径")
    args = parser.parse_args()

    dataset = load_dataset()
    if args.ids:
        wanted = {x.strip() for x in args.ids.split(",") if x.strip()}
        dataset = [q for q in dataset if q["id"] in wanted]
        if not dataset:
            raise SystemExit(f"未匹配到题号: {args.ids}")
    if args.limit:
        dataset = dataset[: args.limit]

    print(f"\n=== RAG 系统量化测评 ===")
    print(f"知识库 ID: {args.kb}")
    print(f"测试集大小: {len(dataset)} 题")
    print(f"跳过 LLM: {args.no_llm}")
    print()

    token = login()
    print("登录成功，开始测评...\n")

    async with httpx.AsyncClient() as client:
        # 串行执行：后端每请求独立 session，并发会触发 SQLite 写锁冲突
        results = []
        for i, q in enumerate(dataset):
            r = await ask_one(client, token, args.kb, q["question"], args.no_llm)
            results.append(r)
            print(f"  [{i+1}/{len(dataset)}] {q['id']} done (hit={r['hit']}, {r['latency_ms']:.0f}ms)")

    # 打印明细
    print(f"{'ID':<6}{'期望':<6}{'命中':<6}{'引用数':<8}{'延迟ms':<10}{'gold_doc':<28}{'返回文档':<40}{'状态'}")
    print("-" * 130)
    for r, q in zip(results, dataset):
        srcs = r.get("sources") or []
        ret_docs = ",".join(sorted({os.path.basename(s) for s in srcs}))
        expect = "答" if q["should_answer"] else "拒"
        hit = "✓" if r["hit"] else "✗"
        status = "OK"
        if r["error"]:
            status = f"ERR: {r['error'][:30]}"
        elif q["should_answer"] and not r["hit"]:
            status = f"误拒({r.get('refusal_reason') or '-'})"
        elif not q["should_answer"] and r["hit"]:
            status = "误答"
        print(f"{q['id']:<6}{expect:<6}{hit:<6}{len(r['sources']):<8}{r['latency_ms']:<10.0f}{(q['gold_doc'] or '-'):<28}{ret_docs:<40}{status}")

    # 指标
    retrieval = eval_retrieval(results, dataset)
    perf = eval_perf(results)

    print("\n=== 检索层指标 ===")
    for k, v in retrieval.items():
        if not k.endswith("_pct"):
            print(f"  {k}: {v}")

    print("\n=== 性能指标 ===")
    for k, v in perf.items():
        print(f"  {k}: {v}")

    # 简版总结（适合直接放简历）
    print("\n=== 简历可用总结 ===")
    print(f"检索 Hit@5: {retrieval['Hit@5_pct']}% | MRR: {retrieval['MRR']} | "
          f"拒答准确率: {retrieval['拒答准确率_pct']}% | 误拒率: {retrieval['误拒率_pct']}%")
    print(f"端到端延迟 P50: {perf['延迟P50(ms)']}ms / P95: {perf['延迟P95(ms)']}ms")

    # 输出 JSON
    if args.output:
        out = {
            "dataset_size": len(dataset),
            "kb_id": args.kb,
            "retrieval": retrieval,
            "perf": perf,
            "details": [
                {
                    "id": q["id"],
                    "question": q["question"],
                    "should_answer": q["should_answer"],
                    "gold_doc": q["gold_doc"],
                    "hit": r["hit"],
                    "refused": r.get("refused", not r["hit"]),
                    "refusal_reason": r.get("refusal_reason"),
                    "citations_count": len(r["citations"]),
                    "sources": [os.path.basename(s) for s in r.get("sources", [])],
                    "latency_ms": round(r["latency_ms"], 1),
                    "error": r["error"],
                }
                for r, q in zip(results, dataset)
            ],
        }
        Path(args.output).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n详细结果已写入: {args.output}")


if __name__ == "__main__":
    asyncio.run(main())
