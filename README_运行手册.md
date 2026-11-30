# C 方向 · 本机运行手册

> 目标：在这台机器（ASUS TUF F15 / i5-12500H / 16 GB / RTX 3050 4 GB）上跑完 C 方向（自检式两轮问答）全部实验，产出可追溯的逐题日志。
> 本机限制：`pip`/`venv` 不可用（沙箱下 `0o700` 临时目录不可写），因此依赖用 wheel 解压方式装、模型用 urllib 断点续传下载。

## 0. 前置条件（重启后应满足）

| 检查 | 命令 | 期望 |
|---|---|---|
| 可用内存 | `python -c "import psutil;print(psutil.virtual_memory().available/1e9)"` | ≥ 6 GB |
| 磁盘 | `Get-PSDrive C` | C: 剩余 ≥ 8 GB |
| GPU（可选） | `nvidia-smi` | 能列出 RTX 3050 |

## 1. 目录结构

```
ceval/
├── 00_执行计划_ABCD_5周_v1.md      # 总计划（A/B/C/D 分工）
├── 01_本机体检_C方向_20261130.md   # 本机配置体检报告
├── README_运行手册.md              # 本文件
├── data/
│   ├── normalized/{dev,val,test}.jsonl   # 原始（50 / 195 / 1802 题）
│   ├── subset_200.jsonl                  # 冻结子集（10 学科 ×20）
│   └── subset_200_meta.json              # 规则 + sha256 + 每科来源
├── src/
│   ├── parser.py        # 严格 <final>X</final> 解析器
│   ├── prompts.py       # E00–E06 提示词模板
│   ├── subset.py        # 子集构建（val 优先，test 补 9 题）
│   ├── runner.py        # 实验运行器（mock / hf 引擎，可续跑）
│   └── metrics.py       # 准确率 / CI / 分学科 / 自检翻转 / 投票统计
├── tools/
│   ├── fetch_data.py    # 下载并规范化 C-Eval
│   ├── install_env.py   # wheel 解压式装 transformers（无需 pip）
│   ├── fetch_model.py   # 下载 Qwen2.5-0.5B-Instruct（断点续传）
│   ├── get_mingit.py    # 便携版 Git 安装器（winget 本机不可用）
│   ├── selftest_pipeline.py  # 无模型全链路自检
│   └── probe_*.py       # 体检用探测脚本
├── pylib/               # 依赖安装目标（sys.path 自动加入）
├── models/              # 模型权重（~1.0 GB）
└── results/
    ├── logs/            # 每题一行 JSONL（逐题日志，可追溯）
    └── tables/          # 汇总表
```

## 2. 一次性准备（约 5–10 分钟 + 下载时间）

```powershell
cd C:\Users\CHP\Documents\deepseek-harness\default-workspace\ceval
$env:PYTHONIOENCODING='utf-8'

# ① 装依赖（transformers 4.46.3 + tokenizers 等，约 15 MB → pylib/）
python -m tools.install_env

# ② 下模型（Qwen2.5-0.5B-Instruct，约 1.0 GB；国内可加 --mirror hf-mirror）
python -m tools.fetch_model

# ③ 全链路自检（不需要模型，20 秒内跑完）
python -m tools.selftest_pipeline
```

③ 全绿（“全部通过 ✅”）说明 数据→子集→提示→生成→解析→日志→指标 整条链路没问题，可以真跑。

### 2.1 模型放哪：C 盘还是 G 盘

默认下到 `ceval/models/`（约 1.0 GB）。想省 C 盘空间也可以放 G 盘——**推理时从 G 盘读没问题**（沙箱只限制写，读是全盘可读的），但：

- DSH 沙箱**不能往 G 盘写**，所以下载必须先生成在 `ceval/models/`，再由你手动把整个文件夹剪切到 `G:\ceval-models\`（或另外给一次完全访问授权，我直接下到 G 盘）；
- 之后跑实验时用 `--model` 指过去即可，其余命令不变：

```powershell
python -m src.runner --exp E00 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct
```

- 模型 2GB 左右的话，**首次加载**会把权重读进内存/显存，之后与盘无关；所以 G 盘（机械/固态）只影响启动那几十秒。

### 2.2 Git（作业硬要求：每项改进一个 commit）

本机 `winget` 坏了（`AppInstaller`，rc=-1978335233），已改用**便携版 MinGit 2.56.1** 装在：

```
C:\Users\CHP\Documents\deepseek-harness\default-workspace\tools\mingit\cmd\git.exe
```

- 仓库已初始化：`ceval/.git`，3 个提交（数据+文档 / src / tools）。
- 想让 `git` 命令全局可用：双击 `tools\mingit\把Git加入PATH.cmd`（沙箱内改注册表被拒，需你在资源管理器里双击，只需一次）。
- 提交约定（每个实验/每项改进一次）：

```powershell
$git = 'C:\Users\CHP\Documents\deepseek-harness\default-workspace\tools\mingit\cmd\git.exe'
& $git add -A
& $git commit -m "exp: E03 中性自检 200 题（Qwen2.5-0.5B，sha1b58102）"
& $git log --oneline        # 汇报时贴这段，证明改进与 commit 一一对应
```

- 模型（1 GB）、`pylib/`、`results/logs/`、`data/raw/` 已写进 `.gitignore`，不会污染仓库。

## 3. 正式跑（C 方向只有两个核心实验）

```powershell
# 先试跑 10 题校准单题耗时 t（关键！用它回填计划里的机器小时预算）
python -m src.runner --exp E00 --engine hf --limit 10

# E00 基线：200 题（CPU 估 1–2.5 h，GPU 估 10–15 min）
python -m src.runner --exp E00 --engine hf

# E03 中性自检：200 题 × 2 轮 = 400 次生成
python -m src.runner --exp E03 --engine hf

# 汇总
python -m src.metrics results/logs/E03_hf.jsonl
```

- 日志逐题追加，**中断可续跑**（默认跳过已完成的 qid；加 `--no-resume` 从头跑）。
- 每 10 题打印 `acc / 均耗时 / ETA / 内存`，可直接判断是否要停机。
- 显存不够时加 `--device cpu --dtype float32`；GPU 上显存吃紧可用 `--dtype float16`。

## 4. 实验配方（冻结版，改动须升级版本号并重跑）

| 实验 | 提示词 | 次数/题 | 解码 | 说明 |
|---|---|---|---|---|
| E00 | 直接作答 + 格式要求 | 1 | greedy | 基线 |
| E01 | 先简述依据再作答 | 1 | greedy | 分析提示 |
| E02 | 同学科 dev 两示例 | 1 | greedy | few-shot |
| E03 | 第一轮同 E00，第二轮"中性质检"后取答案 | 2 | greedy | **C 方向主角** |
| E04 | 同 E00，采样 3 次后冻结投票 | 3 | T=0.7, top_p=0.9 | 自一致性 |
| E05 | 同 E00，采样 1 次 | 1 | T=0.7 | 归因：只看随机性 |
| E06 | 同学科 dev 单示例 | 1 | greedy | k=0/1 参数分析 |

调用量：E00 200 + E03 400 = **600 次生成**。计划里写的机器小时 = 600 × t / 3600。

## 5. 解析协议（冻结 v1）

最终答案必须满足：全文**恰好一次** `<final>X</final>`，且位于**最后一行**、该行只有这个标签；否则该题计错（invalid），同时记录 `answer_anywhere` 供错误分析、不计分。
invalid 按成因分 6 类（无标签 / 多次 / 不在末行 / 非法字母 / 空），报告里要给出分布——这本身就是"格式遵循能力"的实证。

## 6. 日志字段（results/logs/*.jsonl，逐题一行）

`qid, index, subject, exp, engine, model, gold, source_split, messages, raw_texts, parsed, status, answer, correct, r1_answer, r1_correct, vote, vote_tie, vote_unanimous, latency_s, n_new_tokens, n_prompt_tokens, mem_rss_mb, ts`

可追溯性要求：日志里有完整 messages + 原始输出 + 解析结果 + 时延，任何人可据此重算准确率。

## 7. 已知坑

1. **不要用 `pip` / `python -m venv`**：本机沙箱下 `mkdtemp`/`os.mkdir(0o700)` 目录不可写，pip 与 ensurepip 必失败。统一用 `tools/install_env.py`。
2. **不要用 `curl` / `Invoke-WebRequest`**：本机 schannel TLS 坏（`SEC_E_NO_CREDENTIALS`），一律用 python/urllib。
3. **Git 已装但不在 PATH**：用便携版 MinGit（`tools\mingit\cmd\git.exe`），或双击 `tools\mingit\把Git加入PATH.cmd` 加进用户 PATH；不要再用 `/usr/bin/bash` 那套（MinGit 精简版不含 bash）。
4. `ceval/.tmp*`、`ceval/fs_probe/`、`ceval/rt_test_*` 是排查时的残留（0o700 目录删不掉），可忽略，不影响结果。
5. 数据补题：val 每科只有 18–24 题，`subset_200.jsonl` 有 **9 题**来自 test（数学 2、其余 7 科各 1），报告需写明该规则；子集 sha256 = `1b581021b9af688e…`（见 `data/subset_200_meta.json`）。

## 8. 交付物清单（C 方向）

- `results/logs/E00_hf.jsonl`、`E03_hf.jsonl`（逐题日志）
- `results/tables/*.md`（准确率 + 95% CI + 分学科 + invalid 分布 + 自检改对/改错统计）
- 错误案例：从日志里筛 `invalid_*` 与"自检改错"样本，各取 ≥5 例写进报告
- 复现说明：README 第 2–3 节 + 子集 sha256 + 模型版本 + 单题耗时 t
