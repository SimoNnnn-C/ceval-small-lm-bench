# -*- coding: utf-8 -*-
"""测三个下载源的吞吐（各拉 20 MB Range），决定 988 MB 大文件从哪下最快。"""
from __future__ import annotations

import ssl
import time
import urllib.request

TESTS = [
    ("hf", "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors"),
    ("hf-mirror", "https://hf-mirror.com/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors"),
    ("modelscope", "https://modelscope.cn/models/Qwen/Qwen2.5-0.5B-Instruct/resolve/master/model.safetensors"),
]
CHUNK = 20 * 1024 * 1024


def speed(name: str, url: str) -> None:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes=0-{CHUNK-1}"})
    t0 = time.time()
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            while got < CHUNK:
                b = r.read(min(1 << 20, CHUNK - got))
                if not b:
                    break
                got += len(b)
                if time.time() - t0 > 25:  # 最多测 25 秒
                    break
    except Exception as exc:  # noqa: BLE001
        print(f"{name:11s} FAIL {type(exc).__name__}: {str(exc)[:100]}")
        return
    dt = max(time.time() - t0, 1e-6)
    print(f"{name:11s} {got/1e6:6.1f} MB in {dt:5.1f}s  →  {got/1e6/dt:5.2f} MB/s   "
          f"(988 MB 约需 {988/(got/1e6/dt)/60:4.1f} min)")


for n, u in TESTS:
    speed(n, u)
