# -*- coding: utf-8 -*-
"""多线程分块下载模型（modelscope / hf / hf-mirror），支持断点续传。

单线程从 modelscope 只有 ~0.05–0.5 MB/s，988 MB 的 model.safetensors 要跑几小时；
本脚本开 N 条 Range 连接并行拉不同分块写同一 .part 文件的不同偏移，实测可显著提速。

用法::

    python -m tools.fetch_model_fast                        # 默认 modelscope → G:\\ceval-models\\...
    python -m tools.fetch_model_fast --src hf --workers 8
    python -m tools.fetch_model_fast --dest G:\\ceval-models\\Qwen2.5-0.5B-Instruct --only model.safetensors
"""
from __future__ import annotations

import argparse
import os
import ssl
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = "Qwen/Qwen2.5-0.5B-Instruct"
DEFAULT_DEST = Path(r"G:\ceval-models\Qwen2.5-0.5B-Instruct")
SRC = {
    "modelscope": "https://modelscope.cn/models/{repo}/resolve/master/{file}",
    "hf": "https://huggingface.co/{repo}/resolve/main/{file}",
    "hf-mirror": "https://hf-mirror.com/{repo}/resolve/main/{file}",
}
SMALL = ["config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json",
         "vocab.json", "merges.txt"]
BIG = ["model.safetensors"]
UA = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}
CTX = ssl.create_default_context()
CHUNK = 4 << 20
# 官方 sha256（取自 https://huggingface.co/api/models/Qwen/Qwen2.5-0.5B-Instruct/tree/main?recursive=true）
EXPECTED_SHA256 = {
    "model.safetensors": "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe",
}


def url_for(src: str, fname: str) -> str:
    return SRC[src].format(repo=REPO, file=fname)


def head_len(url: str) -> int:
    """取文件总大小：先 HEAD；若个别镜像 HEAD 不给 Content-Length，用 Range 0-0 的 Content-Range 解析。"""
    try:
        req = urllib.request.Request(url, method="HEAD", headers=UA)
        with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
            n = int(r.headers.get("Content-Length") or 0)
        if n > 0:
            return n
    except Exception:  # noqa: BLE001
        pass
    req = urllib.request.Request(url, headers={**UA, "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        cr = r.headers.get("Content-Range") or ""
        r.read()
    # Content-Range: bytes 0-0/988097824
    if "/" in cr:
        return int(cr.rsplit("/", 1)[1])
    raise RuntimeError(f"取不到 {url} 总大小: Content-Range={cr!r}")


def get_range(url: str, start: int, end: int, attempt: int = 3) -> bytes:
    for k in range(attempt):
        try:
            req = urllib.request.Request(url, headers={**UA, "Range": f"bytes={start}-{end}"})
            with urllib.request.urlopen(req, timeout=120, context=CTX) as r:
                data = r.read()
            if len(data) == end - start + 1:
                return data
        except Exception as exc:  # noqa: BLE001
            if k == attempt - 1:
                raise RuntimeError(f"range {start}-{end} 失败: {exc}") from exc
            time.sleep(2 * (k + 1))
    raise RuntimeError(f"range {start}-{end} 数据不完整")


def download_big(src: str, dest: Path, fname: str, workers: int) -> Path:
    url = url_for(src, fname)
    total = head_len(url)
    print(f"[head] {fname}: {total/1e6:.1f} MB @ {src}")
    final = dest / fname
    part = dest / (fname + ".part")
    if final.exists() and final.stat().st_size == total:
        print(f"[skip] {fname} 已完成")
        return final
    if part.exists() and part.stat().st_size > total:
        part.unlink()
    have = part.stat().st_size if part.exists() else 0
    if have:
        print(f"[resume] 已有 {have/1e6:.1f} MB")

    # 分块队列：从已下载长度开始，按 CHUNK 切块
    ranges = [(s, min(s + CHUNK - 1, total - 1)) for s in range(have, total, CHUNK)]
    lock = threading.Lock()
    done = {"bytes": have}
    errors: list[str] = []
    t0 = time.time()

    def worker() -> None:
        fh = open(part, "r+b" if part.exists() else "w+b")
        try:
            while True:
                with lock:
                    if not ranges or errors:
                        return
                    start, end = ranges.pop(0)
                try:
                    data = get_range(url, start, end)
                except Exception as exc:  # noqa: BLE001
                    with lock:
                        errors.append(str(exc))
                    return
                fh.seek(start)
                fh.write(data)
                with lock:
                    done["bytes"] += len(data)
        finally:
            fh.close()

    if not part.exists():
        part.touch()
    ts = [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    [t.start() for t in ts]
    last = -1
    while any(t.is_alive() for t in ts):
        time.sleep(2)
        cur = min(done["bytes"], total)
        mb = cur / 1e6
        if int(mb) != last:
            speed = (cur - have) / max(time.time() - t0, 1e-6) / 1e6
            eta = (total - cur) / 1e6 / max(speed, 1e-6)
            print(f"\r  {mb:7.1f}/{total/1e6:.1f} MB {mb*100/total:5.1f}%  {speed:4.2f} MB/s  ETA {eta/60:4.1f} min", end="", flush=True)
            last = int(mb)
    print()
    [t.join() for t in ts]
    if errors:
        raise SystemExit("下载分块失败: " + errors[0])
    if part.stat().st_size != total:
        raise SystemExit(f"大小不符 {part.stat().st_size} != {total}（可重跑续传）")
    # sha256 校验（有官方值时）：防止分块/续传造成静默损坏
    want = EXPECTED_SHA256.get(fname)
    if want:
        import hashlib

        h = hashlib.sha256()
        with open(part, "rb") as fh:
            for blk in iter(lambda: fh.read(1 << 20), b""):
                h.update(blk)
        got = h.hexdigest()
        if got != want:
            raise SystemExit(f"sha256 不符！\n  got  {got}\n  want {want}\n（删除 {part.name} 重跑将从头下载）")
        print(f"[sha256] ok {got}")
    part.replace(final)
    print(f"[ok] {fname} {total/1e6:.1f} MB")
    return final


def download_small(src: str, dest: Path, fname: str) -> None:
    final = dest / fname
    if final.exists() and final.stat().st_size > 0:
        print(f"[skip] {fname}")
        return
    url = url_for(src, fname)
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
                data = r.read()
            final.write_bytes(data)
            print(f"[ok] {fname} {len(data)} B")
            return
        except Exception as exc:  # noqa: BLE001
            if k == 2:
                print(f"[warn] {fname} 失败: {exc}")
            time.sleep(2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(DEFAULT_DEST))
    ap.add_argument("--src", default="modelscope", choices=list(SRC))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--only", default=None, help="只下某个文件")
    args = ap.parse_args(argv)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)

    if args.only:
        if args.only in BIG:
            download_big(args.src, dest, args.only, args.workers)
        else:
            download_small(args.src, dest, args.only)
    else:
        for f in SMALL:
            download_small(args.src, dest, f)
        for f in BIG:
            download_big(args.src, dest, f, args.workers)
    print("done ->", dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
