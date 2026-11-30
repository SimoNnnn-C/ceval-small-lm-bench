# -*- coding: utf-8 -*-
"""从 HuggingFace API 取 Qwen2.5-0.5B-Instruct 每个文件的官方 sha256 + size（LFS oid），用于下载后校验。"""
from __future__ import annotations

import json
import ssl
import urllib.request

URLS = [
    "https://huggingface.co/api/models/Qwen/Qwen2.5-0.5B-Instruct/tree/main?recursive=true",
    "https://hf-mirror.com/api/models/Qwen/Qwen2.5-0.5B-Instruct/tree/main?recursive=true",
]
UA = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}

for url in URLS:
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
            data = json.loads(r.read().decode("utf-8"))
        print(f"[ok] {url}")
        for f in data:
            if f.get("type") == "file":
                lfs = f.get("lfs") or {}
                print(f"  {f['path']:32s} size={f.get('size'):>10}  sha256={lfs.get('oid') or lfs.get('sha256') or '-'}")
        break
    except Exception as exc:  # noqa: BLE001
        print(f"[fail] {url}: {type(exc).__name__}: {str(exc)[:100]}")
