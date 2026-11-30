"""Determine why tempfile.mkdtemp dirs are unusable and whether zipfile extraction works.

Hypothesis: mode 0o700 on os.mkdir produces a dir the sandbox token cannot write into.
If so, pip (which uses mkdtemp) can never work here, and the fallback is manual wheel
extraction with zipfile (which creates parents via makedirs default mode).
"""
import os
import shutil
import tempfile
import urllib.request
import zipfile

CEVAL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(name, fn):
    try:
        r = fn()
        print(f"{name:34s} OK   {r if r is not None else ''}")
    except Exception as e:
        print(f"{name:34s} FAIL {type(e).__name__}: {str(e)[:110]}")


def mk_and_write(mode):
    def _():
        base = os.path.join(CEVAL, "fs_probe")
        os.makedirs(base, exist_ok=True)
        d = os.path.join(base, f"d_{mode}")
        os.mkdir(d) if mode is None else os.mkdir(d, mode)
        f = os.path.join(d, "a.txt")
        open(f, "w").write("x")
        return f"dir={d} wrote=OK"
    return _


base = os.path.join(CEVAL, "fs_probe")
os.makedirs(base, exist_ok=True)
print("base", base)
for mode in (None, 0o777, 0o700, 0o755, 0o600):
    run(f"os.mkdir mode={mode!r}", mk_and_write(mode))

# nested makedirs + write several files (wheel-like)
def nested():
    d = os.path.join(base, "nested", "pkg", "sub")
    os.makedirs(d, exist_ok=True)
    for i in range(50):
        open(os.path.join(d, f"f{i}.txt"), "w").write("x" * 100)
    return "10 files ok"

run("makedirs nested + 50 files", nested)

# zipfile extraction into a new tree
def zip_test():
    src = os.path.join(base, "t.zip")
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("pkg/__init__.py", "VALUE = 1\n")
        z.writestr("pkg/mod.py", "X = 42\n")
        z.writestr("pkg/data.bin", b"\x00" * 1000)
    out = os.path.join(base, "extracted")
    with zipfile.ZipFile(src) as z:
        z.extractall(out)
    import sys
    sys.path.insert(0, out)
    import pkg.mod
    return f"extracted {os.listdir(out)} import X={pkg.mod.X}"

run("zipfile.extractall + import", zip_test)

# real wheel: safetensors
def wheel_test():
    url = "https://pypi.org/pypi/safetensors/json"
    data = urllib_request_json(url)
    whl = None
    for f in data["urls"]:
        if f["filename"].endswith("win_amd64.whl") or f["filename"].endswith("py3-none-any.whl"):
            whl = f
            break
    assert whl, "no wheel"
    dest = os.path.join(base, "wheel_dl")
    os.makedirs(dest, exist_ok=True)
    p = os.path.join(dest, whl["filename"])
    urllib.request.urlretrieve(whl["url"], p)
    out = os.path.join(base, "pylib")
    with zipfile.ZipFile(p) as z:
        z.extractall(out)
    import sys
    sys.path.insert(0, out)
    import safetensors
    return f"size={os.path.getsize(p)/1e6:.2f}MB version={safetensors.__version__}"

def urllib_request_json(url):
    import json
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "probe"}), timeout=30).read())

run("real wheel download+extract", wheel_test)
