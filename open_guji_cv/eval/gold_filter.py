"""金标采集与训练取样认的「不能当金标」标记（2026-12-23，GM2 定）。

整簇点选入库的刻例，准入证据（`admissions.evidence`）里写 `selection=整簇点选`、`cluster=<簇号>`、`not_gold=true`：
这些刻例是人点的整簇，不是逐格裁的，**不能当逐格金标（评测真值）**；放行与训练标签照旧可用（CV0 12-24 定：用户 12-23 22:03 PST
「不改历史、算人裁」，level 记 human 不改，`not_gold=true` 保留，实测约 3% 混错，所以只是不当评测金标）。
只管「拿 human 刻例／事件当评测金标」的采集；**匹配用的刻例库照旧含它们**（它们仍是合格的参照刻例，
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
    if v is True or (isinstance(v, str) and v.strip().lower() == "true"):
        return True
    # 12-24（GM4/GM2）：整簇点选入库的刻例里有一批没带 not_gold（三国志、后汉书、汉书共 383 条，GM2 在补）；
    # 证据里写着整簇点选或 cluster_judge 通道的，不管带没带 not_gold 一律不当金标
    if str(evidence.get("selection") or "").strip() == "整簇点选":
        return True
    return any(str(evidence.get(k) or "").strip() == "cluster_judge" for k in ("channel", "source_channel", "via", "来源通道"))


def event_not_gold(e: Any) -> bool:
    """一条人裁**事件**是不是整簇点选（不是逐格裁，评测真值要跳过）。认这几种写法（进库前后各处字段名不一，CV0 12-24）：
    `payload.not_gold=true`、`payload.channel=="cluster_judge"`、`payload.source=="cluster_judge"`、`payload.evidence.selection`。
    ``e`` 可以是 Event 或事件 dict。"""
    p = e.get("payload") if isinstance(e, dict) else getattr(e, "payload", None)
    if not isinstance(p, dict):
        return False
    v = p.get("not_gold")
    if v is True or (isinstance(v, str) and v.strip().lower() == "true"):
        return True
    if "cluster_judge" in (p.get("channel"), p.get("source")):
        return True
    ev = p.get("evidence")
    return isinstance(ev, dict) and bool(ev.get("selection"))


def not_gold_ids(conn: sqlite3.Connection) -> set[str]:
    """字形库里 `evidence.not_gold=true`、或 `selection=整簇点选`、或 cluster_judge 通道的实例号。库没有 evidence 列或没有这样的行就是空集。"""
    try:
        rows = conn.execute("SELECT instance_id, evidence FROM admissions WHERE evidence LIKE '%not_gold%' OR evidence LIKE '%selection%' OR evidence LIKE '%cluster_judge%'").fetchall()
    except sqlite3.Error:
        return set()
    return {iid for iid, ev in rows if evidence_not_gold(ev)}
