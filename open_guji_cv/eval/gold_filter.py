"""金标采集与训练取样认的「不能当金标」标记（2026-12-23，GM2 定）。

整簇点选入库的刻例，准入证据（`admissions.evidence`）里写 `selection=整簇点选`、`cluster=<簇号>`、`not_gold=true`：
这些刻例是人点的整簇，不是逐格裁的，**不能当训练标签，也不能当逐格金标**。取样处一律跳过 `not_gold=true` 的行。
只管「拿库里的 human 刻例当金标／训练标签」的采集与训练取样；**匹配用的刻例库照旧含它们**（它们仍是合格的参照刻例，
这里不碰 `glyph_db`／`glyph_match`，各册产物指纹不变）。

读法：证据是 JSON 字符串或字典；`not_gold` 为 `True`（也认字符串 "true"）才算，读不了当没有。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any


def evidence_not_gold(evidence: Any) -> bool:
    if isinstance(evidence, (str, bytes)):
        try:
            evidence = json.loads(evidence)
        except ValueError:
            return False
    if not isinstance(evidence, dict):
        return False
    v = evidence.get("not_gold")
    return v is True or (isinstance(v, str) and v.strip().lower() == "true")


def not_gold_ids(conn: sqlite3.Connection) -> set[str]:
    """字形库里 `evidence.not_gold=true` 的实例号。库没有 evidence 列或没有这样的行就是空集。"""
    try:
        rows = conn.execute("SELECT instance_id, evidence FROM admissions WHERE evidence LIKE '%not_gold%'").fetchall()
    except sqlite3.Error:
        return set()
    return {iid for iid, ev in rows if evidence_not_gold(ev)}
