# -*- coding: utf-8 -*-
"""证据计分二期的风险标记（CV0 2026-12-23）。

**ref_only_form**：整理本不能单独证明字形。三条说的是同一件事，合成一条、同一格只算一次（协调者 12-23）：

- U1（CV4 `ref_pair_not_alone`）：放行字＝整理本字 R，库首位 L≠R，(R, L) 是登记过的同对字（形近字组登记表 v2 的字对，含单立字对；
  外加简繁对 `simp_pairs`）→ 字形这一路不撑 R，只剩整理本。康熙04 30 页：多拦 184 格，用户点选证实写错形 137、误拦 7、未知 40，改字 0、人裁 0 变。
- 自动刻例不独立（CV3／CV4 12-23；康熙「為」自我加强 174 格）：库首位＝R，但命中的刻例按来源现算是机器自动入库（`auto`）或 AI 级，
  或 glyph_match 标了 `cand_ref_only`，且第二候选与 R 是登记异体对 → 库首位与整理本其实是一路证据。真源是刻例来源（存量没标记也认），
  `cand_ref_only` 只当缓存。
- 库首位分差太小（协调者 12-23）：库首位＝R、次选是登记异体、分差 <`LIB_TIE_GAP` → 库首位不单独作证（人裁刻例撑着也一样，如史記「擊／撃」）。
- match_ref 只差字形（SJ 史記 24、25 册码位归一 A/B）：同上两种情形之一，不另判。

只管看整理本的放行通道（`REF_CHANNELS`）；人裁、序列定字、文意通道不动；只放→审，不改字。
降下的格疑问码 `ref_only_form`，待审原因按现行规矩（形近字按文意，拿不准挂网站待审）。
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

#: 看整理本的放行通道（CV4 U1 口径＋witness3／ref_lib：协调者 12-23「凡是拿库首位去放行的通道都算」）
REF_CHANNELS = frozenset({"match_ref", "match_replace", "match_ref_weak", "match_margin", "rare_ref", "follow_ref",
                          "match_solo", "witness3", "ref_lib"})


@lru_cache(maxsize=1)
def _pairs() -> tuple[frozenset, frozenset]:
    """(同对字集合, 其中登记成异体的子集)；元素是无序字对 frozenset。读不到登记表 → 空（不拦）。"""
    allp, var = set(), set()
    try:
        from ..groups.near_registry import load
        for g in load().groups.values():
            cs = list(g.chars)
            for i, a in enumerate(cs):
                for b in cs[i + 1:]:
                    if a != b:
                        allp.add(frozenset((a, b)))
                        if g.type == "variant":
                            var.add(frozenset((a, b)))
    except Exception:            # noqa: BLE001
        pass
    try:
        from .seed_admit_lanes import simp_pairs
        for t, s in simp_pairs():
            allp.add(frozenset((t, s)))
    except Exception:            # noqa: BLE001
        pass
    return frozenset(allp), frozenset(var)


#: 库首位与次选（登记异体）分差小于这个数，库首位不单独作证（康熙03 為/爲 6 格 0.001～0.004；iron_near_pair_gap 同值）
LIB_TIE_GAP = 0.005
_NOT_OWN = frozenset({"auto", "ai", "unknown", "voided"})


def _lib_not_own(cell_id: str, ch: str, mid: dict, origins: dict, ref_only: frozenset | None) -> bool:
    """库首位这一路不是独立的字形证据：命中的刻例按来源现算是机器自动入库（`auto`，存量没有标记也认）或 AI 级（`ai`），
    或 glyph_match 标了这字只有 ref_only 刻例（`cand_ref_only`，只是缓存）。来源按 glyph_signals.origin_of 现算：只有 provenance=human 且
    evidence.level=human 才算人裁；旧的 AI 误记人裁（level=ai）、没记 level 的（unknown）、已作废的（voided）都不算独立。读不到来源（没库、没命中刻例 id）不拦，照旧判。"""
    if ref_only and ch in ref_only:
        return True
    return origins.get(mid.get(cell_id)) in _NOT_OWN


def _is_human(rec) -> bool:
    return rec.channel == "human" or (rec.provenance or "").startswith("human")


def ref_only_form_pass(res, align: dict | None, gm: dict | None, origins: dict) -> int:
    """就地把命中 ref_only_form 的放行格降成待审，返回降了几格。`origins`：刻例 id → 来源（`glyph_signals.origin_of`）。"""
    from .seed_admit_common import _demote
    allp, var = _pairs()
    if not allp:
        return 0
    align = align or {}
    ref = {c["id"]: c.get("align_char") for c in align.get("chars", []) if c.get("align_char")}
    for c in align.get("coord") or []:
        if c.get("ref_char") and c["id"] not in ref:
            ref[c["id"]] = c["ref_char"]
    cands, mid, ref_only = {}, {}, {}
    for col in (gm or {}).get("columns", []):
        for c in col.get("chars", []):
            cands[c["id"]] = c.get("candidates") or []
            if c.get("cand_ref_only"):
                ref_only[c["id"]] = frozenset(c["cand_ref_only"])
            if c.get("matched_id"):
                mid[c["id"]] = c["matched_id"]
    n = 0
    for col in res.columns or []:
        for rec in col.chars or []:
            if not rec.admit or _is_human(rec) or rec.channel not in REF_CHANNELS or "excluded" in (rec.doubts or []):
                continue
            r = ref.get(rec.id)
            cs = cands.get(rec.id) or []
            if not r or rec.char != r or not cs:
                continue
            top = cs[0][0]
            second = cs[1][0] if len(cs) > 1 else None
            sec_var = second is not None and frozenset((r, second)) in var
            why = None
            if top != r and frozenset((r, top)) in allp:
                why = "lib_other_form"                 # U1：库首位是同对的另一形
            elif top == r and sec_var and _lib_not_own(rec.id, r, mid, origins, ref_only.get(rec.id)):
                why = "auto_exemplar"                  # 库首位靠自动／ref_only 刻例撑着，次选是登记异体
            elif top == r and sec_var and float(cs[0][1]) - float(cs[1][1]) < LIB_TIE_GAP:
                why = "lib_tie"                        # 库首位与次选登记异体分差太小：切字差一点就换首位，不单独作证
            if why is None:
                continue
            _demote(rec, "ref_only_form")
            rec.admit, rec.channel = False, None
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ref_only_form"]))
            rec.evidence = {**(rec.evidence or {}), "ref_only_form": {"why": why, "ref": r, "lib": top}}
            n += 1
    return n


def count_why(res) -> Counter:
    return Counter(((r.evidence or {}).get("ref_only_form") or {}).get("why")
                   for col in res.columns or [] for r in col.chars or [] if (r.evidence or {}).get("ref_only_form"))
