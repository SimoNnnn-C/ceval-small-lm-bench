"""指标汇总：准确率（严格计错 invalid）、invalid 率、分学科、时延、E03 翻转、E04 投票一致性。"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .parser import parse_answer, parse_answer_lenient


def _lenient_final(r: dict) -> tuple[str | None, str]:
    """宽松提取同一道题的最终答案（只用于敏感性分析，不作为主分数）。"""
    raws = r.get("raw_texts") or []
    if not raws:
        return None, "none"
    if r.get("exp") == "E03":  # 最终答案取第二轮
        lr = parse_answer_lenient(raws[-1])
        return lr.answer, lr.method
    if len(raws) > 1:  # 多采样：对宽松答案做同样的冻结投票
        answers = [parse_answer_lenient(t).answer for t in raws]
        valid = [a for a in answers if a]
        if not valid:
            return None, "none"
        counts: dict[str, int] = {}
        for a in valid:
            counts[a] = counts.get(a, 0) + 1
        best = max(counts.values())
        winners = [k for k, v in counts.items() if v == best]
        return (winners[0] if len(winners) == 1 else valid[0]), "vote"
    lr = parse_answer_lenient(raws[0])
    return lr.answer, lr.method


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def load_log(path: str | Path) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def aggregate(path: str | Path) -> dict:
    rows = load_log(path)
    if not rows:
        raise ValueError(f"空日志: {path}")
    n = len(rows)
    valid = [r for r in rows if r.get("status") == "ok"]
    correct = sum(1 for r in rows if r.get("correct"))
    k, ci_lo, ci_hi = correct, *wilson_ci(correct, n)

    by_subject: dict[str, dict] = {}
    for r in rows:
        s = r["subject"]
        d = by_subject.setdefault(s, {"n": 0, "correct": 0, "invalid": 0})
        d["n"] += 1
        d["correct"] += 1 if r.get("correct") else 0
        d["invalid"] += 0 if r.get("status") == "ok" else 1

    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r.get("status", "unknown")] = status_counts.get(r.get("status", "unknown"), 0) + 1

    lat = sorted(r.get("latency_s", 0.0) for r in rows)
    toks = [r.get("n_new_tokens", 0) for r in rows]

    out = {
        "log": str(path),
        "exp": rows[0].get("exp"),
        "engine": rows[0].get("engine"),
        "model": rows[0].get("model"),
        "n": n,
        "correct": correct,
        "accuracy": k / n,
        "accuracy_ci95": [ci_lo, ci_hi],
        "accuracy_valid_only": (sum(1 for r in valid if r.get("correct")) / len(valid)) if valid else None,
        "invalid_rate": 1 - len(valid) / n,
        # 作业 L58：答案格式有效率；L59：截断率单独报告（截断的回答仍照常计分）
        "format_rate": len(valid) / n,
        "truncated_rate": sum(1 for r in rows if r.get("truncated")) / n,
        "total_s": sum(lat),
        "avg_s": sum(lat) / n,
        "n_calls": sum(int(r.get("n_calls") or 1) for r in rows),
        "status_counts": status_counts,
        "by_subject": by_subject,
        "latency_s": {
            "mean": sum(lat) / n,
            "p50": lat[n // 2],
            "p90": lat[min(n - 1, int(n * 0.9))],
            "max": lat[-1],
        },
        "new_tokens_mean": sum(toks) / n,
        "peak_rss_mb": max((r.get("mem_rss_mb") or 0) for r in rows),
    }

    if out["exp"] == "E03":
        r1_ok = sum(1 for r in rows if r.get("r1_correct"))
        corrected = sum(1 for r in rows if r.get("r1_correct") is False and r.get("correct") is True)
        harmed = sum(1 for r in rows if r.get("r1_correct") is True and r.get("correct") is False)
        out["selfcheck"] = {
            "r1_accuracy": r1_ok / n,
            "corrected": corrected,
            "harmed": harmed,
            "unchanged": n - corrected - harmed,
        }
    if out["exp"] == "E04":
        ties = sum(1 for r in rows if r.get("vote_tie"))
        out["vote"] = {
            "tie_rate": ties / n,
            "unanimous_rate": sum(1 for r in rows if r.get("vote_unanimous")) / n,
        }
    # 敏感性分析：宽松提取（不改变主分数，只回答“若允许裸字母/半截标签会怎样”）
    lenient_pairs = [_lenient_final(r) for r in rows]
    len_answers = [p[0] for p in lenient_pairs]
    len_ok = sum(1 for a, r in zip(len_answers, rows) if a and a == r.get("gold"))
    len_valid = sum(1 for a in len_answers if a)
    methods: dict[str, int] = {}
    for _, m in lenient_pairs:
        methods[m] = methods.get(m, 0) + 1
    out["lenient"] = {
        "accuracy": len_ok / n,
        "accuracy_ci95": list(wilson_ci(len_ok, n)),
        "format_rate": len_valid / n,
        "methods": methods,
    }
    return out


def to_markdown(agg: dict) -> str:
    lines = [
        f"### {agg['exp']} · {agg['model']} · engine={agg['engine']}",
        "",
        f"- 题数 n = {agg['n']}",
        f"- 准确率 = **{agg['accuracy']:.1%}** （95% CI {agg['accuracy_ci95'][0]:.1%}–{agg['accuracy_ci95'][1]:.1%}）",
        f"- 只看可解析样本 = {agg['accuracy_valid_only']:.1%}" if agg["accuracy_valid_only"] is not None else "",
        f"- invalid 率 = {agg['invalid_rate']:.1%}  "
        + "  ".join(f"{k}={v}" for k, v in sorted(agg["status_counts"].items())),
        f"- 答案格式有效率 = {agg.get('format_rate', 1 - agg['invalid_rate']):.1%}",
        f"- 截断率 = {agg.get('truncated_rate', 0.0):.1%}（达到 max_new_tokens={agg.get('config', {}).get('max_new_tokens', '?')} 上限，仍照常计分）",
        f"- 总耗时 = {agg.get('total_s', 0.0) / 60:.1f} min，单题均值 = {agg.get('avg_s', agg['latency_s']['mean']):.2f}s，生成次数 = {agg.get('n_calls', agg['n'])}",
        f"- 单题时延 mean={agg['latency_s']['mean']:.2f}s p90={agg['latency_s']['p90']:.2f}s 新生成 {agg['new_tokens_mean']:.0f} tok",
        (
            f"- 宽松提取（**敏感性分析，非主分数**）= {agg['lenient']['accuracy']:.1%}，"
            f"宽松格式有效率 = {agg['lenient']['format_rate']:.1%}；来源 {agg['lenient']['methods']}"
        )
        if "lenient" in agg
        else "",
        "",
        "| 学科 | n | 准确率 | invalid |",
        "|---|---|---|---|",
    ]
    for s, d in sorted(agg["by_subject"].items()):
        lines.append(f"| {s} | {d['n']} | {d['correct'] / d['n']:.0%} | {d['invalid']} |")
    if "selfcheck" in agg:
        sc = agg["selfcheck"]
        lines += [
            "",
            f"自检效果：第一轮 {sc['r1_accuracy']:.1%} → 改对 {sc['corrected']}、改错 {sc['harmed']}、不变 {sc['unchanged']}",
        ]
    if "vote" in agg:
        v = agg["vote"]
        lines += ["", f"投票：无共识率 {v['tie_rate']:.1%}、一致率 {v['unanimous_rate']:.1%}"]
    return "\n".join(x for x in lines if x)


if __name__ == "__main__":
    import sys

    p = sys.argv[1] if len(sys.argv) > 1 else "results/logs/E00.jsonl"
    print(to_markdown(aggregate(p)))
