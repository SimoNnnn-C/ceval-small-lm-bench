"""模型下载（urllib + 断点续传，不用 huggingface_hub / curl）。

默认下 Qwen2.5-0.5B-Instruct（约 1.0 GB）到 ceval/models/Qwen2.5-0.5B-Instruct。

用法::

    python -m tools.fetch_model                       # 默认 0.5B
    python -m tools.fetch_model --repo Qwen/Qwen2.5-1.5B-Instruct
    python -m tools.fetch_model --mirror hf-mirror    # 国内镜像（较慢但稳定）
"""
from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) python-urllib"}
BASES = {
    "hf": "https://huggingface.co/{repo}/resolve/main/{file}",
    "hf-mirror": "https://hf-mirror.com/{repo}/resolve/main/{file}",
    "modelscope": "https://modelscope.cn/models/{repo}/resolve/master/{file}",
}

FILES = [
    "config.json",
    "generation_config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
    "merges.txt",
]


def _size_of(url: str) -> int | None:
    req = urllib.request.Request(url, headers=UA, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:  # noqa: BLE001
        return None


def download(url: str, dest: Path) -> int:
    """续传下载，返回最终字节数。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    headers = dict(UA)
    if have:
        headers["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as resp:
        total = int(resp.headers.get("Content-Length") or 0) + have
        mode = "ab" if (have and resp.status == 206) else "wb"
        if mode == "wb":
            have = 0
        t0 = time.time()
        last = 0.0
        with open(part, mode) as f:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                have += len(chunk)
                now = time.time()
                if now - last >= 2:
                    last = now
                    sp = have / max(1e-6, now - t0) / 1e6
                    pct = f"{have / total:.1%}" if total else "?"
                    print(f"\r    {pct}  {have / 1e6:.1f} MB  {sp:.1f} MB/s", end="", flush=True)
    if not part.exists():
        raise IOError("下载失败：无 .part 文件")
    part.replace(dest)
    print(f"\r    done {dest.stat().st_size / 1e6:.1f} MB{' ' * 20}")
    return dest.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--dest", default=None)
    ap.add_argument("--mirror", default="hf", choices=list(BASES))
    ap.add_argument("--files", default=None, help="逗号分隔，默认全套")
    args = ap.parse_args()

    dest_dir = Path(args.dest) if args.dest else MODELS / args.repo.split("/")[-1]
    files = args.files.split(",") if args.files else FILES
    print(f"repo   : {args.repo}")
    print(f"target : {dest_dir}")
    print(f"mirror : {args.mirror}")

    manifest = {}
    t0 = time.time()
    for fn in files:
        url = BASES[args.mirror].format(repo=args.repo, file=fn)
        dest = dest_dir / fn
        expected = _size_of(url)
        if dest.exists() and expected and dest.stat().st_size == expected:
            print(f"  = {fn} 已存在且大小一致")
            manifest[fn] = expected
            continue
        print(f"  ↓ {fn}" + (f"  ({expected / 1e6:.1f} MB)" if expected else ""))
        got = download(url, dest)
        if expected and got != expected:
            raise SystemExit(f"大小不符: {fn} {got} != {expected}")
        manifest[fn] = got

    (dest_dir / "_manifest.json").write_text(
        json.dumps({"repo": args.repo, "mirror": args.mirror, "files": manifest}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\n完成，用时 {time.time() - t0:.0f}s → {dest_dir}")
    print("下一步: python -m src.runner --exp E00 --engine hf --limit 10")


if __name__ == "__main__":
    sys.exit(main())
