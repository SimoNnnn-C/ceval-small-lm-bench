"""Download C-Eval parquet splits from HF and normalize them to JSONL.

C-Eval val splits are only 18-20 rows per subject, so the 200-question subset needs
a documented top-up policy. This script fetches dev/val/test for the chosen subjects,
verifies the answer column, and writes:
  ceval/data/raw/<subject>_<split>.parquet
  ceval/data/normalized/<split>.jsonl   one object per question
  ceval/data/data_summary.json          per-subject counts + answer coverage
"""
import json
import os
import shutil
import sys
import time
import urllib.request

import pyarrow.parquet as pq

CEVAL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(CEVAL, "data", "raw")
NORM = os.path.join(CEVAL, "data", "normalized")
BASE = "https://huggingface.co/datasets/ceval/ceval-exam/resolve/main/{s}/{sp}-00000-of-00001.parquet"

SUBJECTS = [
    "high_school_mathematics", "high_school_physics", "high_school_chemistry",
    "high_school_biology", "high_school_chinese", "high_school_history",
    "high_school_geography", "high_school_politics", "college_physics", "college_chemistry",
]


def fetch(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return os.path.getsize(dest)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "ceval-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(tmp, dest)
    return os.path.getsize(dest)


def main():
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(NORM, exist_ok=True)
    summary = {}
    for split in ("dev", "val", "test"):
        rows_out = []
        for s in SUBJECTS:
            path = os.path.join(RAW, f"{s}_{split}.parquet")
            try:
                size = fetch(BASE.format(s=s, sp=split), path)
            except Exception as e:
                print(f"FETCH FAIL {s} {split}: {type(e).__name__}: {str(e)[:80]}")
                continue
            table = pq.read_table(path)
            cols = table.column_names
            data = table.to_pylist()
            answered = sum(1 for r in data if str(r.get("answer", "")).strip())
            summary.setdefault(s, {})[split] = {"n": len(data), "answered": answered, "bytes": size}
            for i, r in enumerate(data):
                rows_out.append({
                    "qid": f"{s}-{split}-{i:03d}",
                    "subject": s,
                    "split": split,
                    "question": r.get("question", ""),
                    "A": r.get("A", ""),
                    "B": r.get("B", ""),
                    "C": r.get("C", ""),
                    "D": r.get("D", ""),
                    "answer": str(r.get("answer", "")).strip(),
                    "explanation": r.get("explanation", ""),
                })
            print(f"{s:26s} {split:5s} n={len(data):4d} answered={answered:4d} cols={cols}")
        with open(os.path.join(NORM, f"{split}.jsonl"), "w", encoding="utf-8") as f:
            for r in rows_out:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"--- wrote {len(rows_out)} rows to normalized/{split}.jsonl")
    with open(os.path.join(CEVAL, "data", "data_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    # top-up check for 10 x 20
    print("\n=== 10 subjects x 20 feasibility")
    for s in SUBJECTS:
        v = summary.get(s, {}).get("val", {}).get("n", 0)
        t = summary.get(s, {}).get("test", {}).get("n", 0)
        print(f"  {s:26s} val={v:3d} -> need {max(0, 20 - v)} from test; test={t}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
