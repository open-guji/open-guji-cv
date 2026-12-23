# -*- coding: utf-8 -*-
"""给第四步放行账本（`evidence.ledger`）用的只读信号：字对类型、刻例来源。只读，不改任何放行。

- `pair_class(a, b)`：字对在登记表与字对关系表里的类别。
- `origin_of(provenance, evidence, revoked)`：一个刻例的来源 human／ai／auto／voided／unknown。**查不到 level 的一律 unknown，不默认 human**
  （脉经旧库 650 例 AI 裁定当时记成 human，改标未批，所以 provenance=human 但无 level 也是 unknown）。
- `origins(db, instance_ids)`：从本地字形库 admissions 批量取来源。
"""
from __future__ import annotations

import json

_NON_HUMAN = ("ai", "model", "machine")


def pair_class(a: str, b: str) -> dict:
    """{"registry": "variant"|"near"|"wenyi"|"none", "pairkind": "V"|"C"|None}。

    registry 判法同 `seed_admit_pick.is_variant_pair`（文意组先于 near 先于 variant）；pairkind 读 `variants.pairkind.tsv`。"""
    from ..groups import near_registry as _nr
    from ..groups import wenyi as _wy
    from ..pair_kind import pair_kind
    from .seed_admit_pick import is_variant_pair
    if a == b:
        return {"registry": "none", "pairkind": None}
    if any(a in cs and b in cs for cs in _wy.groups().values()):
        reg = "wenyi"
    else:
        r = _nr.load()
        if {g.id for g in r.groups_of(a, types="near")} & {g.id for g in r.groups_of(b, types="near")}:
            reg = "near"
        elif is_variant_pair(a, b):
            reg = "variant"
        else:
            reg = "none"
    return {"registry": reg, "pairkind": pair_kind(a, b)}


def origin_of(provenance: str | None, evidence, revoked=frozenset()) -> str:
    """"voided"：写它的事件（evidence.event）已作废（u_void）或钉已删（`revoked`＝作废事件 id 集合，口径同
    `seed_admit_groups.drop_revoked_library`；**不看 provenance**），或 provenance 以 `human_revoked` 开头（GM4 撤库后的来路）——来源作废，不是人裁，也不混进 ai／unknown 的统计；
    "human"：provenance=human 且 evidence.level 写明 human；"ai"：level 为 ai／model／machine；
    "auto"：provenance=auto（机器入库）；"auto_ref_only"：机器入库且 evidence.ref_only（账里的分类名，不落库、不进产物字段）；其余（含 human 但没记 level）一律 "unknown"。"""
    if isinstance(evidence, str):
        try:
            evidence = json.loads(evidence)
        except ValueError:
            evidence = None
    lv = str((evidence or {}).get("level") or "").strip().lower() if isinstance(evidence, dict) else ""
    if revoked and isinstance(evidence, dict) and str(evidence.get("event") or "") in revoked:
        return "voided"         # 只看来源事件是否已作废／钉已删，不看 provenance（GM4 撤库后 provenance 会改成 human_revoked_<日期>）
    if (provenance or "").startswith("human_revoked"):
        return "voided"         # 撤库行：来路已标撤销（事件号可能不在本机作废集里）
    if lv in _NON_HUMAN:
        return "ai"
    if provenance == "auto":
        # ref_only（异体组字、放行只靠整理本入库；admissions.evidence.ref_only，CV3 2026-12-23）：账里单列一类，计分不当独立证据
        return "auto_ref_only" if isinstance(evidence, dict) and evidence.get("ref_only") else "auto"
    if provenance == "human" and lv == "human":
        return "human"
    return "unknown"


def origins(db, instance_ids, revoked=frozenset()) -> dict:
    """{instance_id: origin}；库里没有这例的不出现在结果里（调用方当 unknown）。"""
    ids = list(instance_ids)
    out: dict = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        q = ",".join("?" * len(chunk))
        for iid, prov, ev in db.conn.execute(
                f"SELECT instance_id, provenance, evidence FROM admissions WHERE instance_id IN ({q})", chunk):
            out[iid] = origin_of(prov, ev, revoked)
    return out
