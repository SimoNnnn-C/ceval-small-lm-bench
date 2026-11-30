"""Probe download endpoints for model weights and dataset: HF, hf-mirror, ModelScope, GitHub.

Read-only connectivity check; prints HTTP status and elapsed ms. No files written.
"""
import time
import urllib.request

URLS = [
    ("huggingface.co model", "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/config.json"),
    ("hf-mirror.com model", "https://hf-mirror.com/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/config.json"),
    ("modelscope model", "https://www.modelscope.cn/api/v1/models/qwen/Qwen2.5-0.5B-Instruct/repo?Revision=master&FilePath=config.json"),
    ("hf dataset ceval", "https://huggingface.co/datasets/ceval/ceval-exam/resolve/main/high_school_mathematics/val.csv"),
    ("github ceval repo", "https://raw.githubusercontent.com/hkust-nlp/ceval/main/README.md"),
    ("pypi", "https://pypi.org/simple/transformers/"),
]

for name, url in URLS:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (probe)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            head = r.read(200)
        print(f"{name:24s} HTTP {r.status:3d}  {int((time.perf_counter()-t0)*1000):5d} ms  head={head[:60]!r}")
    except Exception as e:
        print(f"{name:24s} FAIL {type(e).__name__}: {str(e)[:120]}  ({int((time.perf_counter()-t0)*1000)} ms)")
