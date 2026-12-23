"""字形库 admissions.provenance 「算不算人裁」的唯一判据（CV0 2026-12-23，对齐 manager `feedback.levels.is_human_prov`，dev 4de6ff0d）。

- `human`、`human_stale_*`（历史标记）算人裁；
- `human_revoked_<日期>`（人裁被撤、刻例退样本，方案 C，12-22）**不算**——否则撤了等于白撤。

凡是「以 human 开头就当人裁」的写法一律改走这里；要专门**找出**被撤的行（如来源被撤→待审闸）才直接认前缀。"""
from __future__ import annotations

#: 已退出样本的人裁来路前缀
REVOKED_PROV_PREFIX = "human_revoked_"

#: SQL 片段（`{col}` 换成列名）：与 `is_human_prov` 同口径
HUMAN_PROV_SQL = "{col} LIKE 'human%' AND {col} NOT LIKE 'human\\_revoked\\_%' ESCAPE '\\'"


def is_human_prov(p) -> bool:
    s = str(p or "")
    return s.startswith("human") and not s.startswith(REVOKED_PROV_PREFIX)
