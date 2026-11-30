"""单点排查：同一题在 p1/p2 提示词、不同长度上限下的原始输出。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.prompts import FORMAT_RULE, format_question  # noqa: E402
from src.runner import HFEngine  # noqa: E402
from src.subset import ensure_subset  # noqa: E402

SYS = "你是一位严谨的考试答题助手。请阅读题目，按格式给出最终答案。"
P1 = "请直接作答。\n" + FORMAT_RULE
P2 = "请直接给出最终答案：不要写解题过程、不要复述题干、不要输出多余解释。\n" + FORMAT_RULE


def main() -> None:
    subset, _ = ensure_subset()
    picks = []
    for subj in ["high_school_mathematics", "high_school_chinese", "college_chemistry"]:
        picks.append(next(r for r in subset if r["subject"] == subj))

    engine = HFEngine(r"G:\ceval-models\Qwen2.5-0.5B-Instruct", dtype="auto", device="cuda")
    print(f"model={engine.model} device={engine.device} dtype={engine.dtype}")
    print("eos_token_id =", engine.tokenizer.eos_token_id, "| eos_token =", repr(engine.tokenizer.eos_token))
    print("generation_config:", {k: getattr(engine.lm.generation_config, k, None) for k in ("do_sample", "temperature", "top_p", "top_k", "max_new_tokens", "pad_token_id", "eos_token_id")})
    print()

    for row in picks:
        msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": format_question(row) + "\n\n" + P1}]
        for maxn in (128, 256):
            gen = engine.generate(msgs, f"dbg:p1:{row['qid']}:{maxn}", {"max_new_tokens": maxn})
            print(f"--- p1 max_new={maxn} {row['qid']} gold={row['answer']} n_new={gen['n_new_tokens']} trunc={gen['truncated']}")
            print(repr(gen["text"][:400]))
        msgs2 = [{"role": "system", "content": SYS}, {"role": "user", "content": format_question(row) + "\n\n" + P2}]
        gen = engine.generate(msgs2, f"dbg:p2:{row['qid']}", {"max_new_tokens": 256})
        print(f"--- p2 max_new=256 {row['qid']} gold={row['answer']} n_new={gen['n_new_tokens']} trunc={gen['truncated']}")
        print(repr(gen["text"][:400]))
        print()


if __name__ == "__main__":
    main()
