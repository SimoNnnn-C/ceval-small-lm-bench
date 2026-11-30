"""提示词变体小实验：同一批题分别用不同「直接作答」指令，比较格式遵循率。

用法::

    python -m tools.probe_prompt_variants            # 6 题 × 3 变体
    python -m tools.probe_prompt_variants --n 10
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parser import parse_answer  # noqa: E402
from src.prompts import FORMAT_RULE, format_question  # noqa: E402
from src.runner import HFEngine  # noqa: E402
from src.subset import ensure_subset  # noqa: E402

SYS = "你是一位严谨的考试答题助手。请阅读题目，按格式给出最终答案。"

VARIANTS = {
    "v0_tight": "请直接给出最终答案：不要写解题过程、不要复述题干、不要输出多余解释。\n" + FORMAT_RULE,
    "v1_plain": "请直接作答。\n" + FORMAT_RULE,
    "v2_oneline": (
        "只输出一行，且必须严格是下面这种格式（把 X 换成你选的选项字母）：\n"
        "<final>X</final>\n"
        "这一行之外不要输出任何文字。"
    ),
    "v3_sysfmt": "请直接作答。\n" + FORMAT_RULE,  # 与 v1 相同模板，但格式要求放进 system
}


def build(variant: str, row: dict) -> list[dict]:
    q = format_question(row)
    if variant == "v2_oneline":
        user = q + "\n\n" + VARIANTS[variant]
        sys_prompt = SYS
    elif variant == "v3_sysfmt":
        user = q + "\n\n请直接作答。"
        sys_prompt = SYS + "\n" + FORMAT_RULE
    else:
        user = q + "\n\n" + VARIANTS[variant]
        sys_prompt = SYS
    return [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user}]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=r"G:\ceval-models\Qwen2.5-0.5B-Instruct")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--max-new-tokens", type=int, default=64)
    args = ap.parse_args()

    subset, _ = ensure_subset()
    # 分层取前 n 题（覆盖多个学科）
    rows: list[dict] = []
    per = max(1, args.n // 10)
    for subj in sorted({r["subject"] for r in subset}):
        rows += [r for r in subset if r["subject"] == subj][:per]
    rows = rows[: args.n]

    engine = HFEngine(args.model, dtype="auto", device="cuda")
    print(f"model={engine.model} device={engine.device} dtype={engine.dtype} questions={len(rows)}\n")

    for name in VARIANTS:
        ok = 0
        print(f"===== {name} =====")
        for r in rows:
            gen = engine.generate(build(name, r), f"probe:{name}:{r['qid']}", {"max_new_tokens": args.max_new_tokens})
            pr = parse_answer(gen["text"])
            ok += 1 if pr.status == "ok" else 0
            print(
                f"[{r['subject'][:22]:22s}] gold={r['answer']} -> {pr.status:18s} "
                f"ans={pr.answer} n_new={gen['n_new_tokens']:3d} trunc={gen['truncated']} "
                f"raw={gen['text']!r}"
            )
        print(f"--> 格式有效 {ok}/{len(rows)}\n")


if __name__ == "__main__":
    main()
