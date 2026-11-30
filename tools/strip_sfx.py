# -*- coding: utf-8 -*-
"""从 PortableGit 的 7z-SFX 里剥离出纯 7z 负载（SFX 自身解压 rc=1，改用 Windows 自带 tar/libarchive 解）。

7z SFX 结构 = 解压器 stub + 标准 7z 归档（签名 37 7A BC AF 27 1C）。
"""
from __future__ import annotations

import sys
from pathlib import Path

SIG = b"7z\xbc\xaf\x27\x1c"


def main() -> int:
    exe = Path(r"C:\Users\CHP\Documents\deepseek-harness\default-workspace\ceval\.cache_installers\PortableGit-2.56.1-64-bit.7z.exe")
    out = exe.with_suffix(".payload.7z")
    data = exe.read_bytes()
    idx = data.find(SIG)
    if idx < 0:
        print("找不到 7z 签名")
        return 1
    print(f"SFX stub = {idx} 字节，7z 负载 = {(len(data)-idx)/1e6:.1f} MB")
    out.write_bytes(data[idx:])
    print("写出:", out, out.stat().st_size, "字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
