"""依赖安装（本机专用绕过方案：不用 pip，直接下 wheel 解压到 ceval/pylib）。

背景：本机 `tempfile.mkdtemp()` / `os.mkdir(mode=0o700)` 建出的目录不可写，
导致 pip / venv(ensurepip) 全部失败。`urllib` + `zipfile.extractall` + 普通 `open()` 正常。

用法::

    python -m tools.install_env            # 安装到 ceval/pylib
    python -m tools.install_env --check    # 只检查缺哪些
"""
from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYLIB = ROOT / "pylib"
CACHE = ROOT / ".wheel_cache"
MARK = PYLIB / ".installed.json"

PYPI = "https://pypi.org/pypi"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) python-urllib"}

# 版本在 2026-11 已验证可用（torch 2.5.1 / py3.12 / win_amd64）。
# 只装推理必需：transformers + 其依赖（tokenizers/safetensors/huggingface_hub/requests 等）。
PINNED = [
    ("filelock", "3.16.1"),
    ("packaging", "24.2"),
    ("pyyaml", "6.0.2"),
    ("typing-extensions", "4.12.2"),
    ("fsspec", "2024.10.0"),
    ("regex", "2024.11.6"),
    ("charset-normalizer", "3.4.0"),
    ("idna", "3.10"),
    ("urllib3", "2.2.3"),
    ("certifi", "2024.8.30"),
    ("requests", "2.32.3"),
    ("tqdm", "4.67.1"),
    ("safetensors", "0.4.5"),
    ("tokenizers", "0.20.3"),
    ("huggingface-hub", "0.26.2"),
    ("transformers", "4.46.3"),
]

# 本机 anaconda 已自带、版本 OK，不再重复装
SKIP = {"numpy": "1.26.4", "torch": "2.5.1", "pyarrow": "16.1.0", "pandas": "2.2.2"}


def _ver_tuple(v: str) -> tuple:
    parts = []
    for p in v.replace("-", ".").split("."):
        parts.append(int(p) if p.isdigit() else 0)
    return tuple(parts[:3])


def _pick_wheel(files: list[dict]) -> dict | None:
    """在 PyPI 文件列表里挑 cp312/abi3/win_amd64 或 py3-none-any 的 wheel。"""
    cands = [f for f in files if f["filename"].endswith(".whl") and not f["filename"].endswith(".whl.asc")]
    if not cands:
        return None
    py_major = sys.version_info.major
    py_minor = sys.version_info.minor
    tag = f"cp{py_major}{py_minor}"

    def score(fn: str) -> int:
        n = fn.lower()
        if n.endswith("-none-any.whl") and f"py{py_major}" in n:
            return 100
        if "abi3" in n and "win_amd64" in n:
            return 90
        if tag in n and "win_amd64" in n:
            return 80
        if "win_amd64" in n:
            return 10
        return 0

    cands.sort(key=lambda f: score(f["filename"]), reverse=True)
    best = cands[0]
    return best if score(best["filename"]) > 0 else None


def _download(url: str, dest: Path, retries: int = 3) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                with open(part, "wb") as f:
                    read = 0
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        read += len(chunk)
                if total and read != total:
                    raise IOError(f"size mismatch {read}/{total}")
            part.replace(dest)
            return
        except Exception as e:  # noqa: BLE001
            print(f"    ! 第 {attempt} 次失败: {e}")
            if attempt == retries:
                raise
            time.sleep(2 * attempt)


def _installed_version(pkg: str) -> str | None:
    if MARK.exists():
        try:
            return json.loads(MARK.read_text(encoding="utf-8")).get(pkg)
        except Exception:
            return None
    return None


def install(pkg: str, ver: str) -> str:
    meta_url = f"{PYPI}/{pkg}/{ver}/json"
    req = urllib.request.Request(meta_url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        info = json.loads(r.read().decode("utf-8"))
    wheel = _pick_wheel(info["urls"])
    if wheel is None:
        raise RuntimeError(f"{pkg}=={ver} 没有可用 wheel")
    fn = wheel["filename"]
    dest = CACHE / fn
    if not dest.exists():
        print(f"  ↓ {pkg}=={ver}  {fn}  ({wheel['size'] / 1e6:.1f} MB)")
        _download(wheel["url"], dest)
    else:
        print(f"  = {pkg}=={ver}  (缓存命中)")
    PYLIB.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest) as zf:
        zf.extractall(PYLIB)
    return ver


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    todo = []
    for pkg, ver in PINNED:
        have = _installed_version(pkg)
        if have == ver:
            continue
        # 允许"已装版本 >= pin"通过（避免无谓重复）
        if have and _ver_tuple(have) >= _ver_tuple(ver):
            continue
        todo.append((pkg, ver))

    print(f"lib 目录: {PYLIB}")
    print(f"需安装 {len(todo)} 个: " + ", ".join(f"{p}=={v}" for p, v in todo) if todo else "全部已就绪")
    if args.check or not todo:
        return

    MARK.parent.mkdir(parents=True, exist_ok=True)
    record = {}
    if MARK.exists():
        try:
            record = json.loads(MARK.read_text(encoding="utf-8"))
        except Exception:
            record = {}
    # 先装底层依赖，再装 transformers（顺序只影响可读性，不影响结果）
    for pkg, ver in todo:
        got = install(pkg, ver)
        record[pkg] = got
        MARK.write_text(json.dumps(record, indent=2), encoding="utf-8")

    sys.path.insert(0, str(PYLIB))
    print("\n验证导入：")
    ok = True
    for mod in ["safetensors", "tokenizers", "huggingface_hub", "transformers"]:
        try:
            m = __import__(mod)
            print(f"  OK  {mod} {getattr(m, '__version__', '?')}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"  FAIL {mod}: {e}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
