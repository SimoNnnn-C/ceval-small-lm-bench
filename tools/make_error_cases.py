"""从正式日志里抽 ≥5 个不同题目的错误案例（作业 L146 要求）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="E00")
    ap.add_argument("--logs", default=str(ROOT / "results" / "logs"))
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--out", default=str(ROOT / "results" / "错误案例.md"))
    args = ap.parse_args()

    rows = load(Path(args.logs) / f"{args.exp}_hf.jsonl")
    wrong = [r for r in rows if not r.get("correct")]
    # 优先不同学科、不同 invalid 类型
    picked, seen_subj, seen_stat = [], set(), set()
    for want_new in (True, False):
        for r in wrong:
            if len(picked) >= args.n:
                break
            s, st = r.get("subject"), r.get("status")
            if r.get("qid") in {p["qid"] for p in picked}:
                continue
            if want_new and (s in seen_subj or st in seen_stat):
                continue
            picked.append(r)
            seen_subj.add(s)
            seen_stat.add(st)

    lines = [f"# 错误案例（来自 {args.exp}，共 {len(wrong)}/{len(rows)} 题错误，抽取 {len(picked)} 例）", ""]
    for i, r in enumerate(picked, 1):
        lines += [
            f"## 案例 {i} · `{r['qid']}` · {r['subject']}",
            "",
            f"- 标准答案：**{r['gold']}**；模型答案：{r.get('answer') or '（未给出可解析答案）'}",
            f"- 解析状态：`{r['status']}`；截断：{r.get('truncated')}；新生成 {r.get('n_new_tokens')} tok",
            f"- 原始输出：",
            "",
            "```text",
            (r.get("raw_texts") or [""])[-1][:1200],
            "```",
            "",
        ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"写入 {out}（{len(picked)} 例）")


if __name__ == "__main__":
    main()
