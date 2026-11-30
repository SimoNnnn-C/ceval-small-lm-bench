# A / B 方向交付说明

本分支存放 **A 方向（提示协议与格式强化）** 与 **B 方向（少样本 k=1 / k=2）** 的代码与实验产物，作者邮箱为 `suat26060273@stu.suat-sz.edu.cn`。

## 本分支包含

| 路径 | 说明 |
|---|---|
| `src/prompts.py` | 提示协议 v2（`PROMPT_VERSION="p2-20261130"`）；`FORMAT_HARDEN`（正反例格式强化模板，A 方向正式提示）；0-shot / 1-shot / 2-shot 少样本组装（B 方向） |
| `tools/probe_prompt_variants.py` | 提示变体对照探针 |
| `tools/probe_format_prompt.py` | 格式提示变体对照探针（p2 / 示例 / 正反例 / 强制） |
| `tools/probe_fewshot.py` | 少样本剂量探针 |
| `tools/probe_one.py` | 单题根因探针 |
| `results/logs/E01_hf.*` | A 方向正式实验逐题日志与汇总（200 题） |
| `results/logs/E02_hf.*` | B 方向 2-shot 正式实验逐题日志与汇总（200 题） |
| `results/logs/E06_hf.*` | B 方向 1-shot 消融逐题日志与汇总（200 题） |

## 结果摘录（Qwen2.5-0.5B-Instruct，200 题，严格 `<final>` 协议）

| 配置 | 严格准确率 | 格式有效率 | 宽松口径准确率 | 平均单题耗时 |
|---|---|---|---|---|
| E01 格式强化提示（A） | 0.0% | 1.5% | 27.5% | 0.58 s |
| E02 2-shot（B） | **13.0%** | 42.5% | 33.0% | 0.99 s |
| E06 1-shot（B 消融） | 2.5% | 8.0% | 32.5% | 0.19 s |
| 基线 E00（仅作对照） | 5.0% | 30.5% | 27.0% | 0.23 s |

配对检验（同 200 题）：E00→E01 改对 0 / 改错 10（p=0.002，显著负向）；E00→E02 改对 25 / 改错 9（p=0.009，显著正向）。

## 复现命令

```powershell
G:\anaconda\python.exe -m src.runner --exp E02 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
G:\anaconda\python.exe -m src.runner --exp E01 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
G:\anaconda\python.exe -m src.runner --exp E06 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
```

完整指标表、显著性分析、错误案例与实验记录表见 `main` 分支 `results/` 目录。
