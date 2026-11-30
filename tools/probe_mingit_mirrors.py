# -*- coding: utf-8 -*-
"""探测 MinGit 下载镜像可用性（只做 HEAD，不下载）。"""
from __future__ import annotations

import ssl
import urllib.request

CANDIDATES = [
    "https://registry.npmmirror.com/-/binary/git-for-windows/v2.56.1.windows.1/MinGit-2.56.1-64-bit.zip",
    "https://registry.npmmirror.com/-/binary/git-for-windows/v2.47.1.windows.1/MinGit-2.47.1-64-bit.zip",
    "https://mirrors.tuna.tsinghua.edu.cn/github-release/git-for-windows/git/v2.56.1.windows.1/MinGit-2.56.1-64-bit.zip",
    "https://mirrors.tuna.tsinghua.edu.cn/github-release/git-for-windows/git/LatestRelease/MinGit-2.56.1-64-bit.zip",
    "https://mirrors.ustc.edu.cn/github-release/git-for-windows/git/v2.56.1.windows.1/MinGit-2.56.1-64-bit.zip",
    "https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.1/MinGit-2.56.1-64-bit.zip",
]


def head(url: str) -> str:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
            return f"OK  {r.status}  {int(r.headers.get('Content-Length') or 0)/1e6:8.1f} MB  -> {r.url[:100]}"
    except Exception as exc:  # noqa: BLE001
        return f"FAIL {type(exc).__name__}: {str(exc)[:110]}"


for u in CANDIDATES:
    print(f"{head(u)}\n    {u}")
