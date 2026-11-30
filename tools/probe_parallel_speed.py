# -*- coding: utf-8 -*-
"""并发测速：对同一模型文件的不同镜像，各开 N 条 Range 连接拉 4 MB，比较单连接 vs 并发吞吐。"""
from __future__ import annotations

import ssl
import threading
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}
CHUNK = 4 << 20
NS = 4
SOURCES = {
    "modelscope": "https://modelscope.cn/models/Qwen/Qwen2.5-0.5B-Instruct/resolve/master/model.safetensors",
    "hf": "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors",
    "hf-mirror": "https://hf-mirror.com/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors",
}


def one(url: str, start: int, out: list, idx: int) -> None:
    req = urllib.request.Request(url, headers={**UA, "Range": f"bytes={start}-{start+CHUNK-1}"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
            n = 0
            while True:
                b = r.read(1 << 16)
                if not b:
                    break
                n += len(b)
            out[idx] = n
    except Exception as exc:  # noqa: BLE001
        out[idx] = f"{type(exc).__name__}: {str(exc)[:60]}"


def main() -> None:
    for name, url in SOURCES.items():
        out: list = [0] * NS
        t0 = time.time()
        ts = [threading.Thread(target=one, args=(url, i * CHUNK, out, i)) for i in range(NS)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        dt = time.time() - t0
        if all(isinstance(x, int) for x in out):
            total = sum(out)
            print(f"{name:10s} 并发 {NS}×{CHUNK/1e6:.0f}MB: {total/1e6:.1f} MB / {dt:.1f}s = {total/dt/1e6:.2f} MB/s (单线程≈{total/dt/1e6/NS:.2f})")
        else:
            print(f"{name:10s} 失败: {[x for x in out if isinstance(x, str)][:2]}")


if __name__ == "__main__":
    main()
