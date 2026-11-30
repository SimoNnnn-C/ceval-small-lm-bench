"""检查少样本（E02/E06）对「格式遵循率」的影响：0.5B 直接作答时大量输出裸字母。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parser import parse_answer  # noqa: E402
from src.prompts import build_messages  # noqa: E402
from src.runner import HFEngine  # noqa: E402
from src.subset import ensure_subset, load_dev  # noqa: E402


def main() -> None:
    subset, _ = ensure_subset()
    dev = load_dev()
    rows: list[dict] = []
    for subj in sorted({r["subject"] for r in subset}):
        rows += [r for r in subset if r["subject"] == subj][:1]
    engine = HFEngine(r"G:\ceval-models\Qwen2.5-0.5B-Instruct", dtype="auto", device="cuda")
    print(f"questions={len(rows)} model={engine.model}\n")
    for exp, k in [("E06", 1), ("E02", 2)]:
        ok = acc = 0
        for r in rows:
            msgs = build_messages(exp, r, dev[r["subject"]][:k])
            gen = engine.generate(msgs, f"few:{exp}:{r['qid']}", {"max_new_tokens": 256})
            pr = parse_answer(gen["text"])
            good = pr.status == "ok"
            ok += good
            acc += bool(good and pr.answer == r["answer"])
            print(f"[{exp}] {r['subject'][:20]:20s} gold={r['answer']} -> {pr.status:16s} ans={pr.answer} n_new={gen['n_new_tokens']:3d} raw={gen['text'][:60]!r}")
        print(f"== {exp}: 格式有效 {ok}/{len(rows)}，准确 {acc}/{len(rows)}\n")


if __name__ == "__main__":
    main()
