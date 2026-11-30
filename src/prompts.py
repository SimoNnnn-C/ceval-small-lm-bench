"""实验提示词模板（C 方向：E00 基线 / E01 分析提示 / E02 两示例 / E03 中性自检 / E04 三采样投票 / E05 单采样 / E06 单示例）。

所有模板共享同一套「答题格式」要求，保证解析器唯一。
"""
from __future__ import annotations

SUBJECTS = [
    "high_school_mathematics",
    "high_school_physics",
    "high_school_chemistry",
    "high_school_biology",
    "high_school_chinese",
    "high_school_history",
    "high_school_geography",
    "high_school_politics",
    "college_physics",
    "college_chemistry",
]

SUBJECT_ZH = {
    "high_school_mathematics": "高中数学",
    "high_school_physics": "高中物理",
    "high_school_chemistry": "高中化学",
    "high_school_biology": "高中生物",
    "high_school_chinese": "高中语文",
    "high_school_history": "高中历史",
    "high_school_geography": "高中地理",
    "high_school_politics": "高中政治",
    "college_physics": "大学物理",
    "college_chemistry": "大学化学",
}

PROMPT_VERSION = "p2-20261130"

FORMAT_RULE = (
    "【答题格式】\n"
    "只允许在最后一行输出：<final>选项字母</final>\n"
    "例如：<final>C</final>\n"
    "全文只能出现一次 <final> 标记；除这一行外不要再输出任何形式的最终答案。"
)

BASE_SYSTEM = "你是一位严谨的考试答题助手。请阅读题目，按格式给出最终答案。"

DIRECT = (
    "请直接给出最终答案：不要写解题过程、不要复述题干、不要输出多余解释。" + "\n" + FORMAT_RULE
)
ANALYSIS = (
    "请先简要写下你的判断依据或推理（最多 5 行，不要展开长篇计算），"
    "然后按格式给出最终答案。\n" + FORMAT_RULE
)

# A 方案的正式版本：0.5B 不读“分析提示”，真正的瓶颈是格式遵循，
# 所以 E01 改为“格式强化提示”（正反例），ANALYSIS 保留但不再用于正式实验。
FORMAT_HARDEN = (
    "请直接给出最终答案：不要写解题过程、不要复述题干、不要输出多余解释。\n"
    + FORMAT_RULE
    + "\n正确示例：<final>C</final>\n错误示例（不要这样输出）：C、答案选C、<C>"
)

SELF_CHECK = (
    "请做一次中性质检，不要预设你上一轮的答案是正确的：\n"
    "1) 重新独立读题，核对你选的那一项是否真的匹配题干和选项；\n"
    "2) 若发现错误，请直接改正；若无法确定，请选一个最可能的选项；\n"
    "3) 不要为了改而改。\n"
    + FORMAT_RULE
)

FEWSHOT_HEADER = "下面是同一科目的两个已给出的示例（含标准答案），供你参考出题风格与作答方式。"


def format_question(row: dict) -> str:
    return (
        f"题目：\n{row['question'].strip()}\n\n"
        f"选项：\nA. {row['A']}\nB. {row['B']}\nC. {row['C']}\nD. {row['D']}"
    )


def _fewshot_block(dev_rows: list[dict]) -> str:
    parts = []
    for i, r in enumerate(dev_rows, 1):
        parts.append(f"示例{i}：\n{format_question(r)}\n标准答案：{r['answer']}")
    return FEWSHOT_HEADER + "\n\n" + "\n\n".join(parts)


def build_messages(
    exp: str,
    row: dict,
    dev_rows: list[dict] | None = None,
    prior_text: str | None = None,
) -> list[dict]:
    """返回 OpenAI 风格 messages（HF chat template 直接吃）。"""
    q = format_question(row)
    dev_rows = dev_rows or []

    if exp == "E02":
        assert len(dev_rows) >= 2, "E02 需要 2 条同学科 dev 示例"
        user = _fewshot_block(dev_rows[:2]) + "\n\n" + q + "\n\n" + DIRECT
    elif exp == "E06":
        if len(dev_rows) >= 1:
            user = _fewshot_block(dev_rows[:1]) + "\n\n" + q + "\n\n" + DIRECT
        else:
            user = q + "\n\n" + DIRECT
    elif exp == "E01":
        user = q + "\n\n" + FORMAT_HARDEN
    else:  # E00 / E03 第一轮 / E04 / E05
        user = q + "\n\n" + DIRECT

    msgs = [
        {"role": "system", "content": BASE_SYSTEM},
        {"role": "user", "content": user},
    ]

    if exp == "E03" and prior_text is not None:
        msgs.append({"role": "assistant", "content": prior_text.strip()})
        msgs.append(
            {
                "role": "user",
                "content": "复述一下题目以便对照：\n\n" + q + "\n\n" + SELF_CHECK,
            }
        )
    return msgs


def messages_to_text(messages: list[dict]) -> str:
    """不带 chat template 时的兜底拼接（仅用于 debug / mock）。"""
    out = []
    for m in messages:
        role = {"system": "系统", "user": "用户", "assistant": "助手"}.get(m["role"], m["role"])
        out.append(f"【{role}】\n{m['content']}")
    return "\n\n".join(out)
