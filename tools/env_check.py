# -*- coding: utf-8 -*-
"""环境体检（快速版）：硬件/依赖/Git/模型/数据/代码完整性。只读检查，不加载权重。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYLIB = ROOT / "pylib"
MODEL = Path(r"G:\ceval-models\Qwen2.5-0.5B-Instruct")
GIT = Path(r"G:\tools\git\cmd\git.exe")

print("== 1. Python ==")
print(f"  {sys.version.split()[0]}  exe={sys.executable}")

print("== 2. 依赖 (pylib) ==")
sys.path.insert(0, str(PYLIB))
for mod in ["torch", "transformers", "tokenizers", "safetensors", "numpy", "pandas", "pyarrow", "psutil"]:
    try:
        m = __import__(mod)
        print(f"  {mod:14s} {getattr(m, '__version__', '?')}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {mod:14s} MISSING ({type(exc).__name__})")

import psutil  # noqa: E402
import torch  # noqa: E402

print("== 3. 内存 / CPU ==")
vm = psutil.virtual_memory()
print(f"  RAM total {vm.total/2**30:.2f} GB, available {vm.available/2**30:.2f} GB ({vm.percent}% used)")
print(f"  CPU cores {psutil.cpu_count(logical=True)} logical, torch threads {torch.get_num_threads()}")

print("== 4. GPU ==")
print(f"  torch.cuda.is_available = {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"  device = {torch.cuda.get_device_name(0)}  capability={torch.cuda.get_device_capability(0)}")
    free, total = torch.cuda.mem_get_info()
    print(f"  VRAM free {free/2**30:.2f} / total {total/2**30:.2f} GB")
else:
    print("  (CPU 模式；独立显卡仍未启用)")

print("== 5. Git ==")
for exe in (GIT, shutil.which("git")):
    if exe and Path(exe).exists():
        try:
            out = subprocess.run([str(exe), "--version"], capture_output=True, encoding="utf-8", errors="replace", timeout=20)
            print(f"  {exe} -> {out.stdout.strip() or out.stderr.strip()}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {exe} -> FAIL {exc}")
    else:
        print(f"  {exe} -> NOT FOUND")
if GIT.exists():
    out = subprocess.run([str(GIT), "-C", str(ROOT), "status", "--short"], capture_output=True, encoding="utf-8", errors="replace")
    dirty = [x for x in out.stdout.splitlines() if x.strip()]
    log = subprocess.run([str(GIT), "-C", str(ROOT), "log", "--oneline"], capture_output=True, encoding="utf-8", errors="replace")
    print(f"  仓库: {len(log.stdout.splitlines())} commits, 工作区{'脏: ' + str(dirty) if dirty else '干净'}")

print("== 6. 模型 ==")
if MODEL.exists():
    files = {p.name: p.stat().st_size for p in MODEL.iterdir() if p.is_file()}
    need = {"config.json", "generation_config.json", "model.safetensors", "tokenizer.json",
            "tokenizer_config.json", "vocab.json", "merges.txt"}
    print(f"  {MODEL}  ({len(files)} files, {sum(files.values())/2**20:.0f} MiB)")
    print(f"  缺失: {sorted(need - set(files)) or '无'}")
    print(f"  safetensors: {files.get('model.safetensors', 0):,} B ({'OK' if files.get('model.safetensors') == 988097824 else '大小不符'})")
else:
    print(f"  {MODEL} NOT FOUND")

print("== 7. 数据与子集 ==")
for rel in ["data/normalized/dev.jsonl", "data/normalized/val.jsonl", "data/normalized/test.jsonl",
            "data/subset_200.jsonl", "data/subset_200_meta.json"]:
    p = ROOT / rel
    if p.exists():
        n = len(p.read_text(encoding="utf-8").splitlines())
        print(f"  {rel:32s} {n:5d} 行")
    else:
        print(f"  {rel:32s} MISSING")
sub = ROOT / "data/subset_200.jsonl"
if sub.exists():
    rows = [json.loads(x) for x in sub.read_text(encoding="utf-8").splitlines()]
    subjects = {}
    for r in rows:
        subjects[r["subject"]] = subjects.get(r["subject"], 0) + 1
    print(f"  子集 {len(rows)} 题 / {len(subjects)} 科: " + ", ".join(f"{k}={v}" for k, v in subjects.items()))
    print(f"  来自 test 补题: {sum(1 for r in rows if r.get('source_split') == 'test')} 题")

print("== 8. 磁盘 ==")
for drive in ["C", "D", "G"]:
    try:
        u = shutil.disk_usage(f"{drive}:\\")
        print(f"  {drive}: free {u.free/2**30:.1f} GB / total {u.total/2**30:.1f} GB")
    except Exception as exc:  # noqa: BLE001
        print(f"  {drive}: ? {exc}")

print("== 9. 运行器自检 ==")
for rel in ["src/parser.py", "src/prompts.py", "src/subset.py", "src/metrics.py", "src/runner.py",
            "tools/install_env.py", "tools/fetch_model_fast.py", "tools/install_portable_git.py"]:
    p = ROOT / rel
    print(f"  {rel:34s} {'OK' if p.exists() else 'MISSING'} ({p.stat().st_size if p.exists() else 0} B)")
runs = ROOT / "runs"
if runs.exists():
    logs = sorted(runs.glob("*.jsonl"))
    print(f"  runs/: {len(logs)} 个日志文件 " + ", ".join(f"{p.name}({len(p.read_text(encoding='utf-8').splitlines())})" for p in logs[:6]))
else:
    print("  runs/: 尚无可用的正式结果（预期，等重启后跑）")
