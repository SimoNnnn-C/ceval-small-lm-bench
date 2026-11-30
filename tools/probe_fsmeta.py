"""Probe: which filesystem metadata operations does the sandbox allow?

Distinguishes 'write a new file' from 'chmod / rmtree the same file', because pip and
venv's ensurepip rely on the latter. Prints a verdict per directory.
"""
import os
import shutil
import tempfile

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ceval/
CANDIDATES = [
    ("workspace .tmp", os.path.join(WS, ".tmp")),
    ("workspace .tmp2", os.path.join(WS, ".tmp2")),
    ("system temp", tempfile.gettempdir()),
    ("dot cache", os.path.join(os.path.expanduser("~"), ".cache")),
]


def probe(name, base):
    print(f"\n=== {name}: {base}")
    try:
        os.makedirs(base, exist_ok=True)
    except Exception as e:
        print(f"  makedirs FAIL {type(e).__name__}: {e}")
        return
    results = {}
    # 1. mkdtemp
    try:
        d = tempfile.mkdtemp(dir=base)
        results["mkdtemp"] = f"OK {d}"
    except Exception as e:
        results["mkdtemp"] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
        print(f"  {results}")
        return
    # 2. write file
    f = os.path.join(d, "x.txt")
    try:
        with open(f, "w") as fh:
            fh.write("hi")
        results["write"] = "OK"
    except Exception as e:
        results["write"] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
    # 3. chmod
    try:
        os.chmod(f, 0o700)
        results["chmod"] = "OK"
    except Exception as e:
        results["chmod"] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
    # 4. unlink file
    try:
        os.unlink(f)
        results["unlink"] = "OK"
    except Exception as e:
        results["unlink"] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
    # 5. rmdir
    try:
        os.rmdir(d)
        results["rmdir"] = "OK"
    except Exception as e:
        results["rmdir"] = f"FAIL {type(e).__name__}: {str(e)[:80]}"
    for k, v in results.items():
        print(f"  {k:8s} {v}")
    # 6. shutil.rmtree of a fresh tree
    d2 = tempfile.mkdtemp(dir=base)
    try:
        os.makedirs(os.path.join(d2, "sub"))
        open(os.path.join(d2, "sub", "a.txt"), "w").write("x")
        shutil.rmtree(d2)
        print("  rmtree   OK")
    except Exception as e:
        print(f"  rmtree   FAIL {type(e).__name__}: {str(e)[:100]}")


for name, base in CANDIDATES:
    probe(name, base)

print("\n=== existing dirs that pip/venv would need")
for p in [
    os.path.join(os.path.expanduser("~"), "AppData", "Local", "Temp"),
    os.path.join(os.path.expanduser("~"), "AppData", "Local", "pip", "cache"),
]:
    print(f"  {p}: exists={os.path.isdir(p)}")
