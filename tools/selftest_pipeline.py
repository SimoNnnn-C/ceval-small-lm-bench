"""无模型自检：验证 数据→子集→提示→(Mock)生成→解析→日志→指标 全链路。

在 ceval/ 目录下运行::

    python -m tools.selftest_pipeline
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics import aggregate, to_markdown  # noqa: E402
from src.parser import parse_answer  # noqa: E402
from src.prompts import SUBJECTS, build_messages  # noqa: E402
from src.runner import EXP_CONFIGS, MockEngine, run  # noqa: E402
from src.subset import ensure_subset, load_dev  # noqa: E402

LOG = ROOT / "results" / "logs"
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def test_parser() -> None:
    print("\n[1] 解析器")
    cases = [
        ("<final>C</final>", "ok", "C"),
        ("推理过程……\n<final>B</final>", "ok", "B"),
        ("答案是 C", "invalid_no_final", None),
        ("<final>A</final>\n<final>B</final>", "invalid_multiple", None),
        ("<final>A</final>\n所以选 A", "invalid_not_last", None),
        ("<final>E</final>", "invalid_bad_letter", None),
        ("", "invalid_empty", None),
    ]
    for text, status, ans in cases:
        r = parse_answer(text)
        check(r.status == status and r.answer == ans, f"{text!r} -> {status}/{ans}")


def test_subset() -> None:
    print("\n[2] 子集构建")
    rows, meta = ensure_subset(force=True)
    check(len(rows) == 200, f"总题数 = {len(rows)}")
    check(len({r['subject'] for r in rows}) == 10, "学科数 = 10")
    counts = {s: sum(1 for r in rows if r["subject"] == s) for s in SUBJECTS}
    check(all(v == 20 for v in counts.values()), f"每科 20 题: {counts}")
    check(all(r["answer"] in "ABCD" for r in rows), "所有标准答案 ∈ ABCD")
    check(len({r['qid'] for r in rows}) == 200, "qid 无重复")
    n_test = sum(1 for r in rows if r["source_split"] == "test")
    print(f"  来自 test 补题: {n_test} 条（{meta['sha256'][:12]}…）")


def test_prompts() -> None:
    print("\n[3] 提示词")
    dev = load_dev()
    rows, _ = ensure_subset()
    row = rows[0]
    for exp in EXP_CONFIGS:
        msgs = build_messages(EXP_CONFIGS[exp]["prompt"], row, dev[row["subject"]][:2])
        check(msgs[0]["role"] == "system" and msgs[-1]["role"] == "user", f"{exp}: 消息结构")
        check("<final>" in msgs[-1]["content"], f"{exp}: 含答题格式要求")
        check(row["question"][:10] in msgs[-1]["content"], f"{exp}: 含题干")
    # E02 必须带 2 个示例
    msgs = build_messages("E02", row, dev[row["subject"]][:2])
    check(msgs[-1]["content"].count("示例") >= 2, "E02: 两个示例")
    # E03 第二轮
    msgs2 = build_messages("E03", row, prior_text="<final>A</final>")
    check(len(msgs2) == 4 and msgs2[-2]["role"] == "assistant", "E03: 第二轮含上一轮回答")


def test_mock_run() -> None:
    print("\n[4] Mock 全链路（每配置 30 题）")
    LOG.mkdir(parents=True, exist_ok=True)
    engine = MockEngine()
    for exp in ["E00", "E01", "E02", "E03", "E04"]:
        out = LOG / f"selftest_{exp}.jsonl"
        if out.exists():
            out.unlink()
        agg = run(exp, engine, out, limit=30, resume=False)
        print(f"  {exp}: acc={agg['accuracy']:.1%} invalid={agg['invalid_rate']:.1%} n={agg['n']}")
        check(agg["n"] == 30, f"{exp}: 30 条日志")
        check(0.3 < agg["accuracy"] < 0.95, f"{exp}: 准确率落在合理区间")
        check(agg["latency_s"]["mean"] > 0, f"{exp}: 记录时延")
        if exp == "E03":
            check("selfcheck" in agg, "E03: 有自检翻转统计")
            check(agg["selfcheck"]["corrected"] + agg["selfcheck"]["harmed"] + agg["selfcheck"]["unchanged"] == 30,
                  "E03: 翻转统计守恒")
        if exp == "E04":
            check("vote" in agg, "E04: 有投票统计")
            check(0 <= agg["vote"]["tie_rate"] <= 1, "E04: 无共识率 ∈ [0,1]")
    print("\n示例指标输出：" + "\n" + to_markdown(aggregate(LOG / "selftest_E04.jsonl")))


def main() -> None:
    test_parser()
    test_subset()
    test_prompts()
    test_mock_run()
    print("\n" + ("全部通过 ✅" if not FAILS else f"失败 {len(FAILS)} 项 ❌: {FAILS}"))
    sys.exit(0 if not FAILS else 1)


if __name__ == "__main__":
    main()
