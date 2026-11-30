"""构建 200 题子集（10 学科 × 20 题）。

规则（冻结版 v1）：
1. 学科固定为 prompts.SUBJECTS 的 10 个，顺序固定。
2. 每个学科：先按 id 升序取 val 全部题，仍不足 20 时按 id 升序从 test 补足。
3. 因为 val 每科只有 18–24 题，实际会有 5 题来自 test（数学 2、物理/化学/生物/语文/地理/政治/大学物理各 1），
   语文 19+1=20。报告里必须写明"val 优先 + test 补齐"的规则及补齐清单。
4. 题目内容、选项、标准答案原样保留，不改写、不筛选难度。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .prompts import SUBJECTS, SUBJECT_ZH

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
NORMALIZED = DATA_DIR / "normalized"
SUBSET_PATH = DATA_DIR / "subset_200.jsonl"
META_PATH = DATA_DIR / "subset_200_meta.json"
PER_SUBJECT = 20
SEED = 20261109  # 仅记录用；本题库构建是完全确定性的，不依赖随机数


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_dev() -> dict[str, list[dict]]:
    """同学科 dev 示例（每科 5 条），供 E02/E06 few-shot 用。"""
    out: dict[str, list[dict]] = {s: [] for s in SUBJECTS}
    for r in load_jsonl(NORMALIZED / "dev.jsonl"):
        if r["subject"] in out:
            out[r["subject"]].append(r)
    for s in out:
        out[s].sort(key=lambda x: x["qid"])
    return out


def build_subset() -> tuple[list[dict], dict]:
    val = {s: [] for s in SUBJECTS}
    test = {s: [] for s in SUBJECTS}
    for r in load_jsonl(NORMALIZED / "val.jsonl"):
        if r["subject"] in val:
            val[r["subject"]].append(r)
    for r in load_jsonl(NORMALIZED / "test.jsonl"):
        if r["subject"] in test:
            test[r["subject"]].append(r)

    subset: list[dict] = []
    per_subject: dict[str, dict] = {}
    idx = 0
    for s in SUBJECTS:
        vs = sorted(val[s], key=lambda x: x["qid"])
        ts = sorted(test[s], key=lambda x: x["qid"])
        picked = [(r, "val") for r in vs[:PER_SUBJECT]]
        if len(picked) < PER_SUBJECT:
            need = PER_SUBJECT - len(picked)
            used = {r["qid"] for r, _ in picked}
            extra = [r for r in ts if r["qid"] not in used][:need]
            picked += [(r, "test") for r in extra]
        assert len(picked) == PER_SUBJECT, f"{s} 只有 {len(picked)} 题"
        for r, src in picked:
            idx += 1
            subset.append(
                {
                    "index": idx,
                    "qid": r["qid"],
                    "subject": s,
                    "subject_zh": SUBJECT_ZH[s],
                    "source_split": src,
                    "orig_id": r["qid"],
                    "question": r["question"],
                    "A": r["A"],
                    "B": r["B"],
                    "C": r["C"],
                    "D": r["D"],
                    "answer": r["answer"].strip().upper(),
                }
            )
        per_subject[s] = {
            "n": len(picked),
            "from_val": sum(1 for _, src in picked if src == "val"),
            "from_test": sum(1 for _, src in picked if src == "test"),
            "test_ids": [r["qid"] for r, src in picked if src == "test"],
        }

    assert len(subset) == len(SUBJECTS) * PER_SUBJECT
    meta = {
        "version": "subset200-v1",
        "rule": "10 学科 × 20 题；每科按 id 升序取 val 全部，不足 20 从 test 按 id 升序补足",
        "seed_note": f"确定性构建，不依赖随机数；记录 seed={SEED} 仅为复现说明",
        "n_total": len(subset),
        "n_subjects": len(SUBJECTS),
        "per_subject": per_subject,
        "sha256": "",
    }
    payload = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in subset) + "\n"
    meta["sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return subset, meta


def ensure_subset(force: bool = False) -> tuple[list[dict], dict]:
    if not force and SUBSET_PATH.exists() and META_PATH.exists():
        rows = load_jsonl(SUBSET_PATH)
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        return rows, meta
    rows, meta = build_subset()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SUBSET_PATH.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows, meta


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="重新构建并覆盖")
    ap.add_argument("--table", action="store_true", help="打印每科明细")
    args = ap.parse_args()

    rows, meta = ensure_subset(force=args.force)
    print(f"subset: {meta['n_total']} 题 / {meta['n_subjects']} 学科  sha256={meta['sha256'][:16]}…")
    if args.table:
        print(f"{'学科':<26}{'中文':<10}{'题数':>4}{'val':>5}{'test':>6}")
        for s in SUBJECTS:
            d = meta["per_subject"][s]
            print(f"{s:<26}{SUBJECT_ZH[s]:<10}{d['n']:>4}{d['from_val']:>5}{d['from_test']:>6}")
        print("\n来自 test 的题:")
        for s in SUBJECTS:
            ids = meta["per_subject"][s]["test_ids"]
            if ids:
                print(f"  {s}: {', '.join(ids)}")


if __name__ == "__main__":
    main()
