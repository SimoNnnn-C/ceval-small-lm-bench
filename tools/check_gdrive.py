# -*- coding: utf-8 -*-
"""检查 G 盘可写性 + 建模型目标目录 + 报告下载进度/磁盘。"""
from __future__ import annotations

import pathlib
import shutil

print("== G 盘写测试 ==")
p = pathlib.Path(r"G:\_ceval_write_test.txt")
try:
    p.write_text("hello", encoding="utf-8")
    print("G write OK:", p.read_text(encoding="utf-8"))
    p.unlink()
    print("G delete OK")
except Exception as exc:  # noqa: BLE001
    print("G write FAIL:", type(exc).__name__, exc)

print("== 建 G:\\ceval-models ==")
try:
    d = pathlib.Path(r"G:\ceval-models")
    d.mkdir(parents=True, exist_ok=True)
    t = d / "_t.txt"
    t.write_text("x", encoding="utf-8")
    t.unlink()
    print("G mkdir+subdir write OK:", d)
except Exception as exc:  # noqa: BLE001
    print("G mkdir FAIL:", type(exc).__name__, exc)

print("== 现状 ==")
part = pathlib.Path(
    r"C:\Users\CHP\Documents\deepseek-harness\default-workspace\ceval\models\Qwen2.5-0.5B-Instruct\model.safetensors.part"
)
print("part MB:", round(part.stat().st_size / 1e6, 1) if part.exists() else "none")
print("C free GB:", round(shutil.disk_usage("C:/").free / 1e9, 1))
print("G free GB:", round(shutil.disk_usage("G:/").free / 1e9, 1))
