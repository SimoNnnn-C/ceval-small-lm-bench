"""预检：确认要装的 wheel 与要下的模型文件都能真实取到（只发 HEAD/JSON 请求，不下载）。

在 ceval/ 下运行::

    python -m tools.probe_download_urls
"""
from __future__ import annotations

import json
import ssl
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.install_env import PINNED, PYLIB, PYPI, UA, _pick_wheel  # noqa: E402
from tools.fetch_model import BASES, FILES  # noqa: E402

REPO = "Qwen/Qwen2.5-0.5B-Instruct"


def _size(url: str) -> int | None:
    req = urllib.request.Request(url, headers=UA, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception as e:  # noqa: BLE001
        print(f"      HEAD 失败: {e}")
        return None


def main() -> None:
    print(f"python {sys.version.split()[0]}  pylib={PYLIB}\n")
    print("[1] PyPI wheel 可用性")
    total = 0
    bad = []
    for pkg, ver in PINNED:
        url = f"{PYPI}/{pkg}/{ver}/json"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                info = json.loads(r.read().decode("utf-8"))
            whl = _pick_wheel(info["urls"])
            if whl is None:
                bad.append(f"{pkg}=={ver} 无匹配 wheel")
                print(f"  MISS {pkg}=={ver}")
                continue
            total += whl["size"]
            print(f"  OK   {pkg:20}=={ver:10} {whl['filename']}  {whl['size'] / 1e6:.2f} MB")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{pkg}=={ver}: {e}")
            print(f"  FAIL {pkg}=={ver}: {e}")
    print(f"  wheel 合计 {total / 1e6:.1f} MB")

    print(f"\n[2] 模型文件（{REPO}，hf 与 hf-mirror 各查一次）")
    for mirror in ("hf", "hf-mirror"):
        print(f"  mirror={mirror}")
        mtotal = 0
        for fn in FILES:
            url = BASES[mirror].format(repo=REPO, file=fn)
            size = _size(url)
            if size:
                mtotal += size
                print(f"    OK   {fn:24} {size / 1e6:8.2f} MB")
            else:
                print(f"    FAIL {fn}")
        print(f"    合计 {mtotal / 1e6:.1f} MB")

    print("\n结论：" + ("全部可取 ✅" if not bad else f"有 {len(bad)} 项问题 ❌ {bad}"))


if __name__ == "__main__":
    main()
