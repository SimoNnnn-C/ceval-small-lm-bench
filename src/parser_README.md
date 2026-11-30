# 解析器：严格 `<final>X</final>` 协议

解析规则（冻结版 v1，任何人不得随意改动；改则升级版本号并重跑全部结果）：

1. 全文必须**恰好出现一次** `<final>...</final>`（大小写不敏感，允许标签内空格）。
2. 该标签必须位于**最后一个非空行**，且该行只有 `<final>X</final>`（X ∈ A/B/C/D）。
3. 不满足以上任一条 → `answer=None`，计入 invalid，判错。

为避免"解析器太严格导致低分"的质疑，同时记录 `answer_anywhere`（只在文中出现过一次的字母），仅用于错误案例分析，**不计入准确率**。

| status | 含义 |
|---|---|
| ok | 合规 |
| invalid_empty | 空输出 |
| invalid_no_final | 没有 `<final>` |
| invalid_multiple | `<final>` 出现多次 |
| invalid_not_last | 唯一标签但不在最后一行 |
| invalid_bad_letter | 标签里不是 A–D |
