"""C-Eval 答案解析器（严格 <final>X</final> 协议 v1）。

用法::

    from src.parser import parse_answer
    r = parse_answer("<final>C</final>")
    r.answer, r.status   # 'C', 'ok'
"""
from __future__ import annotations

import re
from dataclasses import dataclass

FINAL_RE = re.compile(r"<final>\s*([A-Za-z])\s*</final>", re.IGNORECASE)
TAG_RE = re.compile(r"<final>", re.IGNORECASE)
ANGLE_RE = re.compile(r"<\s*([A-D])\s*>")
BARE_RE = re.compile(r"^[\s（(【\[]*([A-D])[\s）)】\]。．.,，]*$")


@dataclass
class ParseResult:
    answer: str | None          # 合规答案（A-D），否则 None
    status: str                 # 见 parser_README.md
    answer_anywhere: str | None  # 只用于错误分析，不计分
    n_matches: int
    last_line: str

    def as_dict(self) -> dict:
        return {
            "answer": self.answer,
            "status": self.status,
            "answer_anywhere": self.answer_anywhere,
            "n_matches": self.n_matches,
            "last_line": self.last_line,
        }


def parse_answer(text: str | None) -> ParseResult:
    if text is None:
        return ParseResult(None, "invalid_empty", None, 0, "")
    text = text.strip()
    if not text:
        return ParseResult(None, "invalid_empty", None, 0, "")

    n_tags = len(TAG_RE.findall(text))
    matches = FINAL_RE.findall(text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    last_line = lines[-1] if lines else ""

    if n_tags == 0:
        return ParseResult(None, "invalid_no_final", None, 0, last_line)

    # 只出现一次 <final> 且内部是合法字母时，才可能有 answer_anywhere
    if len(matches) == 1 and len(TAG_RE.findall(text)) == 1:
        anywhere = matches[0].upper()
        if anywhere not in {"A", "B", "C", "D"}:
            return ParseResult(None, "invalid_bad_letter", None, 1, last_line)
        # 必须落在最后一行，且该行只有这个标签
        if FINAL_RE.fullmatch(last_line) and last_line.lower().startswith("<final>"):
            return ParseResult(anywhere, "ok", anywhere, 1, last_line)
        return ParseResult(None, "invalid_not_last", anywhere, 1, last_line)

    # 多次出现（或 <final> 与合法 / 非法内容混杂）
    return ParseResult(None, "invalid_multiple", None, len(matches), last_line)


def is_valid(result: ParseResult) -> bool:
    return result.status == "ok" and result.answer is not None


@dataclass
class LenientResult:
    """宽松提取（仅作敏感性分析，不是主分数）：

    strict → 严格协议命中；angle → `<B>` 这种半截标签；bare → 整段只有一个字母；
    last_letter → 最后一行独立出现唯一一个选项字母；none → 仍无法确定。
    """

    answer: str | None
    method: str

    def as_dict(self) -> dict:
        return {"answer": self.answer, "method": self.method}


def parse_answer_lenient(text: str | None) -> LenientResult:
    strict = parse_answer(text)
    if strict.status == "ok":
        return LenientResult(strict.answer, "strict")
    s = (text or "").strip()
    if not s:
        return LenientResult(None, "none")
    m = ANGLE_RE.findall(s)
    if m and len(set(m)) == 1:
        return LenientResult(m[-1], "angle")
    if BARE_RE.fullmatch(s):
        return LenientResult(BARE_RE.fullmatch(s).group(1), "bare")
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if lines:
        letters = re.findall(r"(?<![A-Za-z])[A-D](?![A-Za-z])", lines[-1])
        if len(set(letters)) == 1:
            return LenientResult(letters[-1], "last_letter")
    return LenientResult(None, "none")


if __name__ == "__main__":  # 极简自检
    cases = [
        ("<final>C</final>", "ok", "C"),
        ("推理……\n<final>B</final>", "ok", "B"),
        ("答案是 C", "invalid_no_final", None),
        ("<final>A</final>\n<final>B</final>", "invalid_multiple", None),
        ("<final>A</final>\n所以选 A", "invalid_not_last", None),
        ("<final>E</final>", "invalid_bad_letter", None),
        ("", "invalid_empty", None),
        ("<final>c</final>", "ok", "C"),
    ]
    bad = 0
    for text, want_status, want_ans in cases:
        got = parse_answer(text)
        ok = got.status == want_status and got.answer == want_ans
        bad += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'} {text!r:45} -> {got.status:18} {got.answer}")
    print("all pass" if bad == 0 else f"{bad} FAILED")
    raise SystemExit(0 if bad == 0 else 1)
