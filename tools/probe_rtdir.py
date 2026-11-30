"""Test whether files can be written into directories created at runtime.

Motivation: pip fails with PermissionError when creating its temp dir under
ceval/.tmp and writing a metadata file inside it, while direct writes into
already-existing dirs succeed. This locates the exact boundary.
"""
import os
import subprocess
import tempfile

WS = r"C:\Users\CHP\Documents\deepseek-harness\default-workspace"
CEVAL = os.path.join(WS, "ceval")


def icacls(path):
    try:
        out = subprocess.run(["icacls", path], capture_output=True, text=True, timeout=30)
        return out.stdout.strip()
    except Exception as e:
        return f"ERR {e}"


def test(name, base):
    print(f"\n### {name}: {base}")
    if not os.path.isdir(base):
        print("  base missing")
        return
    for mode in ("os.makedirs", "tempfile.mkdtemp"):
        if mode == "os.makedirs":
            d = os.path.join(base, "rt_test_mkdir")
            try:
                os.makedirs(d, exist_ok=True)
                created = True
            except Exception as e:
                print(f"  {mode}: CREATE FAIL {type(e).__name__}: {e}")
                continue
        else:
            try:
                d = tempfile.mkdtemp(dir=base, prefix="rt_test_tmp")
                created = True
            except Exception as e:
                print(f"  {mode}: CREATE FAIL {type(e).__name__}: {e}")
                continue
        f = os.path.join(d, "a.txt")
        try:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("hello")
            print(f"  {mode}: dir={d}  WRITE-INSIDE OK")
        except Exception as e:
            print(f"  {mode}: dir={d}  WRITE-INSIDE FAIL {type(e).__name__}: {e}")
        print("    icacls:", icacls(d).replace("\n", " | ")[:400])
        # cleanup attempt (informational)
        try:
            if os.path.exists(f):
                os.unlink(f)
            os.rmdir(d)
            print("    cleanup OK")
        except Exception as e:
            print(f"    cleanup FAIL {type(e).__name__}: {str(e)[:100]}")


test("workspace root", WS)
test("ceval root", CEVAL)
test("ceval/.tmp", os.path.join(CEVAL, ".tmp"))
print("\n### icacls of workspace root")
print(icacls(WS))
print("\n### icacls of ceval/.tmp")
print(icacls(os.path.join(CEVAL, ".tmp")))
