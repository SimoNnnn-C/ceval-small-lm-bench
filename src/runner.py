"""实验运行器：E00–E06 + 逐题日志（可续跑）。

用法（Mock 自检，不需要模型）::

    python -m src.runner --exp E00 --engine mock --limit 20

真跑（HF 引擎，需 ceval/pylib 里装好 transformers）::

    python -m src.runner --exp E00 --engine hf --model models/Qwen2.5-0.5B-Instruct
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .metrics import aggregate, to_markdown
from .parser import parse_answer
from .prompts import PROMPT_VERSION, build_messages
from .subset import ensure_subset, load_dev, load_jsonl

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "results" / "logs"
DEFAULT_SUBSET = ROOT / "data" / "subset_200.jsonl"

MAX_NEW_TOKENS = 256
SEED = 20261109

# 每个实验的配方（冻结，改动需升级版本并重跑）
EXP_CONFIGS: dict[str, dict] = {
    "E00": {"desc": "基线：零示例 + 贪婪解码", "prompt": "E00", "rounds": 1, "samples": 1,
            "do_sample": False, "temperature": 1.0, "top_p": 1.0, "fewshot": 0},
    "E01": {"desc": "格式强化提示（正反例，替代原“分析提示”）", "prompt": "E01", "rounds": 1, "samples": 1,
            "do_sample": False, "temperature": 1.0, "top_p": 1.0, "fewshot": 0},
    "E02": {"desc": "两示例（同学科 dev）", "prompt": "E02", "rounds": 1, "samples": 1,
            "do_sample": False, "temperature": 1.0, "top_p": 1.0, "fewshot": 2},
    "E03": {"desc": "中性自检取第二轮", "prompt": "E03", "rounds": 2, "samples": 1,
            "do_sample": False, "temperature": 1.0, "top_p": 1.0, "fewshot": 0},
    "E04": {"desc": "三采样 + 冻结投票", "prompt": "E00", "rounds": 1, "samples": 3,
            "do_sample": True, "temperature": 0.7, "top_p": 0.9, "fewshot": 0},
    "E05": {"desc": "单采样（归因：只看采样随机性）", "prompt": "E00", "rounds": 1, "samples": 1,
            "do_sample": True, "temperature": 0.7, "top_p": 0.9, "fewshot": 0},
    "E06": {"desc": "单示例（k=1 参数分析；k=0 即 E00）", "prompt": "E06", "rounds": 1, "samples": 1,
            "do_sample": False, "temperature": 1.0, "top_p": 1.0, "fewshot": 1},
}


def _rss_mb() -> float:
    try:
        import psutil

        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        return 0.0


def _with_gold(messages: list[dict], gold: str) -> list[dict]:
    """给引擎一份带 gold 的副本（MockEngine 用；HF chat template 会忽略多余键）。"""
    out = [dict(m) for m in messages]
    out[0]["_gold"] = gold
    return out


class BaseEngine:
    name = "base"
    model = "none"

    def generate(self, messages: list[dict], tag: str, sampling: dict) -> dict:
        raise NotImplementedError


class MockEngine(BaseEngine):
    """确定性假引擎：用于在无模型时验证"数据→提示→生成→解析→日志→指标"全链路。

    分布（按 tag 的 sha256 决定，跨平台稳定）：约 68% 正确、12% 错字母、8% 无标签、
    5% 多标签、4% 标签不在最后一行、3% 非法字母。
    """

    name = "mock"
    model = "mock-0.5b"

    def generate(self, messages: list[dict], tag: str, sampling: dict) -> dict:
        h = hashlib.sha256(tag.encode("utf-8")).hexdigest()
        bucket = int(h[:8], 16) % 100
        gold = messages[0].get("_gold", "A")  # 由 runner 注入
        letters = ["A", "B", "C", "D"]
        if bucket < 68:
            ans = gold
            text = f"根据题干与选项，应选 {ans}。\n<final>{ans}</final>"
        elif bucket < 80:
            ans = letters[(letters.index(gold) + 1) % 4]
            text = f"判断为 {ans}。\n<final>{ans}</final>"
        elif bucket < 88:
            text = "这题需要更多信息，我无法确定答案。"
        elif bucket < 93:
            text = "<final>A</final>\n<final>B</final>"
        elif bucket < 97:
            text = "<final>C</final>\n（以上为最终答案）"
        else:
            text = "<final>E</final>"
        return {
            "text": text,
            "n_prompt_tokens": sum(len(m["content"]) for m in messages) // 2,
            "n_new_tokens": len(text) // 2,
            "latency_s": 0.01 + (int(h[8:12], 16) % 50) / 1000,
            "truncated": False,
            "finished_eos": True,
        }


class HFEngine(BaseEngine):
    name = "hf"

    def __init__(self, model_path: str, dtype: str = "auto", device: str = "auto", threads: int = 0):
        # 本机依赖装在 ceval/pylib（pip 不可用，见 tools/install_env.py）
        pylib = str(ROOT / "pylib")
        if (ROOT / "pylib").exists() and pylib not in sys.path:
            sys.path.insert(0, pylib)
        # 本机 %USERPROFILE%\.cache 不可写（沙箱），把 HF 缓存指到工作区，否则 import 就报 cache 错误
        hf_home = ROOT / ".hf_cache"
        hf_home.mkdir(exist_ok=True)
        os.environ.setdefault("HF_HOME", str(hf_home))
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ.setdefault("HF_HUB_OFFLINE", "1")  # 只用本地权重，避免联网校验
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.model_path = model_path
        self.model = os.path.basename(os.path.normpath(model_path))
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.dtype = dtype
        if dtype == "auto":
            dtype = "float16" if device == "cuda" else "float32"
        torch_dtype = getattr(torch, dtype)
        if threads:
            torch.set_num_threads(threads)
        t0 = time.time()
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.lm = AutoModelForCausalLM.from_pretrained(model_path, torch_dtype=torch_dtype)
        self.lm.to(device)
        self.lm.eval()
        # 模型的 generation_config.json 自带 temperature/top_p/top_k；greedy 模式下会一直刷警告，这里清掉
        gc = self.lm.generation_config
        gc.do_sample = False
        gc.temperature = None
        gc.top_p = None
        gc.top_k = None
        self.load_s = time.time() - t0

    def generate(self, messages: list[dict], tag: str, sampling: dict) -> dict:
        torch = self.torch
        prompt = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=False
        )
        enc = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        gen_kwargs = dict(
            max_new_tokens=sampling.get("max_new_tokens", MAX_NEW_TOKENS),
            do_sample=bool(sampling.get("do_sample")),
            pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
        )
        if gen_kwargs["do_sample"]:
            gen_kwargs.update(
                temperature=float(sampling.get("temperature", 0.7)),
                top_p=float(sampling.get("top_p", 0.9)),
            )
        seed = sampling.get("seed")
        if seed is not None:
            torch.manual_seed(int(seed))
        t0 = time.time()
        with torch.inference_mode():
            out = self.lm.generate(**enc, **gen_kwargs)
        latency = time.time() - t0
        new_ids = out[0][enc["input_ids"].shape[1]:]
        text = self.tokenizer.decode(new_ids, skip_special_tokens=True)
        n_new = int(new_ids.shape[0])
        max_new = int(gen_kwargs["max_new_tokens"])
        eos_id = self.tokenizer.eos_token_id
        finished = bool(n_new > 0 and eos_id is not None and int(new_ids[-1]) == int(eos_id))
        return {
            "text": text,
            "n_prompt_tokens": int(enc["input_ids"].shape[1]),
            "n_new_tokens": n_new,
            "latency_s": latency,
            # 作业 L59：达到长度上限被迫截断的回答单独标记（仍照常评分）
            "truncated": bool(n_new >= max_new and not finished),
            "finished_eos": finished,
        }


def _vote(answers: list[str | None], statuses: list[str]) -> tuple[str | None, dict]:
    counts: dict[str, int] = {}
    for a in answers:
        if a:
            counts[a] = counts.get(a, 0) + 1
    valid = [a for a in answers if a]
    if counts:
        best = max(counts.values())
        winners = [k for k, v in counts.items() if v == best]
        if len(winners) == 1 and best >= 2:
            return winners[0], {"counts": counts, "tie": False, "unanimous": best == len(answers)}
        if len(winners) == 1 and best == 1 and len(valid) == 1:
            return winners[0], {"counts": counts, "tie": False, "unanimous": False}
    if valid:  # 冻结规则：无共识时取第一个可解析样本
        return valid[0], {"counts": counts, "tie": True, "unanimous": False}
    return None, {"counts": counts, "tie": True, "unanimous": False}


def _git_bin() -> str:
    import shutil

    return os.environ.get("CEVAL_GIT") or shutil.which("git") or r"G:\tools\git\cmd\git.exe"


def _git(*args: str) -> str:
    """调用 git 读取提交信息（失败时返回空串，不阻塞实验）。"""
    try:
        out = subprocess.run(
            [_git_bin(), "-C", str(ROOT), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def _git_commit() -> str:
    return _git("rev-parse", "HEAD") or "n/a"


def _git_dirty() -> bool:
    return bool(_git("status", "--porcelain"))


def _model_sha256(engine: BaseEngine) -> str:
    """权重文件 sha256（分块读，避免 1 GB 一次性进内存）。"""
    mp = getattr(engine, "model_path", None)
    if not mp:
        return "n/a"
    tgt = Path(mp) / "model.safetensors"
    if not tgt.exists():
        return "n/a"
    h = hashlib.sha256()
    with open(tgt, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stratified(rows: list[dict], limit: int) -> list[dict]:
    """分层抽样：每科取 ceil(limit/科数) 题，保证 10 个学科都覆盖（子集按学科排序，直接截断只会拿到前几个学科）。"""
    by_subj: dict[str, list[dict]] = {}
    for r in rows:
        by_subj.setdefault(r["subject"], []).append(r)
    per = max(1, -(-limit // max(1, len(by_subj))))
    out: list[dict] = []
    for subj in sorted(by_subj):
        out.extend(by_subj[subj][:per])
    return out[:limit]


def run(
    exp: str,
    engine: BaseEngine,
    out_path: Path,
    limit: int | None = None,
    resume: bool = True,
    max_new_tokens: int = MAX_NEW_TOKENS,
    seed: int = SEED,
    stratified: bool = False,
) -> dict:
    cfg = EXP_CONFIGS[exp]
    subset, meta = ensure_subset()
    dev = load_dev()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    done: set[str] = set()
    if resume and out_path.exists():
        done = {r["qid"] for r in load_jsonl(out_path)}
        if done:
            print(f"[resume] 已完成 {len(done)} 题，跳过")

    rows = [r for r in subset if r["qid"] not in done]
    if limit:
        rows = _stratified(rows, limit) if stratified else rows[:limit]

    t_start = time.time()
    correct = 0
    n_calls = 0
    trunc_calls = 0
    device = str(getattr(engine, "device", "cpu"))
    dtype = str(getattr(engine, "dtype", "n/a"))
    with open(out_path, "a", encoding="utf-8") as f:
        for i, row in enumerate(rows, 1):
            messages = build_messages(cfg["prompt"], row, dev[row["subject"]][: cfg["fewshot"]])
            sampling_base = {
                "do_sample": cfg["do_sample"],
                "temperature": cfg["temperature"],
                "top_p": cfg["top_p"],
                "max_new_tokens": max_new_tokens,
            }
            raw_texts: list[str] = []
            trunc_flags: list[bool] = []
            parsed: list[dict] = []
            r1_answer = r1_correct = None

            if cfg["rounds"] == 2:  # E03：第二轮才是最终答案
                r1 = engine.generate(
                    _with_gold(messages, row["answer"]), f"{exp}:{row['qid']}:r1", dict(sampling_base)
                )
                n_calls += 1
                trunc_calls += 1 if r1.get("truncated") else 0
                trunc_flags.append(bool(r1.get("truncated")))
                r1_parsed = parse_answer(r1["text"])
                r1_answer = r1_parsed.answer
                r1_correct = bool(r1_parsed.status == "ok" and r1_parsed.answer == row["answer"])
                raw_texts.append(r1["text"])
                msgs2 = build_messages("E03", row, prior_text=r1["text"])
                final_gen = engine.generate(
                    _with_gold(msgs2, row["answer"]), f"{exp}:{row['qid']}:r2", dict(sampling_base)
                )
                n_calls += 1
                trunc_calls += 1 if final_gen.get("truncated") else 0
                trunc_flags.append(bool(final_gen.get("truncated")))
                raw_texts.append(final_gen["text"])
                parsed.append(parse_answer(final_gen["text"]).as_dict())
                latency = r1["latency_s"] + final_gen["latency_s"]
                n_new = r1["n_new_tokens"] + final_gen["n_new_tokens"]
                n_prompt = final_gen["n_prompt_tokens"]
            else:
                answers: list[str | None] = []
                statuses: list[str] = []
                metrics = []
                for k in range(cfg["samples"]):
                    sp = dict(sampling_base)
                    if sp["do_sample"]:
                        sp["seed"] = seed + row["index"] * 100 + k
                    gen = engine.generate(
                        _with_gold(messages, row["answer"]), f"{exp}:{row['qid']}:s{k}", sp
                    )
                    n_calls += 1
                    trunc_calls += 1 if gen.get("truncated") else 0
                    trunc_flags.append(bool(gen.get("truncated")))
                    raw_texts.append(gen["text"])
                    pr = parse_answer(gen["text"])
                    parsed.append(pr.as_dict())
                    answers.append(pr.answer)
                    statuses.append(pr.status)
                    metrics.append(gen)
                latency = sum(m["latency_s"] for m in metrics)
                n_new = sum(m["n_new_tokens"] for m in metrics)
                n_prompt = metrics[0]["n_prompt_tokens"]

            vote_info = None
            if cfg["samples"] > 1:
                final_answer, vote_info = _vote(answers, statuses)
                final_status = "ok" if final_answer else (statuses[0] if statuses else "invalid_empty")
            else:
                final_answer = parsed[0]["answer"]
                final_status = parsed[0]["status"]

            truncated_final = any(trunc_flags)
            is_correct = bool(final_status == "ok" and final_answer == row["answer"])
            correct += 1 if is_correct else 0

            rec = {
                "qid": row["qid"],
                "index": row["index"],
                "subject": row["subject"],
                "exp": exp,
                "engine": engine.name,
                "model": engine.model,
                "gold": row["answer"],
                "source_split": row["source_split"],
                "messages": messages,
                "raw_texts": raw_texts,
                "parsed": parsed,
                "status": final_status,
                "answer": final_answer,
                "correct": is_correct,
                "r1_answer": r1_answer,
                "r1_correct": r1_correct,
                "vote": vote_info,
                "vote_tie": bool(vote_info and vote_info["tie"]),
                "vote_unanimous": bool(vote_info and vote_info["unanimous"]),
                "latency_s": round(latency, 3),
                "n_new_tokens": n_new,
                "n_prompt_tokens": n_prompt,
                "truncated": truncated_final,
                "n_calls": len(raw_texts),
                "max_new_tokens": max_new_tokens,
                "device": device,
                "dtype": dtype,
                "mem_rss_mb": round(_rss_mb(), 1),
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()

            if i % 10 == 0 or i == len(rows):
                acc = correct / i
                elapsed = time.time() - t_start
                eta = elapsed / i * (len(rows) - i)
                print(
                    f"[{exp}] {i}/{len(rows)} acc={acc:.1%} "
                    f"avg={elapsed / i:.2f}s/题 eta={eta / 60:.1f}min "
                    f"rss={rec['mem_rss_mb']:.0f}MB",
                    flush=True,
                )

    wall_s = time.time() - t_start
    agg = aggregate(out_path)
    agg.update(
        {
            "n_calls": n_calls,
            "truncated_calls": trunc_calls,
            "wall_s": round(wall_s, 1),
            "commit": _git_commit(),
            "git_dirty": _git_dirty(),
            "model_sha256": _model_sha256(engine),
            "config": {
                "exp": exp,
                "desc": cfg["desc"],
                "prompt_version": PROMPT_VERSION,
                "rounds": cfg["rounds"],
                "samples": cfg["samples"],
                "do_sample": cfg["do_sample"],
                "temperature": cfg["temperature"],
                "top_p": cfg["top_p"],
                "fewshot": cfg["fewshot"],
                "max_new_tokens": max_new_tokens,
                "seed": seed,
                "device": device,
                "dtype": dtype,
                "engine": engine.name,
            },
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    )
    summary_path = out_path.with_name(out_path.stem + ".summary.json")
    summary_path.write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{exp}] 日志 → {out_path}")
    print(f"[{exp}] 汇总 → {summary_path}")
    return agg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True, choices=list(EXP_CONFIGS))
    ap.add_argument("--engine", default="mock", choices=["mock", "hf"])
    ap.add_argument("--model", default=str(ROOT / "models" / "Qwen2.5-0.5B-Instruct"))
    ap.add_argument("--dtype", default="auto")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--stratified", action="store_true", help="与 --limit 配合：每科平均抽题（默认按学科顺序截断）")
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--max-new-tokens", type=int, default=MAX_NEW_TOKENS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    out = Path(args.out) if args.out else LOG_DIR / f"{args.exp}_{args.engine}.jsonl"
    if args.engine == "hf" and not (Path(args.model) / "config.json").exists():
        ap.error(f"模型目录不可用（缺 config.json）：{args.model}\n先跑 `python -m tools.fetch_model`，或用 --model 指定路径（例如 G:\\ceval-models\\Qwen2.5-0.5B-Instruct）")
    if args.engine == "mock":
        engine: BaseEngine = MockEngine()
    else:
        engine = HFEngine(args.model, dtype=args.dtype, device=args.device, threads=args.threads)

    agg = run(
        args.exp,
        engine,
        out,
        limit=args.limit,
        resume=not args.no_resume,
        max_new_tokens=args.max_new_tokens,
        stratified=args.stratified,
    )
    print()
    print(to_markdown(agg))


if __name__ == "__main__":
    sys.exit(main())
