"""汇总所有正式日志 → results/指标表.md（作业 L58 的指标 + 敏感性对照）。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.metrics import aggregate  # noqa: E402

EXP_ORDER = ["E00", "E01", "E02", "E03", "E04", "E05", "E06"]
DESC = {
    "E00": "基线：零示例、greedy",
    "E01": "格式强化提示（正反例）",
    "E02": "两道同学科少样本（dev）",
    "E03": "中性自检 + 取第二轮",
    "E04": "三采样 + 冻结投票",
    "E05": "单采样归因对照（T=0.7）",
    "E06": "单示例 k=1（k 参数分析）",
}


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
    ap.add_argument("--logs", default=str(ROOT / "results" / "logs"))
    ap.add_argument("--out", default=str(ROOT / "results" / "指标表.md"))
    args = ap.parse_args()

    logs_dir = Path(args.logs)
    aggs: list[tuple[str, dict]] = []
    for exp in EXP_ORDER:
        p = logs_dir / f"{exp}_hf.jsonl"
        if not p.exists() or p.stat().st_size == 0:
            continue
        aggs.append((exp, aggregate(p)))

    lines = ["# 指标表（正式实验 · 全子集 200 题）", "",
             "> 主分数按严格 `<final>X</final>` 协议（作业 L57）；宽松提取列只作敏感性分析。", "",
             "| 配置 | 说明 | 准确率 (95% CI) | 格式有效率 | 截断率 | 宽松准确率 | 宽松格式率 | 平均单题(s) | 总耗时(s) | 生成次数 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for exp, a in aggs:
        ci = f"{a['accuracy_ci95'][0]:.0%}–{a['accuracy_ci95'][1]:.0%}"
        ln = a.get("lenient") or {}
        lines.append(
            f"| {exp} | {DESC.get(exp, '')} | **{a['accuracy']:.1%}** ({ci}) | {a['format_rate']:.1%} | "
            f"{a['truncated_rate']:.1%} | {ln.get('accuracy', 0):.1%} | {ln.get('format_rate', 0):.1%} | "
            f"{a['avg_s']:.2f} | {a['total_s']:.0f} | {a['n_calls']} |"
        )

    if aggs:
        subjects = sorted({s for _, a in aggs for s in a["by_subject"]})
        lines += ["", "## 分学科准确率（严格协议）", "",
                  "| 配置 | " + " | ".join(subjects) + " |",
                  "|" + "---|" * (len(subjects) + 1)]
        for exp, a in aggs:
            cells = []
            for s in subjects:
                d = a["by_subject"].get(s)
                cells.append(f"{d['correct'] / d['n']:.0%}" if d and d["n"] else "-")
            lines.append("| " + exp + " | " + " | ".join(cells) + " |")

        lines += ["", "## 解析状态分布（严格协议）", ""]
        for exp, a in aggs:
            st = "，".join(f"{k}={v}" for k, v in sorted(a["status_counts"].items()))
            lines.append(f"- **{exp}**：{st}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"写入 {out}（{len(aggs)} 个配置）")
    for exp, a in aggs:
        ln = a.get("lenient") or {}
        print(f"{exp}: acc={a['accuracy']:.1%} fmt={a['format_rate']:.1%} trunc={a['truncated_rate']:.1%} "
              f"lenient={ln.get('accuracy', 0):.1%} avg={a['avg_s']:.2f}s n_calls={a['n_calls']}")


if __name__ == "__main__":
    main()
