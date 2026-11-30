"""Audit C-Eval split sizes through the HF datasets-server API (no pyarrow needed).

Writes ceval/data_audit.json: per-subject rows for dev/val/test, so the 200-question
subset can be planned against real availability instead of assumption.
"""
import json
import os
import time
import urllib.request

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_audit.json")
SUBJECTS = [
    "high_school_mathematics", "high_school_physics", "high_school_chemistry",
    "high_school_biology", "high_school_chinese", "high_school_history",
    "high_school_geography", "high_school_politics",
    "college_physics", "college_chemistry", "college_economics", "college_programming",
    "computer_network", "operating_system", "probability_and_statistics",
    "advanced_mathematics", "discrete_mathematics", "logic",
    "law", "clinical_medicine", "basic_medicine", "veterinary_medicine",
    "middle_school_mathematics", "middle_school_physics",
    "accountant", "education_science", "business_administration",
]
BASE = "https://datasets-server.huggingface.co/rows?dataset=ceval/ceval-exam&config={s}&split={sp}&offset=0&length=1"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ceval-probe"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


result = {}
for s in SUBJECTS:
    row = {}
    for sp in ("dev", "val", "test"):
        try:
            d = get(BASE.format(s=s, sp=sp))
            row[sp] = d["num_rows_total"]
        except Exception as e:
            row[sp] = f"ERR {type(e).__name__}: {str(e)[:60]}"
        time.sleep(0.1)
    result[s] = row
    print(f"{s:30s} dev={row['dev']!s:>6} val={row['val']!s:>6} test={row['test']!s:>6}")

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print("\nwrote", OUT)
