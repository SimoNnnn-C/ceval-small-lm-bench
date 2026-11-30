# -*- coding: utf-8 -*-
"""单源吞吐快测：python -u -m tools.probe_speed_one <name> [秒数]

用 range 拉取指定秒数，打印即时速率，判断 988 MB 从哪个源下最快。
"""
from __future__ import annotations

import ssl
import sys
import time
import urllib.request

URLS = {
    "hf": "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors",
    "hf-mirror": "https://hf-mirror.com/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors",
    "modelscope": "https://modelscope.cn/models/Qwen/Qwen2.5-0.5B-Instruct/resolve/master/model.safetensors",
}


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "modelscope"
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
    url = URLS[name]
    ctx = ssl.create_default_context()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-104857599"},
    )
    t0 = time.time()
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
            while time.time() - t0 < secs:
                b = r.read(1 << 20)
                if not b:
                    break
                got += len(b)
    except Exception as exc:  # noqa: BLE001
        print(f"{name}: FAIL {type(exc).__name__}: {str(exc)[:120]}")
        return 1
    dt = time.time() - t0
    mbps = got / 1e6 / max(dt, 1e-6)
    print(f"{name}: {got/1e6:.1f} MB in {dt:.1f}s → {mbps:.2f} MB/s，988 MB 预计 {988/mbps/60:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
