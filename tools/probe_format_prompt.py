"""格式强化提示变体对比：0.5B 的主要瓶颈是「不输出 <final> 标签」，不是推理长度。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parser import parse_answer  # noqa: E402
from src.prompts import FORMAT_RULE, format_question  # noqa: E402
from src.runner import HFEngine  # noqa: E402
from src.subset import ensure_subset, load_dev  # noqa: E402

SYS = "你是一位严谨的考试答题助手。请阅读题目，按格式给出最终答案。"
TIGHT = "请直接给出最终答案：不要写解题过程、不要复述题干、不要输出多余解释。\n"

VARIANTS = {
    # A：现基线
    "p2": TIGHT + FORMAT_RULE,
    # A1：给一行示例输出（用户视角"照抄格式"）
    "a1_example": TIGHT + FORMAT_RULE + "\n输出示例：<final>C</final>",
    # A2：正反例澄清
    "a2_contrast": TIGHT
    + FORMAT_RULE
    + "\n正确示例：<final>C</final>\n错误示例（不要这样）：C 或 答案选C 或 <C>",
    # A3：强调"必须带标签，否则无效"
    "a3_must": TIGHT
    + "最后一行必须且只能是 <final>选项字母</final> 这个形状；没有这个标签的回答会被判为无效。",
}


def main() -> None:
    subset, _ = ensure_subset()
    dev = load_dev()
    rows: list[dict] = []
    for subj in sorted({r["subject"] for r in subset}):
        rows += [r for r in subset if r["subject"] == subj][:1]
    engine = HFEngine(r"G:\ceval-models\Qwen2.5-0.5B-Instruct", dtype="auto", device="cuda")
    print(f"questions={len(rows)}\n")

    for name, tail in VARIANTS.items():
        ok = acc = 0
        details = []
        for r in rows:
            msgs = [
                {"role": "system", "content": SYS},
                {"role": "user", "content": format_question(r) + "\n\n" + tail},
            ]
            gen = engine.generate(msgs, f"fmt:{name}:{r['qid']}", {"max_new_tokens": 256})
            pr = parse_answer(gen["text"])
            good = pr.status == "ok"
            ok += good
            acc += bool(good and pr.answer == r["answer"])
            details.append(f"{r['subject'][:14]}:{pr.status[:12]}/{gen['n_new_tokens']}")
        print(f"== {name}: 格式有效 {ok}/{len(rows)}，准确 {acc}/{len(rows)}")
        print("   " + "  ".join(details) + "\n")


if __name__ == "__main__":
    main()
