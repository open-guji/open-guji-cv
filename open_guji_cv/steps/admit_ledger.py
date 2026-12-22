# -*- coding: utf-8 -*-
"""放行证据账（`evidence.ledger`，PATCH A，CV4 2026-12-22）：只记不判，不改任何放行、不改任何字。

给每个**已放行**格写一份「这个字靠什么放的」：库首位与分、对位字、两者是否与放行字相同（精确／同语义），
字对类别（放行字≠库首位／对位字时），以及缺哪一路证据的原因。后置闸收敛（`admit_gate.final_gate`）与第二证据闸都读这份账，
所以这里**只用现有产物里已有的字段推**（glyph_match 候选、align_ref 对位字），不重判、不读库、不读网。

形状（版本 v=1，字段只增不改）::

    {"v": 1, "char": "雲", "channel": "match_ref", "provenance": "match",
     "lib": {"top": "雲", "cov": 0.98, "same": true, "sem": true, "matched_id": "v2:03:6:2:3"},   # 没有候选则无此键
     "ref": {"char": "雲", "op": "equal", "same": true, "sem": true},                               # 没有对位字则无此键
     "classes": ["lib", "ref"],        # 与放行字**精确相同**的证据类（只有 lib、ref 两类；文意／人裁走各自通道，不在此推）
     "sem_classes": ["lib", "ref"],    # 同语义（码位异体）也算的版本
     "pair": {"lib": {"registry": "near", "pairkind": "V"}},   # 放行字≠该路字时的字对类别（登记表／字对关系表）
     "missing": ["no_ref"]}            # 缺哪路的原因：no_cands／no_ref／ref_unreadable／no_char

覆盖口径：放行格（非 `excluded`）都写；`missing` 非空也写。开关 `admit_ledger`（缺省开，写 false 才进参数 dump／指纹）。
"""
from __future__ import annotations

from collections import Counter

from .char_decide_reasons import _align_for_seed, _dump, _same_sem, ref_missing

LEDGER_VERSION = 1


def build_ledger(rec: dict, cands: list | None, matched_id: str | None, ref: str | None, ref_op: str | None,
                 *, ref_unreadable: bool = False, pair_fn=None) -> dict:
    """一个放行格的账。`rec` 是 AdmitRec 的 dict（只读 id／char／channel／provenance）。纯函数。"""
    ch = rec.get("char")
    led: dict = {"v": LEDGER_VERSION, "char": ch, "channel": rec.get("channel"), "provenance": rec.get("provenance") or ""}
    missing: list[str] = []
    classes: list[str] = []
    sem: list[str] = []
    pair: dict = {}
    if not ch:
        missing.append("no_char")
    if cands:
        top, cov = cands[0][0], cands[0][1]
        same = bool(ch) and top == ch
        sm = bool(ch) and _same_sem(ch, top)
        led["lib"] = {"top": top, "cov": cov, "same": same, "sem": sm, "matched_id": matched_id}
        if same:
            classes.append("lib")
        if sm:
            sem.append("lib")
        if ch and not same and pair_fn is not None:
            pair["lib"] = pair_fn(ch, top)
    else:
        missing.append("no_cands")
    if ref and not ref_missing(ref):
        same = bool(ch) and ref == ch
        sm = bool(ch) and _same_sem(ch, ref)
        led["ref"] = {"char": ref, "op": ref_op, "same": same, "sem": sm}
        if same:
            classes.append("ref")
        if sm:
            sem.append("ref")
        if ch and not same and pair_fn is not None:
            pair["ref"] = pair_fn(ch, ref)
    else:
        missing.append("ref_unreadable" if ref_unreadable else "no_ref")
    led["classes"], led["sem_classes"] = classes, sem
    if pair:
        led["pair"] = pair
    if missing:
        led["missing"] = missing
    return led


def _pair_fn():
    try:
        from .glyph_signals import pair_class
    except Exception:       # noqa: BLE001 —— 读不到字对表不拦账
        return None
    return pair_class


def stamp_from_dumps(page_admit, align: dict | None, gm: dict | None) -> Counter:
    """就地给 `page_admit` 里每个放行格写 `evidence["ledger"]`，返回计数（written／missing_*）。不改 admit、char、channel。"""
    n: Counter = Counter()
    align = align or {}
    gm = gm or {}
    ref = {c["id"]: (c.get("align_char"), c.get("align_op")) for c in align.get("chars", [])}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = (c["ref_char"], "coord")
    cand = {c["id"]: (c.get("candidates") or [], c.get("matched_id")) for col in gm.get("columns", []) for c in col.get("chars", [])}
    unreadable = bool(align.get("ref_unreadable")) and align.get("ref_kind") != "none"
    pf = _pair_fn()
    for col in page_admit.columns:
        for rec in col.chars:
            if not rec.admit or "excluded" in (rec.doubts or []):
                continue
            cs, mid = cand.get(rec.id, ([], None))
            r, op = ref.get(rec.id, (None, None))
            d = rec.model_dump(mode="json") if hasattr(rec, "model_dump") else dict(rec)
            led = build_ledger(d, cs, mid, r, op, ref_unreadable=unreadable and not r, pair_fn=pf)
            rec.evidence = {**(rec.evidence or {}), "ledger": led}
            n["written"] += 1
            for m in led.get("missing", []):
                n["missing_" + m] += 1
    return n


def stamp_page(ctx, page: int, page_admit) -> Counter:
    """读本页 align_ref／glyph_match 产物，给放行格写账。"""
    align = _align_for_seed(getattr(page_admit, "alt_cols", None), _dump(ctx, "align_ref", page)) or {}
    return stamp_from_dumps(page_admit, align, _dump(ctx, "glyph_match", page))
