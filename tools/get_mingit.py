# -*- coding: utf-8 -*-
"""下载 MinGit（Git for Windows 便携版）并解压到 tools\\mingit。

背景：本机 winget/AppInstaller 不可用、系统未装 Git、pip/venv 被 0o700 mkdtemp 坑卡住，
所以用 urllib 直接下官方 release 的 MinGit zip，再用 zipfile 解压——这条路已验证可用。

用法：
    python -m tools.get_mingit                # 下载+解压，已存在则跳过
    python -m tools.get_mingit --force        # 强制重下
    python -m tools.get_mingit --verify       # 只校验现有安装
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]          # ceval/
WS = HERE.parents[0].parent if False else HERE.parent  # 工作区根
DEST = Path(r"C:\Users\CHP\Documents\deepseek-harness\default-workspace\tools\mingit")
CACHE = HERE / ".wheel_cache"
API = "https://api.github.com/repos/git-for-windows/git/releases/latest"
PICK_SUFFIX = "-64-bit.zip"
# 本机 github.com 的 release 下载会 SSL 校验证书失败（"unable to get issuer certificate"，
# 疑似中间人/缺中间证书），但 npmmirror 的 binaries 镜像可用（实测 200 / 39.8 MB）。
MIRROR = "https://registry.npmmirror.com/-/binary/git-for-windows/{ver}/{name}"
PINNED_VER = "v2.56.1.windows.1"
PINNED_NAME = "MinGit-2.56.1-64-bit.zip"


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


def _get(url: str, headers: dict | None = None, timeout: int = 60) -> bytes:
    h = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return r.read()


def find_asset() -> tuple[str, str, int]:
    """返回 (name, url, size)；优先 npmmirror，失败再试 GitHub API/固定版本。"""
    url = MIRROR.format(ver=PINNED_VER, name=PINNED_NAME)
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=40, context=_ctx()) as r:
            size = int(r.headers.get("Content-Length") or 0)
        if r.status == 200 and size > 10_000_000:
            print(f"[mirror] npmmirror: {PINNED_NAME} {size/1e6:.1f} MB")
            return PINNED_NAME, url, size
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] npmmirror 不可用（{type(exc).__name__}: {exc}）")
    try:
        data = json.loads(_get(API, {"Accept": "application/vnd.github+json"}).decode("utf-8"))
        for a in data.get("assets", []):
            n = a["name"]
            if n.startswith("MinGit-") and n.endswith(PICK_SUFFIX) and "BusyBox" not in n:
                return n, a["browser_download_url"], int(a["size"])
        raise RuntimeError("api 返回里没有匹配的 MinGit 资产")
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] GitHub API 不可用（{type(exc).__name__}: {exc}），改用固定版本 URL")
        return PINNED_NAME, f"https://github.com/git-for-windows/git/releases/download/{PINNED_VER}/{PINNED_NAME}", 0


def download(url: str, dest: Path, expect: int = 0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    pos = part.stat().st_size if part.exists() else 0
    if expect and pos == expect:
        if dest.exists():
            dest.unlink()
        part.rename(dest)
        print(f"[ok] 已有完整缓存 {dest.name} ({pos/1e6:.1f} MB)")
        return dest
    headers = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}
    if pos:
        headers["Range"] = f"bytes={pos}-"
        print(f"[resume] 从 {pos/1e6:.1f} MB 续传")
    req = urllib.request.Request(url, headers=headers)
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120, context=_ctx()) as r, open(part, "ab") as fh:
        total = expect or int(r.headers.get("Content-Length") or 0) + pos
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            pos += len(chunk)
            if total:
                pct = pos * 100 / total
                sys.stdout.write(f"\r  {pos/1e6:7.1f}/{total/1e6:.1f} MB  {pct:5.1f}%")
                sys.stdout.flush()
    sys.stdout.write("\n")
    if expect and part.stat().st_size != expect:
        raise RuntimeError(f"大小不符：got {part.stat().st_size} expect {expect}")
    if dest.exists():
        dest.unlink()
    part.rename(dest)
    print(f"[ok] 下载完成 {dest.name} {dest.stat().st_size/1e6:.1f} MB ({time.time()-t0:.1f}s)")
    return dest


def verify(dest: Path = DEST) -> bool:
    exe = dest / "cmd" / "git.exe"
    if not exe.exists():
        print(f"[x] 未找到 {exe}")
        return False
    out = subprocess.run([str(exe), "--version"], capture_output=True, text=True, errors="replace")
    print("[ok]", (out.stdout or out.stderr).strip())
    # 顺带把 mingw64/bin 里的常用工具列一下
    for extra in ["usr/bin/bash.exe", "usr/bin/curl.exe", "mingw64/bin/git-remote-https.exe"]:
        p = dest / extra
        print(("  [ok] " if p.exists() else "  [--] ") + extra)
    return out.returncode == 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)

    if args.verify:
        return 0 if verify() else 1
    if (DEST / "cmd" / "git.exe").exists() and not args.force:
        print(f"[skip] 已安装：{DEST}")
        return 0 if verify() else 1

    name, url, size = find_asset()
    print(f"asset: {name}  size: {size/1e6:.1f} MB" if size else f"asset: {name}")
    CACHE.mkdir(parents=True, exist_ok=True)
    zp = download(url, CACHE / name, size)

    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp) as zf:
        zf.extractall(DEST)
    print(f"[ok] 解压到 {DEST}（{sum(1 for _ in DEST.rglob('*'))} 个条目）")

    marker = DEST / "_manifest.json"
    marker.write_text(
        json.dumps({"asset": name, "url": url, "size": zp.stat().st_size,
                    "installed_at": time.strftime("%Y-%m-%d %H:%M:%S")},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0 if verify() else 1


if __name__ == "__main__":
    raise SystemExit(main())
