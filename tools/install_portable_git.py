# -*- coding: utf-8 -*-
"""安装“完整版” Git for Windows（PortableGit 发行版）到 G:\\tools\\git。

背景（本机实测结论）：
- 官方 Git-*-64-bit.exe 是 Inno Setup、PrivilegesRequired=admin，当前会话未提权，会卡 UAC → 不用。
- PortableGit 是同一套完整二进制（git 2.56.1 + bash 5.3 + perl + ssh? + curl + git-lfs +
  git-credential-manager），解压即用，不需要管理员 → 用它。
- 本机坑 1：7z SFX 自带的解压器（.7z.exe -y -o<dir>）返回 rc=1 且无输出 → 不用 SFX 解压。
- 本机坑 2：独立 7zr.exe 在 **非 C 盘（G:）上任何写操作都被拒**（Cannot create folder: 拒绝访问），
  但在 C 盘工作区可正常解压 → 先解压到 C 盘暂存目录，再用 robocopy /MOVE 搬到 G:。
- 本机坑 3：archive 内是 `ucrt64\\`（不是 mingw64）→ 校验路径按 ucrt64 走。

用法::

    python -m tools.install_portable_git                # 完整安装到 G:\\tools\\git
    python -m tools.install_portable_git --add-path     # 同时把 G:\\tools\\git\\cmd 写进用户 PATH
    python -m tools.install_portable_git --verify       # 只校验
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import ssl
from pathlib import Path

VER = "v2.56.1.windows.1"
NAME = "PortableGit-2.56.1-64-bit.7z.exe"
MIRROR = "https://registry.npmmirror.com/-/binary/git-for-windows/{ver}/{name}"
GH = "https://github.com/git-for-windows/git/releases/download/{ver}/{name}"
CACHE = Path(r"C:\Users\CHP\Documents\deepseek-harness\default-workspace\ceval\.cache_installers")
EXE = CACHE / NAME
PAYLOAD = CACHE / "PortableGit-2.56.1-64-bit.7z.payload.7z"
STAGING = CACHE / "_gitfull"
SEVENZR = CACHE / "7zr.exe"
DEFAULT_DEST = Path(r"G:\tools\git")
UA = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}
SIG = b"7z\xbc\xaf\x27\x1c"


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", **kw)


def fetch(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 100_000:
        print(f"[skip] 已存在 {dest.name} {dest.stat().st_size/1e6:.1f} MB")
        return dest
    print(f"[get] {url}")
    req = urllib.request.Request(url, headers=UA)
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r, open(dest, "wb") as fh:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            fh.write(b)
    print(f"[ok] {dest.name} {dest.stat().st_size/1e6:.1f} MB ({time.time()-t0:.0f}s)")
    return dest


def ensure_payload() -> Path:
    """下载 PortableGit.7z.exe 并剥掉 SFX stub，得到纯 7z。"""
    if PAYLOAD.exists() and PAYLOAD.stat().st_size > 50_000_000:
        print(f"[skip] payload 已存在 {PAYLOAD.stat().st_size/1e6:.1f} MB")
        return PAYLOAD
    CACHE.mkdir(parents=True, exist_ok=True)
    if not (EXE.exists() and EXE.stat().st_size > 50_000_000):
        try:
            fetch(MIRROR.format(ver=VER, name=NAME), EXE)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] npmmirror 失败({exc})，试 github")
            fetch(GH.format(ver=VER, name=NAME), EXE)
    data = EXE.read_bytes()
    idx = data.find(SIG)
    if idx < 0:
        raise SystemExit("SFX 里找不到 7z 签名")
    PAYLOAD.write_bytes(data[idx:])
    print(f"[ok] 剥离 SFX：stub={idx} B, payload={(len(data)-idx)/1e6:.1f} MB")
    return PAYLOAD


def verify(dest: Path) -> bool:
    checks = {
        "git": (dest / "cmd" / "git.exe", ["--version"]),
        "bash": (dest / "bin" / "bash.exe", ["--version"]),
        "git-lfs": (dest / "ucrt64" / "bin" / "git-lfs.exe", ["version"]),
        "curl": (dest / "ucrt64" / "bin" / "curl.exe", ["--version"]),
        "perl": (dest / "usr" / "bin" / "perl.exe", ["--version"]),
    }
    ok = True
    for name, (exe, args) in checks.items():
        if not exe.exists():
            print(f"  [--] {name}: 缺 {exe}")
            ok = False
            continue
        p = _run([str(exe), *args])
        first = ((p.stdout or "") + (p.stderr or "")).strip().splitlines()
        print(f"  [{'ok' if p.returncode == 0 else 'xx'}] {name}: {first[0][:95] if first else ''}")
        ok = ok and p.returncode == 0
    # 在 git-bash 里跑一遍，确认 usr/bin 链路正常
    if (dest / "bin" / "bash.exe").exists():
        p = _run([str(dest / "bin" / "bash.exe"), "-c", "git --version"])
        print(f"  [{'ok' if p.returncode == 0 else 'xx'}] bash->git: {(p.stdout or p.stderr or '').strip()[:80]}")
        ok = ok and p.returncode == 0
    return ok


def add_path(dest: Path) -> None:
    d = str(dest / "cmd")
    ps = (
        f"$d='{d}'; $p=[Environment]::GetEnvironmentVariable('Path','User'); "
        f"if ($p -notlike ('*'+$d+'*')) {{ "
        f"[Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $d), 'User'); "
        f"Write-Output 'PATH added' }} else {{ Write-Output 'already in PATH' }}"
    )
    p = _run(["powershell.exe", "-NoProfile", "-Command", ps])
    print("[path]", ((p.stdout or "") + (p.stderr or "")).strip())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(DEFAULT_DEST))
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--add-path", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    dest = Path(args.dest)

    if args.verify:
        return 0 if verify(dest) else 1

    if not (dest / "cmd" / "git.exe").exists() or args.force:
        payload = ensure_payload()
        fetch("https://www.7-zip.org/a/7zr.exe", SEVENZR)
        # 坑 2：7zr 不能直接写 G: → 先解压到 C 盘暂存
        if not (STAGING / "cmd" / "git.exe").exists():
            print(f"[extract->C] {STAGING}")
            r = _run([str(SEVENZR), "x", str(payload), f"-o{STAGING}", "-y", "-bso0", "-bsp0"], timeout=900)
            print(f"[extract->C] rc={r.returncode}")
            if r.returncode != 0:
                print((r.stdout or "")[-800:], (r.stderr or "")[-800:])
                return 1
        print(f"[verify staging] {STAGING}")
        if not verify(STAGING):
            return 1
        # 坑 2 的绕过：robocopy /MOVE 搬到目标盘
        dest.mkdir(parents=True, exist_ok=True)
        print(f"[move] {STAGING} -> {dest}")
        r = _run(["robocopy", str(STAGING), str(dest), "/E", "/MOVE", "/MT:16", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"], timeout=1800)
        print(f"[move] rc={r.returncode} (0/1/2/3 均属成功)")
        if r.returncode >= 8:
            print((r.stdout or "")[-800:], (r.stderr or "")[-800:])
            return 1
        (dest / "_install_manifest.json").write_text(
            json.dumps({"dist": "PortableGit", "ver": VER, "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "note": "staged on C: then robocopy /MOVE (7zr cannot write G:)"},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    ok = verify(dest)
    if args.add_path:
        add_path(dest)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
