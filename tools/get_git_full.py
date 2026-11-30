# -*- coding: utf-8 -*-
"""安装“完整版” Git for Windows（PortableGit 发行版，含 bash/perl/ssh/curl/git-lfs）。

为什么不用官方安装器：Git-*-64-bit.exe 是 Inno Setup、PrivilegesRequired=admin，
当前会话未提权（非 elevated），静默安装会卡在 UAC；PortableGit 是同一套二进制
（完整 git + bash + perl + ssh + curl + GCM），解压即用、不需要管理员。

用法::

    python -m tools.get_git_full                 # 默认装到 G:\\tools\\git
    python -m tools.get_git_full --dest D:\\git  # 自定义位置
    python -m tools.get_git_full --verify        # 只校验
    python -m tools.get_git_full --add-path      # 装完把 <dest>\\cmd 写进用户 PATH
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

VER = "v2.56.1.windows.1"
NAME = "PortableGit-2.56.1-64-bit.7z.exe"
MIRROR = "https://registry.npmmirror.com/-/binary/git-for-windows/{ver}/{name}"
GH = "https://github.com/git-for-windows/git/releases/download/{ver}/{name}"
DEFAULT_DEST = Path(r"G:\tools\git")
CACHE = Path(__file__).resolve().parents[1] / ".cache_installers"
UA = {"User-Agent": "Mozilla/5.0 (ceval-setup)"}


def _head(url: str) -> tuple[int, int]:
    req = urllib.request.Request(url, method="HEAD", headers=UA)
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
        return r.status, int(r.headers.get("Content-Length") or 0)


def pick_url() -> tuple[str, int]:
    for label, tpl in (("npmmirror", MIRROR), ("github", GH)):
        url = tpl.format(ver=VER, name=NAME)
        try:
            status, size = _head(url)
            if status == 200 and size > 20_000_000:
                print(f"[src] {label}: {size/1e6:.1f} MB")
                return url, size
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {label} 不可用：{type(exc).__name__}: {str(exc)[:100]}")
    raise SystemExit("所有下载源都不可用")


def download(url: str, dest: Path, expect: int) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have == expect and expect:
        part.replace(dest)
        return dest
    headers = dict(UA)
    if have:
        headers["Range"] = f"bytes={have}-"
        print(f"[resume] {have/1e6:.1f} MB 已有，续传")
    req = urllib.request.Request(url, headers=headers)
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r, open(part, "ab" if have else "wb") as fh:
        got = have
        total = expect or got + int(r.headers.get("Content-Length") or 0)
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
            sys.stdout.write(f"\r  {got/1e6:6.1f}/{total/1e6:6.1f} MB  {got*100/total:5.1f}%")
            sys.stdout.flush()
    sys.stdout.write("\n")
    if expect and part.stat().st_size != expect:
        raise SystemExit(f"大小不符：{part.stat().st_size} != {expect}")
    part.replace(dest)
    print(f"[ok] 下载完成 {dest.name} {dest.stat().st_size/1e6:.1f} MB ({time.time()-t0:.0f}s)")
    return dest


def install(exe: Path, dest: Path) -> None:
    if dest.exists():
        print(f"[skip] 目标已存在，先清空：{dest}")
        import shutil

        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    # 7z SFX 静默解压参数：-y 全部覆盖确认，-o<dir> 输出目录
    cmd = [str(exe), "-y", f"-o{dest}"]
    print("[extract]", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=600)
    if r.returncode != 0:
        print("STDOUT:", (r.stdout or "")[-1500:])
        print("STDERR:", (r.stderr or "")[-1500:])
        raise SystemExit(f"解压失败 rc={r.returncode}")
    print("[ok] 解压完成")


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()


def verify(dest: Path) -> bool:
    git = dest / "cmd" / "git.exe"
    if not git.exists():
        print(f"[x] 缺 {git}")
        return False
    checks = {
        "git": [str(git), "--version"],
        "bash": [str(dest / "bin" / "bash.exe"), "--version"],
        "git-lfs": [str(dest / "mingw64" / "bin" / "git-lfs.exe"), "version"],
        "curl": [str(dest / "mingw64" / "bin" / "curl.exe"), "--version"],
    }
    ok_all = True
    for name, cmd in checks.items():
        if not Path(cmd[0]).exists():
            print(f"  [--] {name}: 不存在 {cmd[0]}")
            continue
        rc, out = run(cmd)
        first = out.splitlines()[0] if out else ""
        print(f"  [{'ok' if rc == 0 else 'xx'}] {name}: {first[:90]}")
        ok_all = ok_all and rc == 0
    return ok_all


def add_path(dest: Path) -> None:
    cmd_dir = str(dest / "cmd")
    ps = (
        f"$d='{cmd_dir}'; $p=[Environment]::GetEnvironmentVariable('Path','User'); "
        f"if ($p -notlike ('*'+$d+'*')) {{ "
        f"[Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $d), 'User'); "
        f"Write-Output 'PATH added' }} else {{ Write-Output 'already in PATH' }}"
    )
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, errors="replace")
    print("[path]", (r.stdout or r.stderr or "").strip())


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
        url, size = pick_url()
        CACHE.mkdir(parents=True, exist_ok=True)
        exe = download(url, CACHE / NAME, size)
        install(exe, dest)
        (dest / "_install_manifest.json").write_text(
            json.dumps({"url": url, "ver": VER, "installed_at": time.strftime("%Y-%m-%d %H:%M:%S")},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    ok = verify(dest)
    if args.add_path:
        add_path(dest)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
