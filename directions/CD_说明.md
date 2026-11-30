# C / D 方向交付说明

本分支存放 **C 方向（双轮自检）**、**D 方向（三采样投票）** 以及实验记录层的代码与实验产物，作者邮箱为 `chenhuipeng18@gmail.com`。

## 本分支包含

| 路径 | 说明 |
|---|---|
| `src/runner.py` | E03 双轮自检（第二轮基于第一轮回答 + 中性质检）、E04 三采样投票（T=0.7/top_p=0.9，无共识取首个可解析样本）、E00/E05 单采样对照；截断标记、调用次数、模型哈希与 commit 绑定；逐题日志与 `*.summary.json` 汇总 |
| `src/metrics.py` | 总体/分学科准确率（Wilson CI）、格式有效率、截断率、总耗时、平均单题耗时、自检改对/改错统计、投票无共识率/一致率 |
| `src/parser.py` | 严格 `<final>` 解析器 + 宽松提取（敏感性分析第二口径，不参与主分数） |
| `tools/make_record_table.py` | 13 字段实验记录表生成（作业 L129） |
| `tools/make_results.py` | 指标表与分学科表生成 |
| `tools/make_error_cases.py` | 错误案例提取 |
| `tools/make_sensitivity.py` | 严格 vs 宽松双口径对照 |
| `results/logs/E00_hf.*` 等 | E00 / E03 / E04 / E05 逐题日志与汇总（200 题；E03/E04 多轮多采样） |
| `results/指标表.md`、`results/实验记录表.md`、`results/敏感性分析_宽松提取.md`、`results/错误案例_E04.md` | 方向结果文档 |

## 结果摘录（Qwen2.5-0.5B-Instruct，200 题，严格 `<final>` 协议）

| 配置 | 严格准确率 | 格式有效率 | 宽松口径准确率 | 平均单题耗时 |
|---|---|---|---|---|
| E00 基线（C/D 对照） | 5.0% | 30.5% | 27.0% | 0.23 s |
| E03 双轮自检（C） | 4.5% | 16.0% | 28.0% | 6.43 s |
| E05 单采样对照（D 归因） | 3.0% | 19.0% | 24.0% | 0.48 s |
| E04 三采样投票（D） | 9.0% | 41.0% | 25.5% | 1.47 s |

自检统计：改对 9 题 / 改错 10 题 / 不变 181 题；投票统计：三样本无共识率 62.5%、完全一致率 3.0%。

## 复现命令

```powershell
G:\anaconda\python.exe -m src.runner --exp E00 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
G:\anaconda\python.exe -m src.runner --exp E03 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
G:\anaconda\python.exe -m src.runner --exp E04 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --device cuda
G:\anaconda\python.exe -m tools.make_record_table --out results/实验记录表.md
```

完整汇总文档（含全部 7 个配置）见 `main` 分支 `results/` 目录。
