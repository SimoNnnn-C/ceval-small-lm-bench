"""从 results/logs/*.summary.json 生成作业要求的「实验记录表」（13 个字段，L129）。

用法::

    python -m tools.make_record_table                # 打印到屏幕
    python -m tools.make_record_table --out results/实验记录表.md
    python -m tools.make_record_table --owner 张三    # 指定负责人列（默认按 EXP_OWNER 猜测）

字段：实验编号 / 负责人 / 模型版本与精度 / 基准与样本数 / 改动说明 / 随机种子 /
      解码参数 / 设备与线程 / 调用次数 / 总耗时 / 得分 / 格式有效率与截断率 / 运行 commit
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "results" / "logs"

# 分工（可改成真实姓名；与 00_执行计划 的分工表一致）
EXP_OWNER = {
    "E00": "成员2/B（基线）",
    "E01": "成员1/A（提示词）",
    "E02": "成员1/A（少样本）",
    "E03": "成员3/C（自检）",
    "E04": "成员4/D（采样投票）",
    "E05": "成员4/D（归因）",
    "E06": "成员2/B（消融 k=1）",
}
ORDER = ["E00", "E01", "E02", "E03", "E04", "E05", "E06"]


def _decode(cfg: dict) -> str:
    if cfg.get("do_sample"):
        return f"sample T={cfg.get('temperature')} top_p={cfg.get('top_p')}"
    return "greedy"


def load_summaries() -> list[dict]:
    rows = []
    for p in sorted(LOG_DIR.glob("*.summary.json")):
        if "selftest" in p.name:
            continue
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:  # 半截文件跳过
            print(f"[skip] {p.name}: {e}")
            continue
        if r.get("engine") == "mock":
            continue
        rows.append(r)
    rows.sort(key=lambda r: ORDER.index(r["exp"]) if r.get("exp") in ORDER else 99)
    return rows


def to_markdown(rows: list[dict]) -> str:
    head = [
        "| 实验编号 | 负责人 | 模型版本与精度 | 基准与样本数 | 改动说明 | 随机种子 | 解码参数 | 设备与线程 | 调用次数 | 总耗时 | 得分 | 格式有效率 / 截断率 | 运行 commit |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    body = []
    for r in rows:
        cfg = r.get("config", {})
        device = cfg.get("device", "?")
        threads = cfg.get("threads", "默认")
        body.append(
            "| {exp} | {owner} | {model} / {dtype} | C-Eval 子集 {n} 题 | {desc} | {seed} | {decode} | {device} / {threads} 线程 | {calls} | {wall:.1f} min | {acc:.1%}（95% CI {lo:.1%}–{hi:.1%}） | {fmt:.1%} / {trunc:.1%} | `{commit}` |".format(
                exp=r["exp"],
                owner=EXP_OWNER.get(r["exp"], "—"),
                model=r.get("model", "?"),
                dtype=cfg.get("dtype", "?"),
                n=r.get("n", "?"),
                desc=cfg.get("desc", ""),
                seed=cfg.get("seed", "?"),
                decode=_decode(cfg),
                device=device,
                threads=threads,
                calls=r.get("n_calls", "?"),
                wall=r.get("wall_s", 0.0) / 60,
                acc=r.get("accuracy", 0.0),
                lo=r.get("accuracy_ci95", [0, 0])[0],
                hi=r.get("accuracy_ci95", [0, 0])[1],
                fmt=r.get("format_rate", 0.0),
                trunc=r.get("truncated_rate", 0.0),
                commit=(r.get("commit") or "n/a")[:12],
            )
        )
    return "\n".join(head + body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="写入的 Markdown 路径（默认只打印）")
    args = ap.parse_args()

    rows = load_summaries()
    if not rows:
        raise SystemExit(f"没有找到 {LOG_DIR}/*.summary.json，先跑实验")
    md = to_markdown(rows)
    print(md)
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md + "\n", encoding="utf-8")
        print(f"\n已写入 {out}")


if __name__ == "__main__":
    main()
