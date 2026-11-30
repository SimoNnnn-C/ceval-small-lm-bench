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
│   ├── install_portable_git.py  # 完整版 Git 安装器（PortableGit → G:\tools\git）
│   ├── get_git_full.py  # 早期尝试（SFX 自解压，本机失败，留作记录）
│   ├── selftest_pipeline.py  # 无模型全链路自检
│   └── probe_*.py       # 体检用探测脚本
├── pylib/               # 依赖安装目标（sys.path 自动加入）
├── models/              # 模型权重（已迁移到 G:\ceval-models\Qwen2.5-0.5B-Instruct）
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

### 2.1 模型放在 G 盘（已迁移，已校验）

模型已下到 **`G:\ceval-models\Qwen2.5-0.5B-Instruct`**（988 097 824 B ≈ 942 MiB）。DSH 文件策略现为 `danger-full-access`，G 盘可读可写，下载/续传直接落 G 盘：

```powershell
python -m tools.fetch_model_fast --workers 12 --src modelscope --dest G:\ceval-models\Qwen2.5-0.5B-Instruct
```

- `fetch_model_fast.py` 用多线程 Range 分块（12 线程实测 ~1.5 MB/s，单连接只有 0.05–0.5 MB/s），下完**自动比对官方 sha256**：`model.safetensors` = `fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe`（来自 HF API tree 接口），不符会报错并拒绝改名。
- 2026-11-30 实测：第一次续传因 `.part` 前缀与后续块拼接处损坏、sha256 不符 → 删 `.part` 从头下 988 MB（约 10 min）后校验通过；文件共 7 个（config/generation_config/tokenizer.json/tokenizer_config/vocab/merges/model.safetensors）。
- 内容自检：safetensors 头 290 个张量、dtype=BF16、首张量 `model.embed_tokens.weight`；`config.json` model_type=qwen2、hidden_size=896；tokenizer vocab 151643 → 加载无问题。
- 跑实验时用 `--model` 指过去：

```powershell
python -m src.runner --exp E00 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct
```

- 首次加载会把权重读进内存/显存，之后与盘无关；G 盘只影响启动那几十秒。

### 2.2 Git（作业硬要求：每项改进一个 commit）

本机 `winget` 坏了（rc=-1978335233）、且会话非管理员（官方 Inno Setup 安装器会卡 UAC），已改用**完整版 Git for Windows（PortableGit 2.56.1）** 装在：

```
G:\tools\git\cmd\git.exe     # git 2.56.1，含 bash 5.3.15 / perl 5.42.3 / curl 8.23.0 / git-lfs 3.8.1
G:\tools\git\bin\bash.exe    # 完整 Git Bash（不再用 MinGit 精简版）
```

- 已写入**用户 PATH**（`G:\tools\git\cmd`）：**新开的终端**里直接 `git --version` 即可；当前会话内用全路径 `G:\tools\git\cmd\git.exe`。
- 仓库已初始化：`ceval/.git`（`user.name=ceval-team`），每次实验/每项改进一个 commit。
- 提交约定：

```powershell
cd C:\Users\CHP\Documents\deepseek-harness\default-workspace\ceval
git add -A
git commit -m "exp: E03 中性自检 200 题（Qwen2.5-0.5B，sha1b58102）"
git log --oneline        # 汇报时贴这段，证明改进与 commit 一一对应
```

- 模型（1 GB）、`pylib/`、`results/logs/`、`data/raw/` 已写进 `.gitignore`，不会污染仓库。
- 重装/校验：`python -m tools.install_portable_git [--verify] [--add-path]`（先用 7zr 解压到 C 盘暂存，再 robocopy /MOVE 到 G 盘——本机 7zr 无法直接写 G:）。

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
3. **Git 用完整版 `G:\tools\git\cmd\git.exe`**（已写入用户 PATH，新终端生效；含 `bin\bash.exe`、`ucrt64\bin\curl.exe`、`git-lfs`）。不要再用 MinGit 精简版（缺 bash/curl/ssh）。
4. `ceval/.tmp*`、`ceval/fs_probe/`、`ceval/rt_test_*` 是排查时的残留（0o700 目录删不掉），可忽略，不影响结果。
5. 数据补题：val 每科只有 18–24 题，`subset_200.jsonl` 有 **9 题**来自 test（数学 2、其余 7 科各 1），报告需写明该规则；子集 sha256 = `1b581021b9af688e…`（见 `data/subset_200_meta.json`）。

## 8. 首轮正式结果（2026-11-30，Qwen2.5-0.5B-Instruct，全体 200 题）

| 配置 | 说明 | 准确率（严格协议） | 格式有效率 | 宽松准确率 | 平均单题 | 调用次数 |
|---|---|---|---|---|---|---|
| E00 | 零示例基线 | 5.0% | 30.5% | 27.0% | 0.23 s | 200 |
| E01 | 格式强化提示 | 0.0% | 1.5% | 27.5% | 0.58 s | 200 |
| E02 | 少样本 k=2 | **13.0%** | 42.5% | 33.0% | 0.99 s | 200 |
| E03 | 自检取第二轮 | 4.5% | 16.0% | 28.0% | 6.43 s | 400 |
| E04 | 三采样投票 | 9.0% | 41.0% | 25.5% | 1.47 s | 600 |
| E05 | 单采样归因 | 3.0% | 19.0% | 24.0% | 0.48 s | 200 |
| E06 | 单示例 k=1 | 2.5% | 8.0% | 32.5% | 0.19 s | 200 |

- 配对检验（McNemar）：E00→E02 显著变好（p=0.009）；E00→E01 显著变差（p=0.002）；E00→E03 无差异；E00→E04 趋势未显著（p=0.096）。
- **主瓶颈是格式遵循，不是推理**：严格协议分与宽松提取分差 16–30 个百分点（完整分析见 `results/结果分析.md`）。
- 这些数字是 0.5B 的"能力下限"证据，**不能外推为方法好坏**；主实验建议换 1.5B 复验。

## 9. 交付物与一键重跑

- 逐题日志：`results/logs/E0*_hf.jsonl` + 同名 `.summary.json`（含 commit、模型 sha256、调用数、总耗时）
- 汇总：`results/指标表.md`、`results/敏感性分析_宽松提取.md`、`results/实验记录表.md`（作业 L129 的 13 字段）、`results/错误案例*.md`
- 分析文档：`results/结果分析.md`（8 节：目的/设置/主结果/显著性/消融/格式与截断/错误案例/结论）

```powershell
python -m tools.install_env                      # 依赖（pylib/，不用 pip）
python -m tools.fetch_model_fast --workers 12 --src modelscope --dest G:\ceval-models\Qwen2.5-0.5B-Instruct
python -m src.runner --exp E00 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct --limit 10   # 试跑校准
python -m src.runner --exp E00 --engine hf --model G:\ceval-models\Qwen2.5-0.5B-Instruct            # 正式 200 题
python -m tools.make_results; python -m tools.make_sensitivity; python -m tools.make_error_cases
python -m tools.make_record_table --out results/实验记录表.md
```

## 10. Git 身份与分支约定

本仓库使用两个提交身份，按方向分工：

| 身份 | `user.name` | `user.email` | 负责方向 |
|---|---|---|---|
| yhl | `yhl` | `suat26060273@stu.suat-sz.edu.cn` | A（提示协议/格式强化）、B（少样本 k=1/2） |
| chp | `chp` | `chenhuipeng18@gmail.com` | C（双轮自检）、D（三采样投票）、记录层与集成 |

分支结构：

| 分支 | 内容 | 提交身份 |
|---|---|---|
| `main` | 全量集成：环境与数据、基础设施、全部 7 配置结果与汇总文档 | chp（历史早期提交为 `ceval-team`） |
| `ab-prompt-fewshot` | A/B 方向代码（`src/prompts.py`、探针脚本）、E01/E02/E06 逐题日志、`directions/AB_说明.md` | yhl |
| `cd-selfcheck-sampling` | C/D 方向运行器与指标、宽松提取敏感性分析、E00/E03/E04/E05 日志、指标表/记录表/错误案例 | chp |

提交身份的使用方式（仓库本地已配置别名，等价于带 `-c` 参数的普通 `git commit`）：

```powershell
git c-yhl commit -m "feat(A,B): ..."   # 以 yhl 身份提交（A/B 方向）
git c-chp commit -m "feat(C,D): ..."   # 以 chp 身份提交（C/D 方向）
```

- 备份标签：`backup-pre-split-20261130`（拆分前的 main，仅本地，未推送）。
- 如需恢复旧集成历史：`git reset --hard backup-pre-split-20261130`。

