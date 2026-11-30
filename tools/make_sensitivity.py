"""严格协议 vs 宽松提取 的敏感性分析表（作业要求的“固定规则提取”主分数不变）。

用法::

    python -m tools.make_sensitivity              # 扫 results/logs/*.jsonl
    python -m tools.make_sensitivity --out x.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.metrics import aggregate  # noqa: E402


def _load(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", default=str(ROOT / "results" / "logs"))
    ap.add_argument("--out", default=str(ROOT / "results" / "敏感性分析_宽松提取.md"))
    args = ap.parse_args()

    logs = sorted(Path(args.logs).glob("*.jsonl"))
    body = ["# 敏感性分析：严格 `<final>` 协议 vs 宽松提取", "",
            "主分数（准确率/格式有效率）仍按严格协议；本表只回答“若允许裸字母/半截标签，分数会变成多少”，",
            "用来解释 0.5B 这类指令遵循能力弱的小模型上，格式失败会吞掉多少真实答题能力。", ""]

    print(f"{'exp':6} {'n':>4} {'严格acc':>8} {'严格fmt':>8} {'宽松acc':>8} {'宽松fmt':>8} {'Δacc':>7}")
    body += ["| 配置 | n | 严格准确率 | 严格格式有效率 | 宽松准确率 | 宽松格式有效率 | 准确率增量 |",
             "|---|---|---|---|---|---|---|"]
    for p in logs:
        try:
            rows = _load(p)
        except Exception as exc:  # 坏日志不参与统计
            print(f"[skip] {p.name}: {exc}")
            continue
        if not rows:
            continue
        agg = aggregate(p)
        if "lenient" not in agg:
            continue
        la, lf = agg["lenient"]["accuracy"], agg["lenient"]["format_rate"]
        sa, sf = agg["accuracy"], agg["format_rate"]
        print(f"{agg['exp']:6} {agg['n']:>4} {sa:>8.1%} {sf:>8.1%} {la:>8.1%} {lf:>8.1%} {la - sa:>+7.1%}")
        body.append(
            f"| {agg['exp']} | {agg['n']} | {sa:.1%} | {sf:.1%} | {la:.1%} | {lf:.1%} | {la - sa:+.1%} |"
        )

    body += ["", "> 宽松规则：严格命中 → 同 strict；`<B>` 半截标签 → angle；整段仅一个字母 → bare；",
             "> 最后一行独立出现唯一选项字母 → last_letter；其余仍记为无效（不猜）。多采样配置对宽松答案做同样的冻结投票。", ""]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(body), encoding="utf-8")
    print(f"\n已写 {out}")


if __name__ == "__main__":
    main()
