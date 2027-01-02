"""C1 进库准入（`seed_admit`）的整理本／无参照放行通道与降审护栏各遍（CV4 整理 PR3c 2026-11-26 从 seed_admit.py 原样搬来）。

次序仍由 `seed_admit.SeedAdmitStep._run_page` 定，**改次序＝改产物**。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
from .seed_admit_cell_state import SEG_BOX_CRITERIA  # noqa: F401  2026-11-28 搬到 cell_state；seed_admit_params 的 seg_box_check 校验仍从这里取

from .seed_admit_params import SeedAdmitParams  # noqa: F401  注解用

import re
from ..core.step import RunContext
from ..utils.gap import GAP_CHARS, is_gap
from ..utils.ji_yi_si import FAMILY as _JYS
from ..clustering.col_order import sort_cols
from .seed_admit_params import _RARE_REF_COORD_MIN_COV, _SEAL_LIB_COV
from .seed_admit_pick import _ref_ctx_carved, _witness3_near_pair_hold, _witness3_top_oppose
from .seed_admit_common import (  # noqa: F401
    REFERENCE_TRUST_COV,
    REFERENCE_TRUST_GAP,
    REFERENCE_TRUST_TOPK_GAP,
    _LANE_GARBLE,
    _LANE_HARD,
    _LANE_R1_CLASSES,
    _LANE_REF_REVIEW,
    _REF_LIB_COORD_DOUBTS,
    _REF_LIB_COORD_SKIP,
    _RivalFacts,
    _SEEN_HARD,
    _VIS_RULING_HARD,
    _blind_ref_behind,
    _coord_codepoint_norm,
    _demote,
    _direct_variant_edge,
    _fold_hold,
    _group_img_dissent,
    _hard_blocked,
    unknown_guard,
    _irregular_ref_gap,
    _is_agree_same,
    _is_consensus_same,
    _is_han,
    _is_hanzi,
    _lane_class,
    _lane_variant_rank,
    _log,
    _parse_carved_pairs,
    _parse_follow_ref,
    _parse_follow_ref_seen,
    _parse_pua_rules,
    _rare_ref_coord_ok,
    _rare_ref_nf_ok,
    _raw_same_char,
    _seal_lib_same,
    _seal_page_shifted,
    _seal_variant_norm,
    _shape_first_lib,
    _shape_first_ok,
    _unbound_shifted, _pinned_char
)



_JP_NEW: frozenset | None = None


def jp_new_forms() -> frozenset:
    """日本新字体集（`config/dicts/jp_shinjitai.tsv` 第二列，取自 OpenCC JPVariants）。`follow_ref_variants` 遇参校字是新字体一律不照录；
    本格字是新字体、参校本只到 mid 档（没开 `reference_trust`）也不照录：这类对子刻本两形都有、字形库分得开，mid 档参校本录入常归一成
    一边（脉经 SBCK 把刻本 𨵿 录成 関、刻本 収 录成 收），照录反把对的改坏（CV0 2026-11-29，MJ 看图 6 格）。high／very_high
    （史記 隠→隱）照旧照录。"""
    global _JP_NEW
    if _JP_NEW is None:
        p = cv_root() / "config" / "dicts" / "jp_shinjitai.tsv"
        rows = [ln.split("\t") for ln in p.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
        _JP_NEW = frozenset(r[1].strip() for r in rows if len(r) >= 2 and r[1].strip() and r[1].strip() != r[0].strip())
    return _JP_NEW

_SIMP: frozenset | None = None
_SIMP_SRC = frozenset({"cjkvi-simplified", "hydzd", "unihan:kSimplifiedVariant", "unihan:kTraditionalVariant"})


def simp_pairs() -> frozenset:
    """简繁对 `{(繁, 简)}`：`config/hanzi/core/edges.tsv` 里 relation=simp、且至少两个来源（cjkvi-simplified／hydzd／unihan 简繁）都给了的行。
    `follow_ref_skip_simplified` 用：整理本字是本格字的简体，就不照录（脉经 2:28:11:7a 雖→虽，CV4 2026-11-29，MJ 定方案 a）。"""
    global _SIMP
    if _SIMP is None:
        p = cv_root() / "config" / "hanzi" / "core" / "edges.tsv"
        src: dict = {}
        for ln in p.read_text(encoding="utf-8").splitlines():
            t = ln.split("\t")
            if len(t) > 4 and t[2] == "simp" and t[4] in _SIMP_SRC and t[0] != t[1]:
                src.setdefault((t[0], t[1]), set()).add(t[4])
        _SIMP = frozenset(k for k, v in src.items() if len(v) >= 2)
    return _SIMP


def _wenyi_ref_vs_lib(lib: str | None, ref: str | None) -> bool:
    """整理本字 `ref` 是文意组字（日曰、千干、未末、戍戌、汨汩、冑胄；己已巳在 `_JYS` 另管），而库首位 `lib` 不是它：
    库认的是别的字（12-22 实测多为同形的第三个字，如 目→日／曰、戊→戍／戌、泗→汨／汩，也有同组另一字如 干→千）。"""
    if not lib or not ref or lib == ref:
        return False
    from ..groups import wenyi as _wy
    return ref in _wy.chars()


def rare_emb_variant(ref: str, rare_emb: dict | None, are_variants, margin: float, folded=frozenset()) -> dict | None:
    """`rare_ref_variant_hold` 的判官：5-b emb 分里整理本字 `ref` 的登记异体 `o` 分 ≥ `ref` 分 − margin → 命中（返回证据），否则 None。
    `folded`：本书码位表里互指的字对集合（`frozenset({(a, b)…})`，已归一的不拦）。"""
    if not rare_emb or ref not in rare_emb:
        return None
    rs = rare_emb[ref]
    best = None
    for o, sc in rare_emb.items():
        if o == ref or (o, ref) in folded or (ref, o) in folded or not are_variants(o, ref):
            continue
        if sc >= rs - margin and (best is None or sc > best[1]):
            best = (o, sc)
    if best is None:
        return None
    return {"lane": "rare_ref", "why": "variant_emb", "ref": ref, "variant": best[0],
            "ref_score": rs, "variant_score": best[1]}


def rare_ref_decide(*, doubts, guard, verdict, lib_char, lib_top, ref, op, rare_top, are_variants,
                    allow_near_form: bool = False, wenyi_hold: bool = False,
                    rare_emb: dict | None = None, variant_margin: float | None = None,
                    folded=frozenset()) -> str | None:
    """规则 A（`SeedAdmitParams.rare_ref`）的判据，纯函数（离线评测与线上共用）。→ 放行字（=整理本字）或 None。

    `lib_char`：库判 same 时的字（否则 None）；`lib_top`：库首位（same 取 char，否则候选第一名）；
    `rare_top`：5-b 首位；`are_variants(a, b)`：两字有无直接异体关系。"""
    if op != "replace" or not ref or ref in _JYS or not rare_top or rare_top != ref:
        return None
    if _hard_blocked(doubts, guard, allow_near_form):
        return None
    if verdict == "same" and lib_char and lib_char != ref:
        return None                       # 库明确认成了别的字
    if lib_top and lib_top != ref and are_variants(lib_top, ref):
        return None                       # 库首位是整理本字的异体：形取谁说不准，留给人
    if wenyi_hold and _wenyi_ref_vs_lib(lib_top, ref):
        return None                       # 放的是文意组字（日曰、千干…）而库首位不是它：整理本＋5-b 同向对文意组不算独立证据，按上下文判，留待审走 3a（`rare_ref_wenyi_hold`）
    if variant_margin is not None and rare_emb_variant(ref, rare_emb, are_variants, variant_margin, folded):
        return None                       # 5-b emb 分里整理本字的登记异体不低于它：刻形更像异体，整理本字不能代刻形（康熙 03 尙→尚，`rare_ref_variant_hold`）
    return ref


def _rare_ref_pass(out: list, mmap: dict, amap: dict, rtop: dict,
                   coord: dict[str, str] | None = None, variant_topk: int = 3,
                   keep_ref_review: bool = False, nf: tuple | None = None,
                   coord_min_cov: float = _RARE_REF_COORD_MIN_COV, group_top_ok: bool = False,
                   wenyi_hold: bool = False, emb: dict | None = None, variant_margin: float | None = None,
                   folded=frozenset(), top_oppose: tuple | None = None) -> int:
    """规则 A 放行通道 `rare_ref`：只把**仍待审**的格升为放行，不改任何已放行格。→ 升级格数。

    `coord` 不给：只看现役对位（`amap`）里的格。`coord` 给了（`rare_ref_coord`，排在审路之后另跑一遍）：
    只看现役对位里**没有**的格，拿坐标对位字当整理本字（护栏见 `_rare_ref_coord_ok`）。
    `keep_ref_review`（＝`lane_keep_ref_review`）：护栏拿整理本字拦下的格（`_LANE_REF_REVIEW`）不按整理本字放回，
    同审路（vol18:115:6:3 刻「本」、整理本与 5-b 都作「木」、字组文意判「本」，旧版 rare_ref 放成「木」）。"""
    from ..variants import look_alike as are_variants   # C 对也拦（字对关系表删了 C 边，护栏不能跟着松）
    group_chars: frozenset[str] = frozenset()
    if coord:
        from ..groups.registry import GROUPS
        group_chars = frozenset(c for g in GROUPS.values() for c in g.members)
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            if keep_ref_review and set(rec.doubts or []) & _LANE_REF_REVIEW:
                continue
            m = mmap.get(rec.id)
            al = amap.get(rec.id)
            top5 = rtop.get(rec.id)
            if m is None or not top5:
                continue
            lib_top = (m.char if m.verdict == "same" and m.char
                       else (m.candidates[0][0] if m.candidates else None))
            via = None
            if coord is not None:
                if al is not None:
                    continue
                co = coord.get(rec.id)
                if not co or not _rare_ref_coord_ok(co, lib_top, list(m.candidates or []), rec.doubts,
                                                    variant_topk, are_variants, group_chars, m.cov, coord_min_cov,
                                                    group_top_ok):
                    continue
                al, via = (co, "replace"), "coord"      # 坐标对位字与库首位不同才有意义，按 replace 段判
            elif al is None:
                continue
            nf_ok = bool(nf and via == "coord" and _rare_ref_nf_ok(
                al[0], list(m.candidates or []), nf[0].get(al[0], 0), nf[1], nf[2], are_variants, nf[3]))
            ch = rare_ref_decide(doubts=rec.doubts, guard=m.guard, verdict=m.verdict,
                                 lib_char=m.char if m.verdict == "same" else None, lib_top=lib_top,
                                 ref=al[0], op=al[1], rare_top=top5[0], are_variants=are_variants,
                                 allow_near_form=nf_ok, wenyi_hold=wenyi_hold,
                                 rare_emb=(emb or {}).get(rec.id), variant_margin=variant_margin, folded=folded)
            if ch is None and variant_margin is not None and (vk := rare_emb_variant(
                    al[0], (emb or {}).get(rec.id), are_variants, variant_margin, folded)) and rare_ref_decide(
                    doubts=rec.doubts, guard=m.guard, verdict=m.verdict,
                    lib_char=m.char if m.verdict == "same" else None, lib_top=lib_top, ref=al[0], op=al[1],
                    rare_top=top5[0], are_variants=are_variants, allow_near_form=nf_ok, wenyi_hold=wenyi_hold):
                rec.evidence = {**rec.evidence, "lane_skip": vk}      # 只记「仅因这一闸留审」的格（其余闸照旧不留痕）
                continue
            if ch is None or _fold_hold(rec, ch) or _rare_ref_top_oppose(rec, ch, m, top_oppose):
                continue
            nf_used = nf_ok and "near_form" in (rec.doubts or [])
            rec.admit, rec.channel, rec.provenance, rec.char = True, "rare_ref", "rare_ref", ch
            rec.doubts = []
            rec.evidence = {**rec.evidence, "rare_ref": {
                "rare": top5[0], "ref": al[0], "lib": lib_top, "cov": m.cov, **({"via": via} if via else {}),
                **({"near_form_relaxed": True} if nf_used else {})}}
            n += 1
    return n


def _rare_ref_top_oppose(rec, ch: str, m, top_oppose: tuple | None) -> bool:
    """`rare_ref_top_oppose_hold`：`rare_ref` 要放整理本字 `ch`、字形库高把握另认一字且不支持 `ch` → True（留待审）。
    判官与门槛同 `witness3_top_oppose_hold`；`top_oppose`＝`(cov, gap, vmap)`，None＝关。"""
    if not top_oppose:
        return False
    cov, gap, vmap = top_oppose
    hit = _witness3_top_oppose(ch, m, cov, gap, vmap)
    if hit is None:
        return False
    rec.evidence = {**(rec.evidence or {}), "lane_skip": {"lane": "rare_ref", "why": "top_oppose", **hit}}
    return True


def rare_sparse_decide(*, ref: str | None, cands: list, n_lib: int, doubts, guard, verdict, lib_char, lib_top,
                       max_n: int, lead_min: float, variant: bool, are_variants,
                       group_chars: frozenset = frozenset()) -> tuple[str, float] | None:
    """规则 A 少刻例支（`SeedAdmitParams.rare_ref_sparse`）的判据，纯函数。`cands`＝5-b 候选 [(字, 分, 来源)…]，按融合名次。
    → (放行字＝整理本字, 领先量) 或 None。"""
    if not ref or is_gap(ref) or ref in _JYS or not _is_hanzi(ref) or not cands:
        return None
    if n_lib > max_n:
        return None
    if _hard_blocked(doubts or [], guard):
        return None
    if verdict == "same" and lib_char and lib_char != ref:
        return None
    if ref in group_chars or (lib_top and lib_top in group_chars):
        return None
    if any(isinstance(d, str) and d.startswith(("group_flow", "shadow_veto")) for d in doubts or ()):
        return None

    def mine(c: str) -> bool:
        return c == ref or bool(variant and ord(ref) >= 0x20000 and c and are_variants(ref, c))

    top_c, top_s, top_src = cands[0]
    if not mine(top_c):
        return None
    rivals = [sc for c, sc, src in cands[1:] if src == top_src and not mine(c)]
    if not rivals:
        return None                       # 没有同来源的对手：领先量说不清，不放
    lead = float(top_s) - max(float(x) for x in rivals)
    return (ref, round(lead, 4)) if lead >= lead_min else None


def _rare_ref_sparse_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, rare, coord: dict[str, str],
                          keben: dict[str, int], top_oppose: tuple | None = None) -> int:
    """规则 A 少刻例支：只把**仍待审**的格升为放行。→ 升级格数。见 `SeedAdmitParams.rare_ref_sparse`。"""
    if rare is None:
        return 0
    from ..groups.registry import GROUPS
    from ..variants import are_variants
    group_chars = frozenset(c for g in GROUPS.values() for c in g.members)
    rmap = {r.id: [(c.char, c.score, getattr(c, "font", None)) for c in r.candidates if c.char]
            for cc in rare.columns for r in cc.chars}
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            if set(rec.doubts or []) & _LANE_REF_REVIEW:
                continue                  # 同规则 A：护栏拿整理本字拦下的格不按整理本字放回
            m = mmap.get(rec.id)
            cands = rmap.get(rec.id)
            if m is None or not cands:
                continue
            al = amap.get(rec.id)
            ref, via = (al[0], "sparse") if al is not None else (coord.get(rec.id), "sparse_coord")
            lib_top = m.char if m.verdict == "same" and m.char else (m.candidates[0][0] if m.candidates else None)
            got = rare_sparse_decide(ref=ref, cands=cands, n_lib=keben.get(ref or "", 0), doubts=rec.doubts,
                                     guard=m.guard, verdict=m.verdict, lib_char=m.char if m.verdict == "same" else None,
                                     lib_top=lib_top, max_n=p.rare_ref_sparse_max_n, lead_min=p.rare_ref_sparse_lead,
                                     variant=True, are_variants=are_variants, group_chars=group_chars)
            if got is None:
                continue
            ch, lead = got
            if _fold_hold(rec, ch) or _rare_ref_top_oppose(rec, ch, m, top_oppose):
                continue
            rec.admit, rec.channel, rec.provenance, rec.char = True, "rare_ref", "rare_ref", ch
            rec.doubts = []
            rec.evidence = {**rec.evidence, "rare_ref": {
                "rare": cands[0][0], "ref": ch, "lib": lib_top, "cov": m.cov, "via": via, "lead": lead,
                "n_lib": keben.get(ch, 0)}}
            n += 1
    return n


def solo_5b_decide(*, cands: list, rare_top: str | None, n_lib: dict | int, doubts, guard, cov_min: float,
                   gap_min: float, min_n: int, are_variants, group_chars, near_form_chars,
                   same_char: str | None = None, cov_min_same: float | None = None) -> tuple[str, float, float] | None:
    """`SeedAdmitParams.solo_5b_cov` 的判据，纯函数（离线评测与线上共用）。`cands`：库候选 [(字, cov)]；
    `n_lib`：刻例数表（字→例数）或库首位的例数。→ (放行字, cov, gap) 或 None。"""
    if not cands or not rare_top:
        return None
    ranked = sorted(cands, key=lambda t: -t[1])
    top, cov1 = ranked[0]
    if cov_min_same is not None and same_char is not None and same_char == top:
        cov_min = min(cov_min, cov_min_same)      # 库已判 same 的格降一档（solo_5b_same_cov）
    if (not top or is_gap(top) or top in _JYS or not _is_hanzi(top) or top in group_chars
            or top in near_form_chars or float(cov1) < cov_min):
        return None
    if guard is not None or _hard_blocked(doubts or [], guard):
        return None
    if len(ranked) > 1 and ranked[1][0] in near_form_chars:
        return None

    def same(c: str) -> bool:
        return c == top or bool(are_variants(c, top))

    if not same(rare_top):
        return None
    n = n_lib.get(top, 0) if isinstance(n_lib, dict) else int(n_lib)
    if n < min_n:
        return None
    rivals = [float(v) for c, v in ranked[1:] if c and not same(c)]
    gap = float(cov1) - (max(rivals) if rivals else 0.0)
    if gap < gap_min:
        return None
    return top, float(cov1), round(gap, 4)


def _solo_5b_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, rare, coord: dict[str, str],
                  keben: dict[str, int],
                  mmap_raw: dict | None = None, lacuna_only: bool = False, cand=None) -> int:
    """无参照格「库首位＋5-b 作证」：只把**仍待审**、无任何整理本对位的格升为放行。→ 升级格数。见 `SeedAdmitParams.solo_5b_cov`。

    `mmap_raw`：`consensus_fallback` 退档前的 glyph_match 记录。无参照格没有整理本字，共识升档的 same
    一律被退回 unsure，`solo_5b_same_cov` 要认的正是这批「库原判 same」，所以按退档前的记录看。
    `lacuna_only`：本页有参校本且 `solo_5b_scope=no_ref`，只放坐标对位为缺字（`GAP_CHARS`）的格。
    `cand`：3c `glyph_candidate` 产物（`read_3c` 开时由调用方传，此时 `rare` 传 None）：「按图首位」取 3c 余弦首位，其余不变（A7）。"""
    if rare is None and cand is None:
        return 0
    from ..clustering.seeding import NEAR_FORM_CHARS
    from ..groups.registry import GROUPS
    from ..variants import are_variants
    group_chars = frozenset(c for g in GROUPS.values() for c in g.members)
    if cand is not None:
        from .align_ref import cand_topk_map
        rmap = {k: v[0] for k, v in cand_topk_map(cand, 1).items() if v}
    else:
        rmap = {r.id: r.candidates[0].char for cc in rare.columns for r in cc.chars if r.candidates and r.candidates[0].char}
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            if rec.id in amap or (coord.get(rec.id) or "") not in ("", *GAP_CHARS):
                continue                  # 有整理本对位的格归别的通道
            if lacuna_only and (coord.get(rec.id) or "") not in GAP_CHARS:
                continue                  # solo_5b_scope=no_ref：有参校本的页上只放参校本标了缺字的位
            m = mmap.get(rec.id)
            if m is None or not m.candidates:
                continue
            got = solo_5b_decide(cands=list(m.candidates), rare_top=rmap.get(rec.id), n_lib=keben,
                                 doubts=rec.doubts, guard=m.guard, cov_min=p.solo_5b_cov, gap_min=p.solo_5b_gap,
                                 min_n=p.solo_5b_min_n, are_variants=are_variants, group_chars=group_chars,
                                 near_form_chars=NEAR_FORM_CHARS,
                                 same_char=_raw_same_char(m, mmap_raw),
                                 cov_min_same=p.solo_5b_same_cov)
            if got is None:
                continue
            ch, cov1, gap = got
            rec.admit, rec.channel, rec.provenance, rec.char = True, "match_solo_5b", "match_solo_5b", ch
            rec.doubts = []
            # 无参照页放行的格不进字形库（C4 不自喂）：入库会抬高同字的刻例数与 cov，错标越放越笃定
            rec.evidence = {**rec.evidence, "no_glyph_lib": True, "solo_5b": {
                "lib": ch, "cov": round(cov1, 4), "gap": gap, "rare": rmap.get(rec.id), "n_trusted": keben.get(ch, 0)}}
            n += 1
    return n


def consensus_lib_decide(*, raw, doubts, cov_min: float, group_review: bool = False) -> str | None:
    """`SeedAdmitParams.consensus_lib_cov` 的判据，纯函数。`raw`：共识退档前的 glyph_match 记录；
    `group_review`：形近字组已判留审（如 一/二 组弃权，f4 027:154:6:1 是黑条）→ 不放。
    不要求整理本字＝库字：f4 实放 81 格里 55 格整理本是别字（剌/刺、寖/寢 等整理本错）、23 格无整理本字，看图都是库对。→ 放行字或 None。"""
    if group_review:
        return None
    if raw is None or not _is_consensus_same(raw) or not raw.char or not raw.candidates:
        return None
    top, cov1 = max(raw.candidates, key=lambda t: t[1])
    ch = raw.char
    if top != ch or float(cov1) < cov_min or float(raw.cov or 0.0) < cov_min:
        return None
    if is_gap(ch) or ch in _JYS or not _is_hanzi(ch):
        return None
    if raw.guard is not None or _hard_blocked(doubts or [], raw.guard):
        return None
    return ch


def agree_admit_decide(*, raw, doubts, ref: str | None, cov_min: float = 0.98, group_review: bool = False) -> str | None:
    """`SeedAdmitParams.agree_admit` 的判据，纯函数。`raw`：agree 退档前的 glyph_match 记录。→ 放行字或 None。
    与 `consensus_lib_decide` 同护栏，另加：有整理本字时必须与库字一致（agree 的一致度是库内证据，不替整理本错字背书）。"""
    if group_review or raw is None or not _is_agree_same(raw) or not raw.char or not raw.candidates:
        return None
    top, cov1 = max(raw.candidates, key=lambda t: t[1])
    ch = raw.char
    if top != ch or float(cov1) < cov_min or float(raw.cov or 0.0) < cov_min:
        return None
    if is_gap(ch) or ch in _JYS or not _is_hanzi(ch):
        return None
    if ref and ref != ch:
        return None
    if raw.guard is not None or _hard_blocked(doubts or [], raw.guard):
        return None
    return ch


def _agree_admit_pass(p: "SeedAdmitParams", out: list, mmap_raw: dict, amap: dict | None = None,
                      coord: dict | None = None) -> int:
    """一致度升档 same 的库字放行：只把**仍待审**的格升为放行。→ 升级格数。见 `SeedAdmitParams.agree_admit`。"""
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            raw = mmap_raw.get(rec.id)
            ref = ((amap or {}).get(rec.id) or (None, None))[0] or (coord or {}).get(rec.id)
            grp = (rec.evidence or {}).get("group")
            ch = agree_admit_decide(raw=raw, doubts=rec.doubts, ref=ref,
                                    group_review=isinstance(grp, dict) and grp.get("decision") == "review")
            if ch is None:
                continue
            rec.admit, rec.channel, rec.provenance, rec.char = True, "agree_admit", "agree_admit", ch
            rec.doubts = []
            rec.evidence = {**rec.evidence, "no_glyph_lib": True, "agree_admit": {
                "lib": ch, "ref": ref, "cov": round(float(raw.cov or 0.0), 4), "via": raw.via}}
            n += 1
    return n


def _consensus_lib_pass(p: "SeedAdmitParams", out: list, mmap_raw: dict, amap: dict | None = None,
                        coord: dict | None = None) -> int:
    """共识升档 same 的库字放行：只把**仍待审**的格升为放行。→ 升级格数。见 `SeedAdmitParams.consensus_lib_cov`。"""
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            raw = mmap_raw.get(rec.id)
            ref = ((amap or {}).get(rec.id) or (None, None))[0] or (coord or {}).get(rec.id)
            grp = (rec.evidence or {}).get("group")
            ch = consensus_lib_decide(raw=raw, doubts=rec.doubts, cov_min=p.consensus_lib_cov,
                                      group_review=isinstance(grp, dict) and grp.get("decision") == "review")
            if ch is None:
                continue
            rec.admit, rec.channel, rec.provenance, rec.char = True, "consensus_lib", "consensus_lib", ch
            rec.doubts = []
            rec.evidence = {**rec.evidence, "no_glyph_lib": True, "consensus_lib": {
                "lib": ch, "ref": ref, "cov": round(float(raw.cov or 0.0), 4), "via": raw.via}}
            n += 1
    return n


def ref_lib_5b_veto_decide(char: str, rare: list, score: float, lead: float) -> tuple[str, float, float] | None:
    """`SeedAdmitParams.ref_lib_5b_veto` 的判据，纯函数。`rare`：5-b 候选 [(字, 分)]（5-b 原序）。
    → (5-b 首位, 分, 领先量)＝要否决；None＝不否决。"""
    if not rare or not char:
        return None
    r0, s0 = rare[0][0], float(rare[0][1])
    if not r0 or r0 == char or is_gap(r0) or not _is_hanzi(r0) or s0 < score:
        return None
    ld = s0 - max((float(s) for d, s in rare[1:] if d != r0), default=0.0)
    return (r0, round(s0, 4), round(ld, 4)) if ld >= lead else None


def _ref_lib_5b_veto_pass(p: "SeedAdmitParams", out: list, rare) -> int:
    """`ref_lib` 放行格里 5-b 明确偏向别的字的退回人审。→ 退回格数。见 `SeedAdmitParams.ref_lib_5b_veto`。"""
    if rare is None:
        return 0
    rlist = {r.id: [(x.char, x.score) for x in r.candidates] for cc in rare.columns for r in cc.chars if r.candidates}
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or rec.channel != "ref_lib":
                continue
            got = ref_lib_5b_veto_decide(rec.char, rlist.get(rec.id) or [], p.ref_lib_5b_veto, p.ref_lib_5b_veto_lead)
            if got is None:
                continue
            r0, s0, ld = got
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = [*(rec.doubts or []), "ref_lib_5b_veto"]
            rec.evidence = {**rec.evidence, "ref_lib_5b_veto": {"rare": r0, "score": s0, "lead": ld}}
            n += 1
    return n


def _human_unbound_pass(ctx: RunContext, page: int, out: list, lost: dict,
                        amap: dict | None = None) -> int:
    """人裁绑丢闸（只降级，放在所有通道与各遍之后）。→ 降级格数。见 `SeedAdmitParams.human_unbound_review`。

    `lost`：`{原编号: {"char", "status", "event", ...}}`，绑定后不采信的人裁。本格放行的字与人裁不同 →
    退回待审；相同 → 照常放行。两种都在 evidence 上挂 `human_unbound`，没放行的格也挂（给审的人看旧裁决）。"""
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            h = lost.get(rec.id)
            conflict = bool(h and h.get("conflict"))      # 格人裁与库里人裁刻例字不同（`seed_admit_prep` human_conflict）：库刻例走 human 通道的也降
            if h is None or ((rec.provenance == "human" or rec.channel == "human") and not conflict):
                continue
            rec.evidence = {**(rec.evidence or {}),
                            "human_unbound": {k: h.get(k) for k in ("char", "status", "event", "other") if h.get(k) is not None}}
            if conflict and rec.char == h.get("char"):         # 现役字就是格人裁字：证据里「人裁字」写库刻例那个（原因表按「人裁字≠现役字」认 human_unbound）
                rec.evidence["human_unbound"].update(char=h.get("other"), other=h.get("char"))
            sh = _unbound_shifted(rec, h, amap) if (amap and rec.admit and not conflict) else None
            if sh is not None:
                rec.evidence["human_unbound"]["shift_ok"] = sh
                continue
            if rec.admit and (conflict or rec.char != h.get("char")):
                _demote(rec, "human_unbound")
                hits.append(f"{rec.id} 人裁「{h.get('char')}」/放行「{rec.char}」({h.get('status')})")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["human_unbound"]))
                n += 1
    if hits:
        _log.warning("seed_admit p%s: %d 格人裁绑丢、机器放行了别的字，已退回待审：%s",
                     page, len(hits), "；".join(hits))
        ctx.log(f"⚠ seed_admit p{page}: 人裁绑丢 {len(hits)} 格，机器放行的字与人裁不同，已退回待审"
                f"（doubt human_unbound）：{'；'.join(hits)}")
    return n


def _ai_veto_pass(ctx: RunContext, page: int, out: list, cells: dict) -> int:
    """AI 判「不对」否决闸（只降级，CV4 2026-12-21，字貫册3 单横错放：AI 整列复核判 63 格不是字仍放行）。→ 降级格数。

    `cells`：`human_chars(ai_veto=…)` 记的格 `{现格号: {"event", "ts", "shape", "why", "prev", "orig"}}`——同格最新一条是
    level=ai 的 `confirm v=not_a_char`（模型看图判这格不是字，`shape` 是被否的字），其后没有更晚的钉／人裁。
    这格机器放行的一律退回待审：`doubts` 记 `vision_flag`（待审原因归 X02「看图觉得不对」，不新增原因码）与 `ai_not_a_char`，
    `evidence.ai_not_a_char` 挂事件号、被否字、AI 给的理由。**不当人裁、不进排除名单**：AI 判错了，人审能放回；
    没放行的格也记疑问码（待审原因才读得到）。人裁过的格（channel／provenance=human）与排除名单上的格不动。"""
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            h = cells.get(rec.id)
            if h is not None and h.get("u_unverified"):     # 编号核不了的裁定：只记，不降级
                rec.evidence = {**(rec.evidence or {}), "u_unverified": h["u_unverified"]}
                continue
            if h is None or rec.provenance == "human" or rec.channel == "human" or "excluded" in (rec.doubts or []):
                continue
            stale = bool(h.get("stale_cut"))        # 过期的切分类旧票（`feedback/stale_cut.py`），不是 AI 否决
            conflict = h.get("why") in ("u_conflict", "u_unverifiable")  # 票上的 u 不是（或核不了是不是）这格的 u（`feedback/bindings._u_check`）
            tag = h["why"] if conflict else "stale_cut_vote" if stale else "ai_not_a_char"
            rec.evidence = {**(rec.evidence or {}), tag: {k: h.get(k) for k in ("event", "shape", "why", "later", "prev", "ticket_u", "cell_u")
                                                     if h.get(k)}}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + (["human_unbound"] if conflict else ["seg_defect"] if stale else ["vision_flag", "ai_not_a_char"])))
            if rec.admit:
                _demote(rec, tag)
                hits.append(f"{rec.id}「{rec.char}」")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: AI 判不对 {len(hits)} 格退回待审（doubt vision_flag／ai_not_a_char）：{'；'.join(hits)}")
    return n


def _near_pair_noref_pass(ctx: RunContext, page: int, out: list, amap: dict, pairs: frozenset) -> int:
    """差一横字对无参照闸（只降级，CV4 2026-12-22，CV3 15:31Z 量数；`SeedAdmitParams.near_pair_noref_hold`，缺省开）。→ 降级格数。

    已放行、**通道 iron**、非人裁、**这格没有整理本对位字**（`amap` 无对位）、放行字属 `pairs`（`iron_near_pair_pairs`：氏氐、木本、正止、末未）的格退回待审
    （CV0 2026-12-22 18:44Z 定只管 iron）。依据：这几对字形只差一横，库匹配分不开；康熙宋体细横被入库清边吃掉，库里正／氐／本当主，iron 无整理本时一路放错——
    原图加整列文意逐格核，康熙03/04 iron 命中 14 格全是错放；context／match_solo 命中 9 格全放对（03:43:1:17a 止等），所以不管非 iron。人裁、人钉不动。
    待审原因沿用 near_form_guard，疑问码 `iron_near_pair`（不新增原因码），`evidence.iron_near_pair={partner, noref: True}`。"""
    n = 0
    hits: list[str] = []
    chars = {c for q in pairs for c in q}
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or rec.provenance == "human" or rec.channel != "iron" or rec.char not in chars:
                continue
            if (amap.get(rec.id) or (None,))[0]:
                continue
            partner = next((c for q in pairs if rec.char in q for c in q if c != rec.char), "")
            rec.evidence = {**(rec.evidence or {}), "iron_near_pair": {"partner": partner, "gap": None, "ref": None, "noref": True}}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["iron_near_pair"]))
            _demote(rec, "iron_near_pair")
            hits.append(f"{rec.id}「{rec.char}」≈「{partner}」")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 差一横字对无整理本对位 {len(hits)} 格退回待审（doubt iron_near_pair）：{'；'.join(hits)}")
    return n

def _iron_noref_pass(ctx: RunContext, page: int, out: list, amap: dict, coord_refs: dict) -> int:
    """铁证单证据闸（只降级，CV0 2026-12-29；`SeedAdmitParams.iron_noref_hold`，缺省开）。→ 降级格数。

    已放行、通道 `iron`、非人裁、整理本没有对位字的格，坐标对位字也不是放行字 → 退回待审（疑问码 `iron_noref`）。
    这样的格只有字库比对一条证据。盲看 44 格错 7（手当子、人当亼、下当卜等，多是库里没有这个字形，拿最像的顶上）。
    文意步在这类格上几乎都弃权，顶不了第二证据。"""
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or rec.provenance == "human" or rec.channel != "iron":
                continue
            if (amap.get(rec.id) or (None,))[0] or coord_refs.get(rec.id) == rec.char:
                continue
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["iron_noref"]))
            _demote(rec, "iron_noref")
            hits.append(f"{rec.id}「{rec.char}」")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 铁证无整理本对位、无第二证据 {len(hits)} 格退回待审（doubt iron_noref）：{'；'.join(hits)}")
    return n


def _group_flow_variant_weak_pass(ctx: RunContext, page: int, out: list, amap: dict, margin: float) -> int:
    """字组放行（`group_flow`）的异体弱证据闸（只降级，CV4 2026-12-22，脉经1 1:5:6:12 原图刻「敘」被放成「叙」；`SeedAdmitParams.group_flow_variant_weak_margin`，缺省 0.10，0 关）。→ 降级格数。

    已放行、通道 `group_flow`、非人裁的格：放行字在字组里另有**登记异体**伴字（`is_variant_pair`）、整理本对位字不是放行字（没有对位或对位成别的字）、
    且字组里**撑放行字的解法**（`evidence.group.solvers` 里 `char==放行字`）给的 margin 全部 <`margin`（ids 笔画解分差太小＝分不出两个异体）→ 退回待审（疑问码
    `iron_near_pair`、原因 near_form_guard，不新增原因码，`evidence.iron_near_pair={weak_group:True, partner, margin, ref}`）。
    整理本对位字＝放行字的不动；没有任何 margin 数的（freq 表、ctx 强证据）不动。回放：4 格（全唐文 092:160:3:9、111:41:4:11、脉经 6:23:12:13、脉经1 1:5:6:12），
    438 个 group_flow 异体放行（本机已有包）里别的撑字 margin 都 ≥0.10。"""
    from ..groups import near_registry as _nr
    from .seed_admit_pick import is_variant_pair
    in_near = _nr.load().in_near_group          # 形近组里夹着的异体对（愼慎 等）不在这道闸量过的范围里
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or rec.channel != "group_flow" or rec.provenance == "human" or not rec.char or getattr(rec, "sub", None):
                continue
            g = (rec.evidence or {}).get("group") or {}
            partners = [c for c in (g.get("members") or "") if c != rec.char and is_variant_pair(rec.char, c) and not in_near(rec.char, c)]
            if not partners:
                continue
            ms = [sv.get("margin") for sv in g.get("solvers") or () if sv.get("char") == rec.char and sv.get("margin") is not None]
            if not ms or max(ms) >= margin:
                continue
            ref = (amap.get(rec.id) or (None,))[0]
            if ref == rec.char:
                continue
            rec.evidence = {**(rec.evidence or {}), "iron_near_pair": {"weak_group": True, "partner": partners[0], "margin": round(max(ms), 4), "ref": ref}}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["iron_near_pair"]))
            _demote(rec, "iron_near_pair")
            hits.append(f"{rec.id}「{rec.char}」≈「{partners[0]}」")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 字组放行异体弱证据 {len(hits)} 格退回待审（doubt iron_near_pair，weak_group）：{'；'.join(hits)}")
    return n


def _iron_near_pair_pass(ctx: RunContext, page: int, out: list, mmap_raw: dict, amap: dict,
                         pairs: frozenset, gap: float, dmap: dict | None = None, ctx_margin: float = 0.10,
                         any_gap: float = 0.0, any_min: float = 0.99, any_skip: frozenset = frozenset(),
                         ordinal_chars: str = "", ordinal_prev: str = "", digit_chars: str = "", digit_set: str = "") -> int:
    """铁证近形对近平手闸（只降级，CV4 2026-12-22，康熙03 正／止、氐／氏、本／木 四格错放；`SeedAdmitParams.iron_near_pair_gate`，缺省开）。→ 降级格数。

    已放行、通道是 `iron`、非人裁的格：放行字与库候选里的**近形对伴字**（`pairs`：日曰、日目、己已巳、予子、氏氐、木本、正止、末未）
    cov 差 < `gap`（含伴字更高），且整理本对位字不是放行字（没有对位、或对位字是别的字）→ 退回待审。
    这类字形分不开：铁证用别格人裁刻例比对，刻例若被框裁了笔画（康熙03 正≈止），谁先跨 0.99 是噪声；整理本与放行字一致才算有独立证据。
    先交文意：`dmap`（4b context_decide 的这格，`source=context` 的真文意，库判同 db_same 不算）排第一的字就是放行字、且 margin ≥ `ctx_margin`，或字组解（`evidence.group`：decision=keep、pick=放行字、有强证据的 ctx 解 why=agree）→ 文意站放行字这边，放回不拦。
    形能分的对（大太、千干）不在 `pairs`：抽样 11/11 放行都对。排在各放行通道之后（`holds_phase`），人裁、人钉不动。
    待审原因落 `near_form_guard`（不新增原因码），疑问码 `iron_near_pair`，`evidence.iron_near_pair={partner, gap, ref}`。

    推广（CV4 2026-12-22，脉经1 第十二～十五 四格十被放成干；`any_gap>0` 才开，`SeedAdmitParams.iron_pair_gap`）：不限字对表——候选里**任何**另一个字 cov≥`any_min`（＝铁证的
    「两个人裁字都像」路径，iron 靠成对判别二选一）且与放行字 cov 差 <`any_gap`，同样判（整理本对位字＝放行字、文意站放行字、字组 ctx 强证据这三个放回条件照旧）；
    `any_skip`（己已巳）不进：归文意。`ordinal_chars`／`ordinal_prev`：放行字在 `ordinal_chars`（干千）且同列前一格是 `ordinal_prev`（第卷）→ 序数位，一律退回待审
    （「第十」「卷十」是固定搭配，十／干千 形近，不靠字形放）。`digit_chars`／`digit_set`：放行字在 `digit_chars`（干）且同列紧邻前一格或后一格是 `digit_set`（一至九）→ 也算序数位
    （「二十三」「三十」的十被放成干）；千不进这条（「三千」「千二百」是对的），千只看 第／卷。`evidence.iron_near_pair.any=True／ordinal=True` 记下是哪一条。"""
    n = 0
    hits: list[str] = []
    for col in out:
        prev_ch = ""
        chs = list(col.chars or [])
        for ci, rec in enumerate(chs):
            prev, prev_ch = prev_ch, ((rec.char or "") if not getattr(rec, "sub", None) else prev_ch)
            if not rec.admit or rec.channel != "iron" or rec.provenance == "human" or not rec.char:
                continue
            m = mmap_raw.get(rec.id)
            cands = [(c, float(v)) for c, v in ((m.candidates if m is not None else None) or ()) if c]
            ordinal = bool(ordinal_chars and rec.char in ordinal_chars and prev and prev in ordinal_prev and not getattr(rec, "sub", None))
            if not ordinal and digit_chars and digit_set and rec.char in digit_chars and not getattr(rec, "sub", None):
                nxt = next(((r.char or "") for r in chs[ci + 1:] if not getattr(r, "sub", None)), "")
                ordinal = bool((prev and prev in digit_set) or (nxt and nxt in digit_set))
            if not cands and not ordinal:
                continue
            own = dict(cands).get(rec.char, cands[0][1]) if cands else 0.0
            near = [(c, v) for c, v in cands if c != rec.char and frozenset((rec.char, c)) in pairs]
            is_any = False
            if not near and any_gap > 0:
                near = [(c, v) for c, v in cands
                        if c != rec.char and v >= any_min and own - v < any_gap and frozenset((rec.char, c)) not in any_skip]
                is_any = bool(near)
            if ordinal and not near:
                near, is_any = [(prev, own)], False      # 序数位：没有近形伴字也退（伴字栏记前一格）
            if not near:
                continue
            partner, pv = max(near, key=lambda t: t[1])
            if not ordinal and own - pv >= (any_gap if is_any else gap):
                continue
            ref = (amap.get(rec.id) or (None,))[0]
            if ref == rec.char and not ordinal:
                continue
            d = (dmap or {}).get(rec.id)
            rk = getattr(d, "ranked", None) or []
            # source=db_same 是库判同（ranked 只有放行字、margin 固定 1.0），不是文意证据，不算（康熙03 氐／本 两格就是这样）
            if (not ordinal and rk and rk[0] and rk[0][0] == rec.char and getattr(d, "source", "") == "context"
                    and float(getattr(d, "margin", 0.0) or 0.0) >= ctx_margin):
                continue                        # 文意一致：放回
            g = (rec.evidence or {}).get("group") or {}
            if (not ordinal and g.get("pick") == rec.char and g.get("decision") == "keep"
                    and any(sv.get("solver") == "ctx" and sv.get("strong") and sv.get("why") == "agree"
                            and sv.get("char") == rec.char for sv in g.get("solvers") or ())):
                continue                        # 字组文意解（ctx 强证据）站放行字这边：放回（殿本 64:133:2:8b「家藏本」）
            info = {"partner": partner, "gap": round(own - pv, 4), "ref": ref}
            if is_any:
                info["any"] = True
            if ordinal:
                info["ordinal"] = True
            rec.evidence = {**(rec.evidence or {}), "iron_near_pair": info}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["iron_near_pair"]))
            _demote(rec, "iron_near_pair")
            hits.append(f"{rec.id}「{rec.char}」≈「{partner}」")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 铁证近形对近平手 {len(hits)} 格退回待审（doubt iron_near_pair）：{'；'.join(hits)}")
    return n


def _human_skip_pass(ctx: RunContext, page: int, out: list, cells: dict) -> int:
    """人跳过闸（只降级，CV4 2026-12-02，脉经 2:26:12:18）。→ 降级格数。

    `cells`：`human_chars(skipped=…)` 记的格 `{现格号: {"event", "ts", "prev"}}`——同格最新一条人裁是 skip（人判旧字不对、
    给不出字），之前的钉已作废。这格机器放行的一律退回待审（`doubts` 记 `human_skip`，evidence 挂 `human_skip`），
    之后人再裁的照常采信（那时这格不在 `cells` 里）。人裁过的格（channel/provenance=human）不拦。"""
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            h = cells.get(rec.id)
            if h is None or rec.provenance == "human" or rec.channel == "human":
                continue
            rec.evidence = {**(rec.evidence or {}), "human_skip": {k: h.get(k) for k in ("event", "prev")}}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["human_skip"]))
            if rec.admit:
                _demote(rec, "human_skip")
                hits.append(f"{rec.id}「{rec.char}」")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 人跳过 {len(hits)} 格退回待审（doubt human_skip）：{'；'.join(hits)}")
    return n


def ref_agree_keep_ids(p: "SeedAdmitParams", out: list, mmap_raw: dict, amap: dict | None,
                       attr: str = "hold_keep_ref_agree") -> frozenset:
    """`hold_keep_ref_agree`：已放行、放行字＝整理本字、glyph_match 的 cov ≥ 阈值的格 id（撤库重审闸、字框外来墨闸不降这些格）。
    阈值 0（缺省）＝关，返回空。依据：QTW 12-10 随机看图，这两道闸在 1–120 册留下的 90 格（机器＝参校、cov≥0.96）逐格看图 90/90 字对、框对
    （bleed 多是 章言書寧黃 等长竖笔字，nb 恰落在 0.3 档位上）；机器＝参校＋库首位高分已是两路独立证据。"""
    thr = float(getattr(p, attr, 0.0) or 0.0)
    if thr <= 0:
        return frozenset()
    ids = set()
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or rec.provenance == "human" or rec.channel == "human":
                continue
            ref = ((amap or {}).get(rec.id) or (None,))[0]
            raw = (mmap_raw or {}).get(rec.id)
            # 库首位字必须也＝放行字：cov 是库首位那个字的分，首位字不同（如 宮 vs 宫 变体对、follow_ref 放的整理本字）时高分不是这个字的证据
            if (ref and ref == rec.char and raw is not None and getattr(raw, "char", None) == rec.char
                    and float(getattr(raw, "cov", 0.0) or 0.0) >= thr):
                ids.add(rec.id)
    return frozenset(ids)


def _evict_review_pass(ctx: RunContext, page: int, out: list, cells: dict, keep: frozenset = frozenset()) -> int:
    """撤库重审闸（只降级）。→ 降级格数。见 `SeedAdmitParams.evict_review`。人裁过的格（channel/provenance=human）不拦；
    `keep`（`ref_agree_keep_ids`）里的格只记 evidence.hold_kept、不降。"""
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            h = cells.get(rec.id)
            if h is None or rec.provenance == "human" or rec.channel == "human":
                continue
            if h.get("revoked"):
                # 字形库人裁刻例来源被撤（u_void／钉已删，CV0 12-22）：放行字仍＝被撤刻例字的不拦；不吃 keep 豁免
                if rec.char == h.get("char"):
                    continue
            elif rec.id in keep and rec.admit:
                rec.evidence = {**(rec.evidence or {}), "hold_kept": "evict_review"}
                continue
            rec.evidence = {**(rec.evidence or {}), "evict_review": {k: h.get(k) for k in ("char", "event", "revoked") if k in h},
                            "seg_kind": "evict_review"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["evict_review"]))
            if rec.admit:
                _demote(rec, "evict_review")
                hits.append(f"{rec.id}「{rec.char}」")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 撤库重审 {len(hits)} 格退回待审（doubt evict_review）：{'；'.join(hits)}")
    return n


def _pua_rule_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict) -> int:
    """整理本缺字特殊规则（`pua_rules`）。→ 放行格数。

    只升不降：只碰 admit=False、非人裁、不在排除名单、没有硬疑问（`_LANE_HARD`）、不是印章区的格。
    条件：整理本这一位是 〓（坐标对位字，没有坐标对位时看现役对位字）；库首位字在表里、cov ≥ `pua_rule_cov`、
    库没判 diff、没有护栏（never_match／conflict）。字取表里的录入字，通道 `pua_rule`。"""
    rules = _parse_pua_rules(p.pua_rules)
    if not rules:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            ds = set(rec.doubts or [])
            if (rec.admit or rec.channel == "human" or rec.provenance == "human"
                    or "excluded" in ds or "occluded" in ds or ds & _LANE_HARD):
                continue
            ref = coord.get(rec.id)
            if ref is None:
                ref = (amap.get(rec.id) or (None,))[0]
            if not is_gap(ref):
                continue
            m = mmap.get(rec.id)
            if not m or not m.candidates or getattr(m, "guard", None) is not None:
                continue
            if getattr(m, "verdict", None) == "diff":
                continue
            top, cov = m.candidates[0][0], float(m.candidates[0][1])
            char = rules.get(top)
            if char is None or cov < p.pua_rule_cov:
                continue
            rec.admit, rec.channel, rec.provenance, rec.char = True, "pua_rule", "pua_rule", char
            rec.evidence = {**(rec.evidence or {}),
                            "lane": {"lane": "pua_rule", "lib": top, "cov": round(cov, 4), "ref": ref,
                                     "prev_doubts": list(rec.doubts or [])}}
            rec.doubts = ["lane_pua_rule"]
            n += 1
    return n


def ref_topk_decide(*, char, ref, cands, verdict, guard, doubts, evidence, semantic, shape_ok=frozenset(),
                    gap_max: float = REFERENCE_TRUST_TOPK_GAP) -> int:
    """`ref_topk_follow` 的判据，纯函数。待审格：库首位≠整理本字、整理本字在前 5 名且 cov 差 ≤ `gap_max` →
    返回整理本字在候选里的名次（2–5），否则 0。"""
    if not char or not ref or is_gap(ref) or char == ref or char in _REF_LIB_COORD_SKIP or ref in _REF_LIB_COORD_SKIP:
        return 0
    if char in _JYS or ref in _JYS or guard is not None or verdict == "diff" or not cands:
        return 0
    ds = [d for d in (doubts or []) if isinstance(d, str)]
    if any(not d.startswith(_REF_LIB_COORD_DOUBTS) for d in ds):
        return 0
    names = [c for c, _v in cands[:5]]
    if ref not in names or names[0] == ref:
        return 0
    if float(cands[0][1]) - float(cands[names.index(ref)][1]) > gap_max:
        return 0
    ev = evidence or {}
    g = ev.get("group") or {}
    for t in g.get("solvers") or []:
        c = t.get("char")
        if c and c != ref and not (str(t.get("solver", "")) == "ids" and (semantic(c) == semantic(ref)
                                                                         or g.get("id") in shape_ok)):
            return 0
    return names.index(ref) + 1


def _ref_topk_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, vmap) -> int:
    """`ref_topk_follow`：库首位是形近字、整理本字在前 5 名且 cov 接近 → 按整理本放。→ 放行格数。"""
    n = 0
    ok_groups = p._rt_shape_ref_ok()
    for col in out:
        hit = tot = 0
        for r in col.chars or []:
            if r.admit and r.char:
                rf = coord.get(r.id) or (amap.get(r.id) or (None,))[0]
                if rf and not is_gap(rf):
                    tot += 1
                    hit += r.char == rf
        if not (tot >= 3 and hit / tot >= 0.8):
            continue
        for rec in col.chars or []:
            if rec.admit or rec.channel == "human" or rec.provenance == "human":
                continue
            ds = set(rec.doubts or [])
            if "excluded" in ds or "occluded" in ds:
                continue
            ref = coord.get(rec.id) or (amap.get(rec.id) or (None,))[0]
            m = mmap.get(rec.id)
            if not m or not ref:
                continue
            rank = ref_topk_decide(char=rec.char, ref=ref, cands=list(m.candidates or []),
                                   verdict=getattr(m, "verdict", None), guard=getattr(m, "guard", None),
                                   doubts=rec.doubts, evidence=rec.evidence, semantic=vmap.semantic,
                                   shape_ok=ok_groups)
            if not rank:
                continue
            top, cov = m.candidates[0][0], float(m.candidates[0][1])
            rec.char = ref
            rec.admit, rec.channel, rec.provenance = True, "ref_lib_coord", "match"
            rec.evidence = {**(rec.evidence or {}),
                            "lane": {"lane": "ref_lib_coord", "lib": top, "cov": round(cov, 4), "ref": ref,
                                     "topk_rank": rank, "prev_doubts": list(rec.doubts or [])}}
            rec.doubts = ["lane_ref_lib_coord"]
            n += 1
    return n


def ref_lib_coord_decide(*, char, ref, cands, verdict, guard, doubts, evidence, semantic, cov_min: float,
                         gap_min: float, shape_ok=frozenset(), blind_ok: bool = False,
                         blind_cov_max: float = 0.975) -> bool:
    """`ref_lib_coord` 的判据，纯函数（离线回放与线上共用）。待审格是否按整理本字放行。
    `blind_ok`（调用方已验过本列对位健康）：库首位不是整理本字、但格带 `ctx_guard_ref`（库认不出、文意又与整理本不同）、
    库首位 cov < `blind_cov_max`（库没有强烈说是别的字）→ 也按整理本放。"""
    if not char or not ref or is_gap(ref) or char != ref or char in _REF_LIB_COORD_SKIP or char in _JYS or not _is_han(ref):
        return False
    ds = [d for d in (doubts or []) if isinstance(d, str)]
    if any(not d.startswith(_REF_LIB_COORD_DOUBTS) for d in ds):
        return False
    if guard is not None or verdict == "diff" or not cands:
        return False
    top = float(cands[0][1])
    if cands[0][0] != ref:
        if not (blind_ok and "ctx_guard_ref" in ds and top < blind_cov_max):
            return False
    else:
        if top < cov_min:
            return False
        if any(semantic(c) != semantic(ref) and top - float(v) < gap_min for c, v in cands[1:6]):
            return False
    ev = evidence or {}
    g = ev.get("group") or {}
    for t in g.get("solvers") or []:
        c = t.get("char")
        if c and c != char and not (str(t.get("solver", "")) == "ids" and (semantic(c) == semantic(ref)
                                                                         or g.get("id") in shape_ok)):
            return False
    return True


def _ref_lib_coord_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, vmap) -> int:
    """按整理本放行：坐标对位字（没有时看现役对位字）＝库首位＝本格字（`ref_lib_coord`）。→ 放行格数。判据见 `ref_lib_coord_decide`。"""
    n = 0
    ok_groups = p._rt_shape_ref_ok()
    if p._rt_rank() >= 1:
        cov_min, gap_min = REFERENCE_TRUST_COV, REFERENCE_TRUST_GAP
    else:                                    # 只开 `ref_lib_coord`（殿本）：用它自己更严的门槛
        cov_min, gap_min = p.ref_lib_coord_cov, p.ref_lib_coord_gap
    for col in out:
        blind_ok = False
        if p._rt_rank() >= 2:
            # 本列对位健康：列内已放行格里字＝整理本字的占比 ≥ 0.8（至少 3 格）——坐标对位没有整体错位
            hit = tot = 0
            for r in col.chars or []:
                if r.admit and r.char:
                    rf = coord.get(r.id) or (amap.get(r.id) or (None,))[0]
                    if rf and not is_gap(rf):
                        tot += 1
                        hit += r.char == rf
            blind_ok = tot >= 3 and hit / tot >= 0.8
        for rec in col.chars or []:
            if rec.admit or rec.channel == "human" or rec.provenance == "human":
                continue
            ds = set(rec.doubts or [])
            if "excluded" in ds or "occluded" in ds:
                continue
            ref = coord.get(rec.id)
            if not ref:
                ref = (amap.get(rec.id) or (None,))[0]
            m = mmap.get(rec.id)
            if not m or not ref:
                continue
            if not ref_lib_coord_decide(char=rec.char, ref=ref, cands=list(m.candidates or []),
                                        verdict=getattr(m, "verdict", None), guard=getattr(m, "guard", None),
                                        doubts=rec.doubts, evidence=rec.evidence, semantic=vmap.semantic,
                                        cov_min=cov_min, gap_min=gap_min,
                                        shape_ok=ok_groups, blind_ok=blind_ok):
                continue
            top, cov = m.candidates[0][0], float(m.candidates[0][1])
            rec.admit, rec.channel, rec.provenance = True, "ref_lib_coord", "match"
            rec.evidence = {**(rec.evidence or {}),
                            "lane": {"lane": "ref_lib_coord", "lib": top, "cov": round(cov, 4), "ref": ref,
                                     **({"blind": True} if top != ref else {}),
                                     "prev_doubts": list(rec.doubts or [])}}
            rec.doubts = ["lane_ref_lib_coord"]
            n += 1
    return n


def follow_ref_decide(*, admit: bool, channel, char, doubts, ref, cands, verdict, guard, ctx_char,
                      rules: dict, cov_min: float, gap_min: float, allow_occluded: bool = False,
                      rival_skip: frozenset = frozenset()) -> str | None:
    """`follow_ref` 的判据，纯函数（离线回放与线上共用）。→ "fix"（已放行格改回整理本形）、"admit"（待审格放行整理本形）或 None。
    `rival_skip`：算领先差时不当对手的字（书级钩子 `impl/keben/follow_ref_hooks.rival_skip` 给，缺省空＝只排除这一对）。"""
    other = rules.get(ref) if ref else None
    if other is None or channel == "human":
        return None
    if admit:
        return "fix" if char == other else None
    ds = set(doubts or [])
    if allow_occluded:                       # `occluded_variant_first`：异体规则先于印章
        ds.discard("occluded")
        doubts = [d for d in (doubts or []) if d != "occluded"]
    if "excluded" in ds or "occluded" in ds or ds & _LANE_HARD or ds & _LANE_GARBLE or _hard_blocked(doubts or [], guard):
        return None
    if verdict == "diff" or not cands:
        return None
    pair = {ref, other}
    top, cov = cands[0][0], float(cands[0][1])
    if top not in pair or cov < cov_min:
        return None
    rival = max((float(c) for ch, c in cands if ch not in pair and ch not in rival_skip), default=0.0)
    if cov - rival < gap_min:
        return None
    if ds & _LANE_REF_REVIEW and ctx_char not in pair:
        return None
    return "admit"


def seen_pair_decide(*, admit: bool, channel, char, doubts, ref, cands, verdict, guard, rules: dict,
                     cov_min: float, gap_min: float, allow_conflict: bool = False) -> str | None:
    """`follow_ref_seen` 的判据，纯函数。→ "admit"｜None。只管待审格；与 `follow_ref_decide` 的区别是不拦 near_form、
    group_flow_abstain、上下文 margin 不足、replace_align 这类「没有人给出别的字」的疑问。
    `rules`：{整理本形: {库里的另几形}}；库首位须是整理本形或其中一形，领先对外（整理本形、核实过的另几形之外）最好候选 ≥ gap_min。"""
    others = rules.get(ref) if ref else None
    if not others or admit or channel == "human":
        return None
    ds = set(doubts or [])
    pair = {ref} | set(others)
    if allow_conflict and guard == "conflict" and len(cands) >= 2 and len(pair) == 2 and {cands[0][0], cands[1][0]} == pair:
        ds = ds - {"护栏:conflict"}                # 两字字形一样、都判 same：交给整理本文意（`follow_ref_seen_conflict`）
        guard = None
    if ds & _SEEN_HARD or any(isinstance(d, str) and d.startswith("护栏:") for d in ds) or guard in ("never_match", "conflict", "timeout", "open_set") or unknown_guard(guard):
        return None
    if verdict == "diff" or not cands:
        return None
    top, cov = cands[0][0], float(cands[0][1])
    if top not in pair or cov < cov_min:
        return None
    rival = max((float(c) for ch, c in cands if ch not in pair), default=0.0)
    if cov - rival < gap_min:
        return None
    return "admit"


def weak_variant_evidence(doubts, verdict) -> bool:
    """`variant_lane_weak_hold` 的判官：「库不确定（库 unsure／verdict unsure）＋上下文 margin 不足＋整理本是按替换对齐的（replace_align）」三条同时在。
    按整理本放行异体对的通道（`edge_pair`、`follow_ref_variants`）此时没有任何一路独立证据支持放行字（脉经1 1:48:8:13 金标疾、放喉，三条全中）。"""
    ds = [d for d in (doubts or []) if isinstance(d, str)]
    return (("replace_align" in ds)
            and any(d.startswith("上下文 margin 不足") for d in ds)
            and (verdict == "unsure" or any(d.startswith("库 unsure") for d in ds)))


def _follow_ref_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, dmap: dict,
                     vmap=None, rival_hook=None) -> int:
    """照录整理本的异体对（`follow_ref`）。→ 新放行格数（改字的格不计数）。判据见 `follow_ref_decide`。
    `vmap` 给了（`follow_ref_variants`）：表里没有的整理本字，与本格字（已放行字／库首位）同义异体的也按一对处理。
    `rival_hook`：书级钩子 `follow_ref_hooks.rival_skip`（缺省 None＝不调），只对待审格调，见该模块。"""
    rules = _parse_follow_ref(p.follow_ref) if p.follow_ref else {}
    seen = _parse_follow_ref_seen(p.follow_ref_seen) if p.follow_ref_seen else {}
    if not rules and not seen and vmap is None:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.provenance in ("human", "seed"):
                # 冷启动种子（字形卡上用户点的刻形，provenance=seed，GM3 12-14 口径 A）也不按整理本改异体：异体照刻形（用户 12-22／12-23）。
                # 12-14 种子从 human 分出来后这里漏了，朱楓林集1 徤／柰／宫 被改成整理本的 健／奈／宮（CV0 12-23，v0.12.17 验收 #31174）。
                continue
            if ((rec.evidence or {}).get("lane") or {}).get("variant_rank") == "hook":
                continue        # 书级钩子 variant_rank 按刻形放的字（史記 圗兾凢来，Sheldon 11-16）：别再按整理本改回去
            ref = coord.get(rec.id)
            if not ref:
                ref = (amap.get(rec.id) or (None,))[0]
            m = mmap.get(rec.id)
            if ref in seen and not rec.admit and m is not None:
                if seen_pair_decide(admit=rec.admit, channel=rec.channel, char=rec.char, doubts=rec.doubts, ref=ref,
                                    cands=list(m.candidates or []), verdict=getattr(m, "verdict", None),
                                    guard=getattr(m, "guard", None), rules=seen,
                                    cov_min=p.follow_ref_cov, gap_min=p.follow_ref_gap,
                                    allow_conflict=p.follow_ref_seen_conflict) == "admit":
                    top, cov = m.candidates[0][0], float(m.candidates[0][1])
                    rec.admit, rec.channel, rec.provenance, rec.char = True, "follow_ref", "match", ref
                    rec.evidence = {**(rec.evidence or {}),
                                    "lane": {"lane": "follow_ref", "lib": top, "cov": round(cov, 4), "ref": ref, "via": "seen",
                                             "prev_doubts": list(rec.doubts or [])}}
                    rec.doubts = ["lane_follow_ref"]
                    n += 1
                    continue
            m = mmap.get(rec.id)
            here, via = rules, None
            if ref not in rules or (vmap is not None and not is_gap(ref)):
                # 表里没有这个整理本形：按参校本取异体（`follow_ref_variants`）。表里有、但本格的字不是表里那一形
                # （史記 r45：表加了 嵗=歳，嵗 的格放行字是 歲，表路只认 歳 不改）时同样走这条路，别让表项接管。
                if vmap is None or not ref or is_gap(ref):
                    continue
                other = rec.char if rec.admit else ((m.candidates or [(None,)])[0][0] if m else None)
                if ref in rules and (not other or other == rules[ref]):
                    pass                                   # 就是表里那一形：表路照旧
                elif not other or other == ref or vmap.semantic(other) != vmap.semantic(ref):
                    continue
                elif p.follow_ref_skip_simplified and (other, ref) in simp_pairs():
                    continue                               # 参校字是本格字的简体（虽／雖）：不照录（脉经，CV4 11-29）
                elif ref in jp_new_forms() or (other in jp_new_forms() and p._rt_rank() < 1):
                    continue                               # 参校字是新字体（関）一律不照录；本格是新字体（収）、参校本只到 mid 档也不照录（MJ 11-29 看图）
                else:
                    here, via = {ref: other}, "variants"
            d = dmap.get(rec.id)
            cov_min, gap_min = p.follow_ref_cov, p.follow_ref_gap
            skip: frozenset = frozenset()
            if rival_hook is not None and not rec.admit and m is not None and rec.channel != "human" and ref in here:
                cands_l = [(ch, float(c)) for ch, c in (m.candidates or [])]
                got = rival_hook(ref=ref, lib=here[ref], cands=cands_l, via=via, facts=_RivalFacts(vmap))
                skip = frozenset(got or ()) - {ref, here[ref]}
            act = follow_ref_decide(admit=rec.admit, channel=rec.channel, char=rec.char, doubts=rec.doubts, ref=ref,
                                    cands=list(m.candidates or []) if m else [], verdict=getattr(m, "verdict", None),
                                    guard=getattr(m, "guard", None), ctx_char=getattr(d, "char", None), rules=here,
                                    cov_min=cov_min, gap_min=gap_min,
                                    allow_occluded=True, rival_skip=skip)
            if act == "fix":
                rec.evidence = {**(rec.evidence or {}), "follow_ref": {"from": rec.char, "ref": ref,
                                                                       **({"via": via} if via else {})}}
                rec.char = ref
            elif act == "admit":
                if via == "variants" and p.variant_lane_weak_hold and weak_variant_evidence(rec.doubts, getattr(m, "verdict", None)):
                    rec.evidence = {**(rec.evidence or {}), "lane_skip": {"lane": "follow_ref", "why": "weak_variant", "ref": ref}}
                    continue
                top, cov = m.candidates[0][0], float(m.candidates[0][1])
                rec.admit, rec.channel, rec.provenance, rec.char = True, "follow_ref", "match", ref
                rec.evidence = {**(rec.evidence or {}),
                                "lane": {"lane": "follow_ref", "lib": top, "cov": round(cov, 4), "ref": ref,
                                         **({"via": via} if via else {}),
                                         **({"rival_skip": hit} if (hit := sorted({ch for ch, _ in m.candidates or []
                                                                                   if ch in skip})) else {}),
                                         "prev_doubts": list(rec.doubts or [])}}
                rec.doubts = ["lane_follow_ref"]
                n += 1
    return n


def _edge_pair_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, dmap: dict) -> int:
    """异体边表自动暂归一（`edge_pair`）。→ 新放行格数。判据＝`follow_ref_decide`（待审格一支），对子由 `edge_pairs.is_auto_pair` 认。"""
    from ..groups.edge_pairs import is_auto_pair, pair_to, seam_pair
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            ref = coord.get(rec.id) or (amap.get(rec.id) or (None,))[0]
            m = mmap.get(rec.id)
            cands = list(m.candidates or []) if m else []
            if not ref or not cands:
                continue
            top, cov = cands[0][0], float(cands[0][1])
            if ref == top:
                continue
            gap_min, seam = p.edge_pair_gap, None
            if not is_auto_pair(ref, top):
                if not p.edge_pair_group_seam or (rec.evidence or {}).get("group"):
                    continue
                if p.replace_form == "review" and "replace_form" in (rec.doubts or []):
                    continue                     # 书要求改字层异体一律人审：补缝不越过
                seam = seam_pair(ref, top)
                if seam is None:
                    continue
                if seam == "near_form":
                    gap_min = max(gap_min, p.edge_pair_group_seam_nf_gap)
            d = dmap.get(rec.id)
            act = follow_ref_decide(admit=False, channel=rec.channel, char=rec.char, doubts=rec.doubts, ref=ref,
                                    cands=cands, verdict=getattr(m, "verdict", None), guard=getattr(m, "guard", None),
                                    ctx_char=getattr(d, "char", None), rules={ref: top},
                                    cov_min=p.edge_pair_cov, gap_min=gap_min,
                                    allow_occluded=True)
            if act != "admit":
                continue
            if p.variant_lane_weak_hold and weak_variant_evidence(rec.doubts, getattr(m, "verdict", None)):
                rec.evidence = {**(rec.evidence or {}), "lane_skip": {"lane": "edge_pair", "why": "weak_variant", "ref": ref, "lib": top}}
                continue
            to = top if p.edge_pair_to == "lib" else ref if p.edge_pair_to == "ref" else pair_to(ref, top, lib_top=top)
            follow = False
            if p.edge_pair_to == "freq" and p.follow_ref_variants and to != ref:
                # 照录参校本异体的书：放整理本字（与 follow_ref 同源判据同一结果），不按字频换形（脉经 糓→穀，CV4 12-12）。
                # 同 _follow_ref_pass 的不照录条件：简体、新字体仍按字频
                if not ((p.follow_ref_skip_simplified and (top, ref) in simp_pairs())
                        or ref in jp_new_forms() or (top in jp_new_forms() and p._rt_rank() < 1)):
                    to, follow = ref, True
            rec.admit, rec.channel, rec.provenance, rec.char = True, "edge_pair", "match", to
            rec.evidence = {**(rec.evidence or {}),
                            "lane": {"lane": "edge_pair", "lib": top, "cov": round(cov, 4), "ref": ref,
                                     "prev_doubts": list(rec.doubts or [])},
                            "edge_pair": {"decision": "ref" if follow else {"lib": "keben", "ref": "ref"}.get(p.edge_pair_to, "provisional"),
                                          "pair": [ref, top], "to": to,
                                          **({"via": "follow_ref_variants"} if follow else {}),
                                          **({"seam": seam} if seam else {})}}
            rec.doubts = ["lane_edge_pair"]
            n += 1
    return n


#: 本页整理本坐标对位与现役对位的冲突格（align_ref.coord_conflict_ids）≥ 此数，则只靠坐标位置（无逐字对位）的章格不放
SEAL_COORD_CONFLICT_PAGE = 20


def _review_lanes_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict,
                       vmap, witnesses_fn, canon=None, lib_n: dict | None = None, knn_veto=None,
                       variant_hook=None, rank_hook=None, coord_conflict=frozenset()) -> int:
    """待审补放三通道（`lane_witness3`／`lane_coord`／`lane_seal`，overview#433）。→ 放行格数。

    `variant_hook`：书级钩子 `follow_ref_hooks.variant_norm`（缺省 None＝不调），`lane_variant_guard` 内建例外都不放时
    最后问一次，见该模块。`rank_hook`：书级钩子 `follow_ref_hooks.variant_rank`（缺省 None＝不调），`variant_hook`
    也不放时再问一次。
    只升不降：只碰 admit=False、非人裁、不在排除名单上的格；己/已/巳 一族一律跳过。
    `witnesses_fn()` → 证人列表（只在 R1/R4 真要看证人时才调，装载与锚定都是懒的）。"""
    from pathlib import Path

    from ..clustering.witness_cells import witness_readings
    from ..utils.jiazhu_order import sort_by_reading
    sem = vmap.semantic

    def same(*cs) -> bool:
        return all(cs) and len({sem(c) for c in cs}) == 1

    def variant_pair(a, b) -> bool:
        """已知异体对：语义同、字面不同（刻本原字 vs 整理本字）。"""
        return bool(a and b and a != b and sem(a) == sem(b))

    from ..groups.registry import GROUPS
    group_chars = frozenset(c for g in GROUPS.values() for c in g.members)

    def keep_rare(name, char, lib, co, lev) -> bool:
        """`lane_variant_keep_rare`：放的字＝坐标对位字＝库首位，且是少见异体、不属任何字组。"""
        return bool(name == "coord_fallback" and lev.get("via") == "lib_coord_primary"
                    and char and char == lib == co and sem(char) != char and char not in group_chars)

    def lib_top_of(rid):
        m = mmap.get(rid)
        return (m.char or (m.candidates[0][0] if m.candidates else None)) if m else None

    def guard_of(rid):
        m = mmap.get(rid)
        return getattr(m, "guard", None) if m else None

    cache: dict = {}

    def readings() -> list[tuple[str, dict]]:
        """[(证人文件名, {字位 id: 证人字})]，质量降序；第一次用到才算。"""
        if "r" not in cache:
            ws = witnesses_fn() if witnesses_fn else []
            seq = []
            for col in sort_cols(out):
                for rec in sort_by_reading(col.chars or []):
                    if "excluded" in (rec.doubts or []) and rec.char is None:
                        continue
                    ch = rec.char or (amap.get(rec.id) or (None,))[0] or lib_top_of(rec.id)
                    if ch and len(ch) == 1:
                        seq.append((rec.id, ch))
            cache["r"] = [(Path(w.name).name, witness_readings(seq, w.text, w.index, vmap.normalize_text)) for w in ws]
        return cache["r"]

    seal_vias = {s.strip() for s in (p.lane_seal_via or "").split(",") if s.strip()}
    marks = [s.strip() for s in (p.lane_seal_title_marks or "").split(",") if s.strip()]
    formula = re.compile(p.lane_seal_title_formula) if p.lane_seal and p.lane_seal_title_formula else None
    title_norm = dict(zip(p.lane_seal_title_norm[0::2], p.lane_seal_title_norm[1::2]))
    title_cols, formula_cols = set(), set()
    title_bad: dict[int, set] = {}          # 题列容错：列号 → 与套语前缀不一致的格 id（不放）
    tol, pre = p.lane_seal_title_tolerance, p.lane_seal_title_prefix
    if p.lane_seal and (marks or formula):
        for col in out:
            srt = sort_by_reading(col.chars or [])
            s = "".join(coord.get(r.id) or "" for r in srt)
            if formula is not None and formula.fullmatch(s):
                formula_cols.add(col.col)
            elif (formula is not None and tol > 0 and pre and len(s) > len(pre)
                  and all(coord.get(r.id) for r in srt[:len(pre)])
                  and 0 < sum(a != b for a, b in zip(s, pre)) <= tol
                  and formula.fullmatch(pre + s[len(pre):])):
                formula_cols.add(col.col)
                title_bad[col.col] = {r.id for r, a, b in zip([r for r in srt if coord.get(r.id)], s, pre) if a != b}
            elif any(mk in s for mk in marks):
                title_cols.add(col.col)
    page_shift = p.lane_seal and _seal_page_shifted(out, mmap)
    # 坐标位置本页不可信（CV4 2026-12-25）：整理本坐标对位与现役对位在本页冲突格 ≥ SEAL_COORD_CONFLICT_PAGE
    page_coord_bad = len(coord_conflict or ()) >= SEAL_COORD_CONFLICT_PAGE

    garble_cols = {col.col for col in out for r in (col.chars or []) if set(r.doubts or []) & _LANE_GARBLE}
    n = 0
    for col in out:
        for rec in col.chars or []:
            if (rec.admit or rec.channel == "human" or rec.provenance == "human"
                    or "excluded" in (rec.doubts or []) or set(rec.doubts or []) & _LANE_HARD
                    or set(rec.doubts or []) & _LANE_REF_REVIEW):
                continue
            al = amap.get(rec.id)
            ref, op = (al[0], al[1]) if al else (None, None)
            co = coord.get(rec.id)
            if is_gap(co):                       # 逐列本的 PUA 生僻字占位：知道有字、不知道是哪个
                co = None
            lib = lib_top_of(rec.id)
            ev = rec.evidence or {}
            occ = ev.get("occluded")
            hit = None                           # (通道, 字, 证据)
            if occ:
                if not p.lane_seal or (rec.char and rec.char in _JYS):
                    continue
                if page_shift:
                    rec.evidence = {**ev, "lane_skip": {"lane": "seal", "why": "page_shift"}}
                    continue
                if col.col in formula_cols and rec.id in title_bad.get(col.col, ()):
                    rec.evidence = {**ev, "lane_skip": {"lane": "seal", "why": "title_mismatch"}}
                    continue
                if col.col in formula_cols and rec.char:
                    ch = title_norm.get(rec.char, rec.char)
                    lev = {"via": occ.get("via"), "title_formula": True}
                    if ch != rec.char:
                        lev["norm_from"] = rec.char
                    rec.admit, rec.channel, rec.provenance, rec.char = True, "seal", "seal", ch
                    rec.evidence = {**ev, "lane": {"lane": "seal", **lev, "prev_doubts": list(rec.doubts or [])},
                                    "no_glyph_lib": True}
                    rec.doubts = ["lane_seal"]
                    n += 1
                    continue
                if col.col in title_cols:
                    continue
                if occ.get("via") == "coord_blank" and occ.get("ref_blank") and rec.char is None:
                    hit = ("seal", None, {"via": "coord_blank", "nonchar": True})
                elif rec.char and occ.get("via") in seal_vias:
                    hit = ("seal", rec.char, {"via": occ.get("via")})
                    if page_coord_bad and occ.get("via") == "coord" and not ref:
                        # 字只来自坐标位置（没有逐字对位）、而本页坐标位置与现役对位已多处冲突：位置本身不可信
                        # （全唐文 104:106:8 四格纯章被写出「宜其窒惕」；全唐文 320 格＋殿本 324 格＋文渊阁 ~230 格无逐字对位的章格 0 误拦）
                        rec.evidence = {**ev, "lane_skip": {"lane": "seal", "why": "coord_conflict_page",
                                                            "n": len(coord_conflict)}}
                        continue
                if hit is not None and hit[1] and p.lane_seal_lib_veto:
                    m = mmap.get(rec.id)
                    top = (m.candidates[0] if m and m.candidates else None)
                    second = (m.candidates[1][0] if m and len(m.candidates or []) > 1 else None)
                    if (top and top[1] >= p.lane_seal_lib_veto and top[0] != hit[1]
                            and not variant_pair(top[0], hit[1])
                            and second != hit[1]
                            and not (lib_n is not None and lib_n.get(hit[1], 0) < p.lane_seal_lib_veto_min_n)):
                        rec.evidence = {**ev, "lane_skip": {"lane": "seal", "why": "lib_veto", "lib": top[0],
                                                            "cov": round(float(top[1]), 4)}}
                        continue
            else:
                cls = _lane_class(rec.doubts, ev, rec.char, ref, lib)
                if cls == "ji_yi_si" or co in _JYS or col.col in garble_cols:
                    continue
                if p.lane_witness3 and cls in _LANE_R1_CLASSES and op == "replace" and ref:
                    rs = readings()
                    wc = {name: r.get(rec.id) for name, r in rs}
                    if rs and not any(c in _JYS for c in wc.values() if c) and same(ref, co, *wc.values()):
                        _cv = None
                        if (p.lane_witness3_carved_gap > 0 or p.ref_carved_pairs) and lib and lib != ref and not variant_pair(lib, ref):
                            # 登记表直接异体边、但语义字没并（朢/望、遥/遙）：`variant_pair` 看不见，照刻形取或送审
                            _mm = mmap.get(rec.id)
                            _cv = _ref_ctx_carved(
                                ref, list(getattr(_mm, "candidates", None) or []), p.lane_witness3_carved_gap,
                                p.lane_witness3_carved_gap, _parse_follow_ref(p.follow_ref), p.ref_ctx_carved_cov,
                                _parse_carved_pairs(p.ref_carved_pairs))
                        if _cv is not None and _cv[0] == "switch":
                            hit = ("witness3", _cv[1], {"cls": cls, "ref": ref, "coord": co, "lib": lib, "guard": guard_of(rec.id),
                                                        "witnesses": wc, "lib_form": {"from": ref, "via": "carved_edge"}})
                        elif _cv is not None and _cv[0] == "review":
                            rec.evidence = {**ev, "lane_skip": {"lane": "witness3", "why": "lib_variant_edge", "lib": lib}}
                        elif variant_pair(lib, ref):
                            _sf = _shape_first_lib(p, mmap.get(rec.id), lib, ref)
                            if _sf is not None:      # 表里是刻形同字异形、库首位把握够高：放库形（刻本原字）
                                hit = ("witness3", lib, {"cls": cls, "ref": ref, "coord": co, "lib": lib, "guard": guard_of(rec.id),
                                                         "witnesses": wc, "lib_form": {"from": ref, "cov": _sf, "via": "shape_first"}})
                            else:
                                rec.evidence = {**ev, "lane_skip": {"lane": "witness3", "why": "lib_variant", "lib": lib}}
                        elif knn_veto is not None and (kv := knn_veto(col.col, rec, lib, ref)):
                            rec.evidence = {**ev, "lane_skip": {"lane": "witness3", "why": "knn_veto", "lib": lib, **kv}}
                            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["witness3_knn_veto"]))
                        elif p.witness3_near_pair_hold and (npv := _witness3_near_pair_hold(
                                lib, ref, mmap.get(rec.id), p.witness3_near_pair_cov, vmap)):
                            # 库首位高把握、整理本字是它的形近易混字：整理本＋坐标＋证人同字不够，留待审（三国志 12-22 夫失／戸尸 错放）
                            rec.evidence = {**ev, "lane_skip": {"lane": "witness3", "why": "near_pair", **npv}}
                            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["witness3_near_pair"]))
                        elif p.witness3_top_oppose_hold and (top_ov := _witness3_top_oppose(
                                ref, mmap.get(rec.id), p.witness3_top_oppose_cov, p.witness3_top_oppose_gap, vmap)):
                            # 库首选高把握、且库不支持整理本字（判同／整理本字不在候选／分差够大）：三路同源不算独立证据，留待审
                            rec.evidence = {**ev, "lane_skip": {"lane": "witness3", "why": "top_oppose", **top_ov}}
                            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["witness3_top_oppose"]))
                        else:
                            hit = ("witness3", ref, {"cls": cls, "ref": ref, "coord": co, "lib": lib,
                                                     "guard": guard_of(rec.id), "witnesses": wc})
                elif p.lane_coord and cls == "other" and co:
                    rs = readings()
                    wc = {name: r.get(rec.id) for name, r in rs}
                    if any(c in _JYS for c in wc.values() if c):
                        continue
                    d = wc.get(rs[0][0]) if rs else None
                    if variant_pair(lib, co) and p.lane_coord_codepoint_variant and (
                            norm := _coord_codepoint_norm(p, mmap.get(rec.id), lib, co, canon)):
                        # 两形本书 codepoints 已归一：放哪个都落同一码位，不必看图定刻本形
                        hit = ("coord_fallback", norm, {"via": "lib_coord_codepoint", "coord": co, "lib": lib,
                                                         "variant_norm": "codepoint", "witnesses": wc})
                    elif variant_pair(lib, co):
                        # 库首位与坐标对位字是异体对：哪个是刻本形说不准（vol03 彝/𢑴 人裁取证人形，
                        # vol04 𨽾/𨽻 看图是库形），同 R1 的护栏，送审。
                        rec.evidence = {**ev, "lane_skip": {"lane": "coord_fallback", "why": "lib_variant", "lib": lib}}
                    elif same(lib, co, d):
                        hit = ("coord_fallback", lib, {"via": "lib_coord_primary", "coord": co, "lib": lib,
                                                       "witnesses": wc})
                    elif not _is_han(co) and lib != co:
                        # 坐标对位字不是汉字（ခ 之类对位错位／符号）、库首位是别的字：不取参校字，留审（史記 r12 03:114:2:20）
                        rec.evidence = {**ev, "lane_skip": {"lane": "coord_fallback", "why": "ref_non_han", "lib": lib, "coord": co}}
                    elif (lib != co and lib_n is not None
                          and lib_n.get(co, 0) >= p.lane_coord_blind_min_n
                          and _blind_ref_behind(mmap.get(rec.id), co, p.lane_coord_blind_lib_cov, p.lane_coord_blind_gap)):
                        rec.evidence = {**ev, "lane_skip": {"lane": "coord_fallback", "why": "ref_blind", "lib": lib, "coord": co}}
                    elif (rs and same(co, *wc.values()) and not variant_pair(lib, co)
                          and guard_of(rec.id) is None):
                        # 这一支没有字形背书（库首位是别的字），库再带护栏（never_match／conflict：
                        # 库明说「不是这个字」）就不放——vol04 60:9:9 库 一 cov 0.999、证人 二。
                        hit = ("coord_fallback", co, {"via": "witnesses_coord", "coord": co, "lib": lib,
                                                      "witnesses": wc})
            if hit is None:
                continue
            name, char, lev = hit
            if p.lane_lib_veto and char and name in ("witness3", "coord_fallback"):
                m = mmap.get(rec.id)
                top = (m.candidates[0] if m and m.candidates else None)
                if top and float(top[1]) >= p.lane_lib_veto and top[0] != char and not same(top[0], char):
                    if (p.lane_lib_veto_pairs and any(len(q) == 2 and {q[0], q[1]} == {top[0], char} for q in p.lane_lib_veto_pairs)) or (
                            p.lane_shape_first and _shape_first_ok(p, m, top[0], char, top[0])):
                        lev = {**lev, "lib_form": {"from": char, "cov": round(float(top[1]), 4)}}
                        char = top[0]                       # 照刻形：放库首位的形，不否决
                    else:
                        rec.evidence = {**ev, "lane_skip": {"lane": name, "why": "lib_veto", "lib": top[0],
                                                            "cov": round(float(top[1]), 4)}}
                        rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["lane_lib_veto"]))
                        continue
            if (name == "coord_fallback" and char and p.coord_fallback_top_oppose_hold and (top_ov := _witness3_top_oppose(
                    char, mmap.get(rec.id), p.witness3_top_oppose_cov, p.witness3_top_oppose_gap, vmap))):
                # 库首选高把握、且库不支持要放的字（判同／该字不在候选／分差够大）：坐标＋证人不算独立证据，留待审（12-25，殿本 723 格核对）
                rec.evidence = {**ev, "lane_skip": {"lane": "coord_fallback", "why": "top_oppose", **top_ov}}
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["coord_fallback_top_oppose"]))
                continue
            if p.lane_group_img_veto is not None and char and (
                    gv := _group_img_dissent(ev.get("group"), char, p.lane_group_img_veto)):
                rec.evidence = {**ev, "lane_skip": {"lane": name, "why": "group_img", **gv}}
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["lane_group_img"]))
                continue
            if char and not (p.lane_shape_first and lev.get("lib_form")):
                # 放的是库形（刻本原字，`lane_shape_first`）：不是把异体改成通用字，不必拦
                m = mmap.get(rec.id)
                forms = [rec.char] + [c for c, _ in ((m.candidates or [])[:max(p.lane_variant_topk, 0)] if m else [])]
                vf = next((f for f in forms if variant_pair(f, char)), None)
                if vf is not None and keep_rare(name, char, lib, co, lev):
                    lev = {**lev, "keep_rare": vf}
                elif vf is not None and name == "seal" and _seal_lib_same(m, char, _SEAL_LIB_COV):
                    lev = {**lev, "variant_first": vf}      # 库首位就是默认字：放的是库形，不是把异体改成通用字
                elif vf is not None and name == "seal" and (
                        norm := _seal_variant_norm(char, vf, canon)):
                    char, how = norm                        # 两形本书已定归一：放哪个都落同一码位
                    lev = {**lev, "variant_norm": how, "variant_from": vf}
                elif (vf is not None and lev.get("via") == "lib_coord_codepoint" and canon is not None
                      and canon(vf) == canon(char)):
                    pass                                    # 候选里的另一形本书已归到同一码位
                elif vf is not None and variant_hook is not None and (
                        vn := variant_hook(lane=name, char=char, form=vf, canon=canon, lib=lib)) and same(vn, char):
                    char = vn                               # 书级钩子：两形本书已归一（史記，follow_ref_hooks.variant_norm）
                    lev = {**lev, "variant_norm": "hook", "variant_from": vf}
                elif vf is not None and rank_hook is not None and (
                        vr := _lane_variant_rank(rank_hook, name, char, rec.char, m, p.lane_variant_topk, variant_pair, lib)
                ) and same(vr[0], char):
                    char = vr[0]                            # 书级钩子：异体只排库后几名（史記，follow_ref_hooks.variant_rank）
                    lev = {**lev, "variant_rank": "hook", "variant_from": vf, "variant_ranks": vr[1]}
                elif vf is not None:    # 图上可能是刻本异体：别把它改成通用字（#433）
                    rec.evidence = {**ev, "lane_skip": {"lane": name, "why": "cand_variant", "form": vf, "char": char}}
                    continue
            rec.admit, rec.channel, rec.provenance, rec.char = True, name, name, char
            rec.evidence = {**ev, "lane": {"lane": name, **lev, "prev_doubts": list(rec.doubts or [])},
                            "no_glyph_lib": True}
            rec.doubts = [f"lane_{name}"]
            n += 1
    return n


def _p_ref_pass(p, out: list, amap: dict, mmap: dict | None = None) -> int:
    """P 类取整理本字（`SeedAdmitParams.p_ref_admit`）。→ 放行数净增。

    （原 `p_ref_coord`：退到坐标对位的整理本字，P02 11-06 加、无书开，2026-11-23 CV4 删。）"""
    from ..groups import near_registry as NR
    in_group = {c for g in NR.load().groups.values() if g.registered for c in g.chars}

    def ref_of(r):
        return (amap.get(r.id) or (None,))[0] or None

    def irregular_ok(r) -> bool:
        """`p_ref_irregular_gap`：整理本字是异体写法且字族 cov 贴近机器字 → 不看 `p_ref_max_cov`，整理本字在字组里也放（机器字不在组里，组流程没有对这格表态；第 7 轮 P01 里 46 格整理本字在 寳／𭔃／竒／囘／厯 等组内）。"""
        if p.p_ref_irregular_gap is None or mmap is None:
            return False
        m = mmap.get(r.id)
        gap = _irregular_ref_gap(r.char, ref_of(r), getattr(m, "candidates", None)) if m is not None else None
        return gap is not None and gap <= p.p_ref_irregular_gap

    def cand(r) -> bool:
        if r.admit or r.provenance == "human" or r.channel == "human" or ((r.id or "")[-1:] in ("a", "b") and not p.p_ref_jiazhu):
            return False
        ds = {d for d in (r.doubts or []) if isinstance(d, str)}
        if _VIS_RULING_HARD & ds or "occluded" in ds or "excluded" in ds or (r.evidence or {}).get("occluded"):
            return False
        if ((r.evidence or {}).get("group") or {}).get("id"):
            return False
        if p.p_ref_min_cov is not None:
            cov = (r.evidence or {}).get("cov")
            if "库里没有这个字" in ds or (isinstance(cov, (int, float)) and cov < p.p_ref_min_cov):
                return False            # 库认不出的格（多是切分坏格）不取整理本字，盖住切分错
        ref = ref_of(r)
        if not (ref and r.char and r.char != ref and r.char not in in_group and (ref not in in_group or irregular_ok(r))):
            return False
        return not (p.p_ref_skip_variant and _direct_variant_edge(r.char, ref))

    def cov_ok(r) -> bool:
        """`p_ref_max_cov`：机器字库覆盖率须低于它（相邻判断仍按不含这条的 cand，成片就是成片）。"""
        lim = p.p_ref_max_cov
        if lim is None:
            return True
        cov = (r.evidence or {}).get("cov")
        return isinstance(cov, (int, float)) and cov < lim

    n = 0
    for c in out:
        rs = sorted(c.chars or [], key=lambda r: (r.slot, r.sub or ""))
        flags = [cand(r) for r in rs]
        for i, r in enumerate(rs):
            if not flags[i] or not (cov_ok(r) or irregular_ok(r)):
                continue
            if not p.p_ref_adjacent and ((i > 0 and flags[i - 1]) or (i + 1 < len(rs) and flags[i + 1])):
                continue
            ref = ref_of(r)
            r.evidence = {**(r.evidence or {}), "p_ref": {"ref": ref, "machine": r.char, **({"irregular": True} if not cov_ok(r) else {}), "cov": (r.evidence or {}).get("cov")},
                          "lifted_from": {"char": r.char, "doubts": list(r.doubts or [])}}
            r.char, r.admit, r.channel, r.provenance, r.doubts = ref, True, "p_ref", "match", []
            n += 1
    return n


def _pair_form_pass(p, out: list, mmap: dict, ctx=None) -> int:
    """放行字按刻形改（`SeedAdmitParams.pair_form`，`groups.pair_clf` 的证据 `glyph_match.stage.pair`）。→ 改字的格数。

    只改字，不改 admit／通道／provenance。读第 5 步 5a.3 的证据行 `{pair, tier, p, lean, char?, cand, rank}`：`char` 只在把握过该对的
    门槛（档 ≥2）时才有。条件见参数说明；同一格里含放行字的几对给了不同的字就都不动（宁缺不错）。"""
    from ..groups import pair_attr
    table = {} if p.pair_form == "-" else pair_attr.load(p.pair_form)
    canon = ctx.book.canonical_char if (ctx is not None and getattr(ctx.book, "codepoints", None)) else None
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or _pinned_char(rec):
                continue
            m = mmap.get(rec.id)
            rows = ((getattr(m, "stage", None) or {}).get("pair") or []) if m is not None else []
            want: dict[str, dict] = {}
            for r in rows:
                pr, ch = r.get("pair"), r.get("char")
                if not ch or len(pr or "") != 2 or rec.char not in pr or ch == rec.char or ch not in pr:
                    continue
                if pair_attr.attr_of(table, pr[0], pr[1]) != "shape":
                    continue
                want[ch] = r
            if len(want) != 1:
                continue
            new, row = next(iter(want.items()))
            if canon is not None and canon(new) != new:
                continue
            if p.pair_form != "-" and not (table.get(pair_attr.pair_key(*row["pair"])) or {}).get("variant"):
                # 异字对（表里没标 variant: true）：字形与放行字相反只记证据进复审，不自动改（Sheldon 11-18 同意）
                rec.evidence = {**(rec.evidence or {}), "pair_form_review": {"from": rec.char, "to": new, "pair": row["pair"], "p": row.get("p")}}
                continue
            rec.evidence = {**(rec.evidence or {}),
                            "pair_form": {"from": rec.char, "to": new, "pair": row["pair"], "tier": row.get("tier"),
                                          "p": row.get("p"), "rank": row.get("rank")}}
            rec.char = new
            n += 1
    return n


def _pair_clf_admit_pass(p, out: list, amap: dict, mmap: dict, coord: dict | None = None, book: str = "") -> int:
    """异体字对分类器按「字对×书」放行（`SeedAdmitParams.pair_clf_admit`，缺省关）。→ 放行数净增。

    只放**待审格**（含整理本缺字的格）；已放行、人裁／种子、夹注半格、专名、遮挡／排除格一律不碰。条件：5a.3 的证据行
    `glyph_match.stage.pair` 里该格有一行 {pair, tier, p, char}，pair 在名单里、`tier` ≥ 名单档、`p` ≥ 名单 `min_p`（有的话）、带 `char`
    （分类器自己的 p_min 已过）；同一格里名单内的几对给了不同的字 → 不放。冲突不放（留待审，`evidence.pair_clf_admit_conflict` 记 {pair, model, ref, coord, lib_top, kinds}）：①整理本字（对位或坐标对位）是
    这一对**以外**的第三个字（`ref_third`；整理本是这对里的另一个字不算冲突，同义异体只看刻形）；②库首位是这对里的另一个字（`lib_top_other`，先保留）。
    整理本缺字、与模型同字、库首位不是另一个字：没发现冲突，不加分。
    放行：`channel="pair_clf"`、`provenance="match"`、`evidence.pair_clf_admit = {clf, pair, tier, p, p_min, char}`（`clf` 是名单记的权重指纹，
    按它或按 pair 能整批撤回）。"""
    from ..groups import pair_clf_admit as _pca
    tab = _pca.load(p.pair_clf_admit)
    clf = tab["clf"]
    pairs = {k: v[book] for k, v in tab["pairs"].items() if book in v}          # 只取本书（工作区 id）列了的对；没列的书一律不放
    if not pairs:
        return 0
    _hard = ("occluded", "excluded", "context_blank_cell", "context_tall_cell")
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or _pinned_char(rec) or (rec.id or "")[-1:] in ("a", "b"):
                continue
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if any(d in _hard or d.startswith("护栏:") or "专名" in d or "proper" in d for d in ds) or (rec.evidence or {}).get("occluded"):
                continue
            m = mmap.get(rec.id)
            rows = ((getattr(m, "stage", None) or {}).get("pair") or []) if m is not None else []
            want: dict[str, dict] = {}
            for r in rows:
                pr, ch = r.get("pair"), r.get("char")
                ent = pairs.get(_pca.pair_key(pr[0], pr[1])) if pr and len(pr) == 2 else None
                if not ent or not ch or ch not in pr:
                    continue
                t = r.get("tier")
                if not isinstance(t, int) or t < ent["tier"]:
                    continue
                if ent["min_p"] is not None:                    # 把握＝max(p, 1−p)（p 是判成乙的概率，char 就是偏向的那个字）
                    pv = r.get("p")
                    if pv is None or max(pv, 1 - pv) < ent["min_p"]:
                        continue
                want[ch] = r
            if len(want) != 1:
                continue
            new, row = next(iter(want.items()))
            pr = row["pair"]
            other = pr[0] if new == pr[1] else pr[1]
            cands = list(getattr(m, "candidates", None) or [])
            lib_top = cands[0][0] if cands else None
            ref = (amap.get(rec.id) or (None,))[0] or None
            cref = (coord or {}).get(rec.id) or None
            # 冲突（CV0 12-24 定）：①整理本字／坐标对位字是这一对以外的第三个字（整理本是这对里的另一个字不算：同义异体只看刻形）；
            # ②库首位是这一对里的另一个字（先保留，回放按两种分开报再定留不留）。
            conf = {}
            for who, ch in (("ref", ref), ("coord", cref)):
                if ch and ch not in pr:
                    conf["ref_third"] = {"who": who, "char": ch}
            if lib_top == other:
                conf["lib_top_other"] = lib_top
            if conf:
                rec.evidence = {**(rec.evidence or {}), "pair_clf_admit_conflict": {"pair": pr, "model": new, "ref": ref, "coord": cref, "lib_top": lib_top, "kinds": sorted(conf)}}
                continue
            rec.evidence = {**(rec.evidence or {}),
                            "pair_clf_admit": {"clf": clf, "pair": pr, "tier": row.get("tier"), "p": row.get("p"), "char": new},
                            # 与 `pair_form` 同键同形：manager 回库（lib_backfill.select）认 evidence.pair_form 不把分类器放的格当刻例回灌（不自我复制）
                            "pair_form": {"from": rec.char, "to": new, "pair": pr, "tier": row.get("tier"), "p": row.get("p"), "rank": row.get("rank"),
                                          "via": "pair_clf_admit"}}
            rec.char, rec.admit, rec.channel, rec.provenance, rec.doubts = new, True, "pair_clf", "match", []
            n += 1
    return n


def _ref_error_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict) -> int:
    """书级词条字表：整理本系统性错字不按整理本放行（`SeedAdmitParams.ref_error_table`）。→ 降审格数。

    只拦表里的字。条件：本格已放行、非人裁，放行字 `rec.char` 在表的键（错字）里，且这字来自整理本
    （现役对位或坐标对位的整理本字就是它）。缺省（`ref_error_table_autofix` 关）一律只送审；autofix 开着时，库首位已是表里给的
    真字 → 改放真字、保持放行（`evidence.ref_error_table.via=lib`）；库 same 且首位就是错字本身 → 图证认它，不动；其余退回待审，
    记 `doubts: ref_error_table`、`evidence.ref_error_table = {wrong, true, lib_top, via: none}`。"""
    tab = p.ref_error_table
    if not tab:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            true = tab.get(rec.char) if (rec.admit and rec.char) else None
            if true is None or _pinned_char(rec):
                continue
            refs = {(amap.get(rec.id) or (None,))[0], coord.get(rec.id)}
            if rec.char not in refs:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            top = cands[0][0] if cands else (getattr(m, "char", None) if m is not None else None)
            if m is not None and m.verdict == "same" and top == rec.char:
                continue
            ev = {"wrong": rec.char, "true": true, "lib_top": top}
            _demote(rec, "ref_error_table")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = [*(rec.doubts or []), "ref_error_table"]
            rec.evidence = {**(rec.evidence or {}), "ref_error_table": {**ev, "via": "none"}}
            n += 1
    return n


def _variant_tie_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, canon=None) -> int:
    """异体对近平分不换整理本形（`SeedAdmitParams.variant_tie_gap`，缺省 0.003 开；CV4 2026-12-22）。→ 退回待审的格数。
    放行字＝整理本字（对位字／坐标字／evidence.ref）、库首位≠它且互为异体、库没判 same →
    不放（doubt `variant_tie`）；`variant_tie_gap` 缺省 0.003（只拦整理本字在候选里且 cov 落后首位 ≤ 该值的；≥1＝不限分差，含整理本字不在候选里），witness3 通道另用 `variant_tie_gap_witness3`（缺省 1.0＝不限）。放在所有通道之后：整理本通道（match_replace／match_ref_weak／match_margin／dual）、witness3、context、seal 取整理本形的路一并拦。
    不碰人裁（channel／provenance human）与字组流程（group_flow，按组自己的解法判刻形）；
    书级已定的不动：这一对在书配置 `ref_carved_pairs`（刻形字对表）或 `follow_ref`（照录整理本形）里，或经书层 `codepoints` 码位表同码（`canon(库首位)==canon(字)`）。"""
    gap_all = float(getattr(p, "variant_tie_gap", 0.0) or 0.0)
    gap_w3 = float(getattr(p, "variant_tie_gap_witness3", gap_all) or 0.0)
    gap_top = float(getattr(p, "variant_tie_top_gap", 0.0) or 0.0)
    if gap_all <= 0 and gap_w3 <= 0 and gap_top <= 0:
        return 0
    from .seed_admit_pick import is_variant_hold_pair as is_variant_pair   # 异体拦：含同属 near 的五对白名单
    carved = _parse_carved_pairs(p.ref_carved_pairs) if getattr(p, "ref_carved_pairs", "") else {}
    from .seed_admit_common import _parse_follow_ref
    follow = _parse_follow_ref(getattr(p, "follow_ref", "") or "")      # 书级已定「照录整理本形」的对（全唐文五对、殿本）
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or _pinned_char(rec) or rec.channel == "group_flow":
                continue
            ch = rec.char
            _m0 = mmap.get(rec.id)
            if getattr(_m0, "guard", None) == "variant_tie":
                # tie_to_ref 已标「库首位与整理本字是异体对近平分」（`match_ref_tie_gap`），收尾 `seed_admit_cell` 已拦下各通道；
                # 之后补放的车道（印章 seal、遮挡等）绕过了它→「放行且换字」（三国志16 16:123:6:13 為→爲，CV0 要求这类退待审）。这里统一补拦，不看字是库首位还是整理本字。
                _demote(rec, "variant_tie")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "variant_tie"]))
                rec.evidence = {**(rec.evidence or {}), "variant_tie": {"char": ch, "lib_top": (list(getattr(_m0, "candidates", None) or [[None]])[0][0]), "side": "guard",
                                "channel": (rec.evidence or {}).get("demoted_from", {}).get("channel")}}
                n += 1
                continue
            _er = (rec.evidence or {}).get("ref")
            refs = {(amap.get(rec.id) or (None,))[0], coord.get(rec.id), _er.get("char") if isinstance(_er, dict) else None}
            if ch not in refs:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            if m is None or getattr(m, "verdict", None) == "same" or not cands:
                continue
            top, top_v = cands[0]
            if top == ch:                                    # 另一向：放行字就是库首位，第二名是它的异体且近平分（`variant_tie_top_gap`，缺省关）
                if gap_top > 0 and len(cands) > 1 and top_v - float(cands[1][1]) <= gap_top and is_variant_pair(cands[1][0], ch) \
                        and frozenset((cands[1][0], ch)) not in carved and follow.get(ch) != cands[1][0] \
                        and not (canon is not None and canon(cands[1][0]) == canon(ch)):
                    _demote(rec, "variant_tie")
                    rec.admit, rec.channel, rec.provenance = False, None, ""
                    rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "variant_tie"]))
                    rec.evidence = {**(rec.evidence or {}), "variant_tie": {"char": ch, "lib_top": top, "side": "top", "rival": cands[1][0],
                                    "channel": (rec.evidence or {}).get("demoted_from", {}).get("channel"), "gap": round(top_v - float(cands[1][1]), 4)}}
                    n += 1
                continue
            gap = gap_w3 if rec.channel == "witness3" else gap_all
            if gap <= 0 or not is_variant_pair(top, ch):
                continue
            if frozenset((top, ch)) in carved or follow.get(ch) == top or (canon is not None and canon(top) == canon(ch)):
                continue
            cv = dict(cands)
            if gap < 1.0 and (ch not in cv or top_v - float(cv[ch]) > gap):
                continue                   # 小数＝只拦近平分；≥1＝不限分差（含整理本字不在候选里）
            _demote(rec, "variant_tie")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "variant_tie"]))
            rec.evidence = {**(rec.evidence or {}), "variant_tie": {"char": ch, "lib_top": top, "channel": (rec.evidence or {}).get("demoted_from", {}).get("channel"), "gap": round(top_v - float(cv[ch]), 4) if ch in cv else None}}
            n += 1
    return n


def simp_tie_hit(top: str | None, ch: str | None, s2t: dict) -> bool:
    """`ref_simp_tie_hold` 的判官：库首位 `top` 是放行字 `ch` 的简笔形（简→繁表里 top→ch），而 `ch` 自己不是表里的简体字。"""
    return bool(top and ch and top != ch and s2t.get(top) == ch and ch not in s2t)


def simp_ref_hit(top: str | None, ch: str | None, s2t: dict) -> bool:
    """`ref_simp_tie_hold` 的另一向：放行字 `ch` 是整理本带进来的简体，库首位 `top` 恰是它的繁体（阙←闕、书←書）。
    登记为异体的对（将／將）不算，归 `_variant_tie_pass`。"""
    from .seed_admit_pick import is_variant_pair
    return bool(top and ch and top != ch and s2t.get(ch) == top and not is_variant_pair(top, ch))


def _simp_tie_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, canon=None) -> int:
    """`SeedAdmitParams.ref_simp_tie_hold`（缺省开）：整理本字与库首位是简繁一对时不放，两向都管。→ 退回待审的格数。

    - 整理本字是繁体、库首位是它的简笔俗字（万→萬、与→與）：`evidence.variant_tie.kind="simp"`；
    - 整理本字是简体、库首位是它的繁体（阙←闕，不在 126 字强简体清单里的）：`kind="simp_ref"`。只退不换字：刻本、写本真有刻成
      「楼」「灾」「緼」的，库里没有这个形时首位就是繁体，换了反而错。"""
    from ..utils.ref_script import s2t_table
    from .seed_admit_common import _parse_follow_ref
    s2t = s2t_table()
    carved = _parse_carved_pairs(p.ref_carved_pairs) if getattr(p, "ref_carved_pairs", "") else {}
    follow = _parse_follow_ref(getattr(p, "follow_ref", "") or "")
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or _pinned_char(rec) or rec.channel == "group_flow":
                continue
            ch = rec.char
            _er = (rec.evidence or {}).get("ref")
            refs = {(amap.get(rec.id) or (None,))[0], coord.get(rec.id), _er.get("char") if isinstance(_er, dict) else None}
            if ch not in refs:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            if m is None or not cands:
                continue
            top, top_v = cands[0]
            kind = "simp" if simp_tie_hit(top, ch, s2t) else "simp_ref" if simp_ref_hit(top, ch, s2t) else None
            if kind is None:
                continue
            if frozenset((top, ch)) in carved or follow.get(ch) == top or (canon is not None and canon(top) == canon(ch)):
                continue
            _demote(rec, "variant_tie")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "variant_tie"]))
            rec.evidence = {**(rec.evidence or {}), "variant_tie": {
                "kind": kind, "char": ch, "lib_top": top, "cov": round(float(top_v), 4),
                "channel": (rec.evidence or {}).get("demoted_from", {}).get("channel")}}
            n += 1
    return n


def _ref_simplified_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, vmap=None, canon=None) -> int:
    """简体字闸（`SeedAdmitParams.ref_simplified_veto`，缺省开；CV4 2026-12-17，CV0 定修法）。→ 退回待审的格数（换繁体的格仍放行，不计）。

    所有通道共用的最后一道：本格已放行、非人裁，放行字 `rec.char` 就是整理本字（现役对位或坐标对位），且是简体——
    在「强简体字」清单（`config/dicts/simplified_strong.txt`，`clustering.seeding.simplified_strong`）。
    只认清单、不泛用 `simp_pairs()`：宫／虚／横 这类「字典互为异体」的字，项目政策是照录参校本异体（MJ 12-13 口径），不能推翻。
    - 库首位＝放行字本身（不论判 same 与否）→ **退回待审**，不豁免（12-17 汉书 17:118:6:8a 奂、35:45:5:1 惨：字形库被 auto_backfill 回填污染，库首位本就是简体，same 靠不住；
      刻形本就是简俗写的格［脉经 4:8:2:1 粮、4:72:6:17 热］也一并送审，人看图认——MJ 要的是送审不是强换繁体）；
    - 库首位恰是它的繁体（`simp_pairs()` 或 variants 语义正字）且库没判 diff → **换成库首位繁体、保持放行**（`evidence.ref_simplified={char, to, via: lib_swap}`）；
    - 其余（库首位不是对应繁体、库没认出）→ 退回待审、不改字（doubt `ref_simplified`，`evidence.ref_simplified={char, lib_top, via: list|lib_diff}`）。
    **书层 `codepoints` 先折叠**（`canon`＝`book.canonical_char`；CV3／ZM 12-17：殿本 删→刪）：放行字被本书码位表统一到别的码位（`canon(字)!=字`，收尾落码位时本来就会改成书定的码位），
    或库首位是另一个字、与放行字经码位表同码（`库首位!=字 且 canon(库首位)==canon(字)`；库首位就是它自己不算同码，12-17 v0.11.22 回归修）→ 书级已定，闸不动、不退审。
    只改整理本字，不碰人裁。起因：脉经 2:29:2:13a／4:36:11:4b 疑参校简体「实」被照录，GM2 全库扫出 186 格明显简体。"""
    if not p.ref_simplified_veto:
        return 0
    from ..clustering.seeding import simplified_strong
    pure, sp = simplified_strong() | frozenset(getattr(p, "ref_simplified_veto_chars", ()) or ()), simp_pairs()
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or not rec.char or _pinned_char(rec):
                continue
            ch = rec.char
            _er = (rec.evidence or {}).get("ref")
            refs = {(amap.get(rec.id) or (None,))[0], coord.get(rec.id),
                    _er.get("char") if isinstance(_er, dict) else None}   # 现役对位空、只有格上下文整理本字也算（史記 30 u7051 装，GM2 12-17）
            if ch not in refs:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            top = cands[0][0] if cands else (getattr(m, "char", None) if m is not None else None)
            if canon is not None and (canon(ch) != ch or (top and top != ch and canon(top) == canon(ch))):
                continue                             # 书层 codepoints 已定这对字（殿本 删→刪）：折叠后同码，不当简体字拦
            lib_trad = bool(top) and top != ch and ((top, ch) in sp or (vmap is not None and vmap.semantic(ch) == top))
            if ch not in pure:
                continue
            if lib_trad and getattr(m, "verdict", None) != "diff":
                rec.evidence = {**(rec.evidence or {}), "ref_simplified": {"char": ch, "to": top, "via": "lib_swap"}}
                rec.char = top                       # 换繁体、保持放行：不计入降审数
                continue
            _demote(rec, "ref_simplified")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ref_simplified"]))
            rec.evidence = {**(rec.evidence or {}), "ref_simplified": {"char": ch, "lib_top": top, "via": "lib_diff" if lib_trad else "list"}}
            n += 1
    return n


def _ref_conv_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, conv_ids: frozenset = frozenset()) -> int:
    """转繁出来的整理本字要有字形这一路证据（`SeedAdmitParams.ref_conv_hold`，缺省开；CV4 2026-12-23）。→ 退回待审的格数。

    用户 12-22「不区分简体繁体、按形近字组来、刻什么形写什么形」：整理本简体转繁（`utils.ref_script`，册配置 `references[].script` 开了才有）只为对位
    （让简体本能和图上的格对上），转出来的字不能单独决定写哪个字形。`conv_ids`＝对位产物里 `AlignRec.conv` 的字位（这一位的整理本字是转繁转出来的，
    没转过的位、没转繁的册都不在里面，本遍不碰）。
    条件：已放行、非人裁，字位在 `conv_ids`，放行字就是整理本字，字形库首位不是它（`match_ref`＝库首位同整理本字，天然过；`match_replace`／`group_flow`
    取库形／组形，字≠整理本字也不碰），通道也不是 `rare_ref`（该通道要 5-b 首位＝整理本字）→ 退回待审：doubt `ref_simplified`（R05），
    `evidence.ref_simplified={char, lib_top, via: "conv", channel}`。"""
    if not p.ref_conv_hold or not conv_ids:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.id not in conv_ids or not rec.admit or not rec.char or _pinned_char(rec) or rec.channel == "rare_ref":
                continue
            ch = rec.char
            al = amap.get(rec.id)
            ref = al[0] if al else coord.get(rec.id)
            if ref != ch:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            top = cands[0][0] if cands else (getattr(m, "char", None) if m is not None else None)
            if top == ch:
                # 备用参校本补来的字（src=ref2）：库首位同意也不够——这个字有登记异体伴字（吳／吴、既／旣），形只能看图，参校本的形不算证据 → 退待审（CV4 12-24，MJ 脉经1 1:9:12:19）
                if isinstance(conv_ids, dict) and conv_ids.get(rec.id) == "ref2" and rec.channel == "match_ref":
                    from .seed_admit_pick import variant_partners
                    from .seed_admit_common import _parse_follow_ref
                    parts = variant_partners(ch)
                    carved = _parse_carved_pairs(p.ref_carved_pairs) if getattr(p, "ref_carved_pairs", "") else {}
                    follow = _parse_follow_ref(getattr(p, "follow_ref", "") or "")
                    parts = frozenset(x for x in parts if frozenset((x, ch)) not in carved and follow.get(ch) != x)
                    if parts:
                        chan = rec.channel
                        _demote(rec, "variant_tie")
                        rec.admit, rec.channel, rec.provenance = False, None, ""
                        rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "variant_tie"]))
                        rec.evidence = {**(rec.evidence or {}), "variant_tie": {"char": ch, "lib_top": top, "via": "ref2", "partners": sorted(parts)[:6], "channel": chan}}
                        n += 1
                continue
            chan = rec.channel
            _demote(rec, "ref_simplified")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ref_simplified"]))
            via = conv_ids.get(rec.id, "conv") if isinstance(conv_ids, dict) else "conv"
            rec.evidence = {**(rec.evidence or {}), "ref_simplified": {"char": ch, "lib_top": top, "via": via, "channel": chan}}
            n += 1
    return n


def _ref_diff_hold_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict, vmap) -> int:
    """「机器字≠参校字」的通道级降审（`SeedAdmitParams.ref_diff_hold_channels`，缺省空＝不动；CV4 2026-12-10）。→ 降审格数。

    条件：本格已放行、非人裁，放行通道在 `ref_diff_hold_channels` 里；整理本字（现役对位 replace 段，或坐标对位）与机器首选（库候选首位，
    取共识退档前的记录）不同义、不同属一个形近字组／纯文意组（`groups.release_gate.ref_diff_blind`）。
    降回待审，doubt `ref_diff_hold`＋`replace_align`（落 ref_ocr_diff），`evidence.ref_diff_hold={channel, char, machine, ref}`。
    依据：QTW 全唐文 147 格金标回测人裁＝机器 48%／参校 39%／都不是 14%；各通道要用本书金标回放 ≥30 格 0 错才能不列在这里。"""
    chans = set(p.ref_diff_hold_channels or ())
    if not chans:
        return 0
    from ..groups.release_gate import ref_diff_blind
    same = lambda a, b: vmap.semantic(a) == vmap.semantic(b)    # noqa: E731
    n = 0
    for col in out:
        for rec in col.chars or []:
            if not rec.admit or rec.channel not in chans or _pinned_char(rec):
                continue
            al = amap.get(rec.id)
            ref = al[0] if (al and al[1] == "replace") else (None if al else coord.get(rec.id))
            if not ref:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            machine = (cands[0][0] if cands else None) or (getattr(m, "char", None) if m is not None else None) or ""
            if not ref_diff_blind(machine, ref, same):
                continue
            ch = rec.channel
            _demote(rec, "ref_diff_hold")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "ref_diff_hold", "replace_align"]))
            rec.evidence = {**(rec.evidence or {}), "ref_diff_hold": {"channel": ch, "char": rec.char, "machine": machine, "ref": ref}}
            n += 1
    return n


# ── 字史通道 char_track（2026-12-15，QTW 全唐文参校缺字格；doc/4-定字/字史放行.md）──────────────────────────
_CHAR_TRACK_CACHE: dict = {}


def char_track_table(book_id: str) -> dict:
    """本书字史表 `config/char_track/<书>.json`（`{字: {"agree": n, "disagree": m}}`，manager `pending char-track build` 生成）。
    找数据目录再找仓内；没有文件＝空表＝本通道整遍不运行（逐字节不变）。"""
    import json
    from pathlib import Path
    from ..core.book_config import data_roots
    rel = Path("config") / "char_track" / f"{book_id}.json"
    for r in data_roots():
        f = r / rel
        if f.exists():
            key = (str(f), f.stat().st_mtime_ns)
            if key not in _CHAR_TRACK_CACHE:
                d = json.loads(f.read_text(encoding="utf-8"))
                _CHAR_TRACK_CACHE[key] = d.get("chars", d) if isinstance(d, dict) else {}
            return _CHAR_TRACK_CACHE[key]
    return {}


def char_track_decide(*, cands: list, track: dict, doubts, guard, cov_min: float, min_agree: int,
                      group_chars, near_form_chars) -> tuple[str, float, int] | None:
    """字史通道判据，纯函数（离线回测与线上共用）。`cands`：库候选 [(字, cov)]；`track`：字史表。
    → (放行字, cov, agree) 或 None。条件见 doc/4-定字/字史放行.md 第 2 节。"""
    if not cands:
        return None
    ranked = sorted(cands, key=lambda t: -t[1])
    top, cov1 = ranked[0]
    if (not top or is_gap(top) or top in _JYS or not _is_hanzi(top) or top in group_chars
            or top in near_form_chars or float(cov1) < cov_min):
        return None
    if guard is not None or _hard_blocked(doubts or [], guard):
        return None
    if len(ranked) > 1 and ranked[1][0] in near_form_chars:
        return None
    t = track.get(top) or {}
    if int(t.get("agree", 0)) < min_agree or int(t.get("disagree", 0)) != 0:
        return None
    return top, float(cov1), int(t["agree"])


def _char_track_pass(p: "SeedAdmitParams", out: list, mmap: dict, amap: dict, coord: dict[str, str], track: dict) -> int:
    """参校本此位无可用字（占位〓▣□⬤▲或无对位）、仍待审、非人裁的格：库首位字在本书字史里 agree≥N 且 0 次被人推翻 → 放。
    `channel=match_char_track`，evidence.char_track，不进字形库（no_glyph_lib）。→ 升级格数。"""
    if not track:
        return 0
    from ..clustering.seeding import NEAR_FORM_CHARS
    from ..groups.registry import GROUPS
    from ..utils.gap import is_ref_missing
    group_chars = frozenset(c for g in GROUPS.values() for c in g.members)
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            a = amap.get(rec.id)
            ref = (a[0] if isinstance(a, (tuple, list)) else a) or ""
            cc = coord.get(rec.id) or ""
            if (ref and not is_ref_missing(ref)) or (cc and not is_ref_missing(cc)):
                continue                  # 参校本此位有可用字：归别的通道
            m = mmap.get(rec.id)
            if m is None or not m.candidates:
                continue
            got = char_track_decide(cands=list(m.candidates), track=track, doubts=rec.doubts, guard=m.guard,
                                    cov_min=p.char_track_cov, min_agree=p.char_track_min,
                                    group_chars=group_chars, near_form_chars=NEAR_FORM_CHARS)
            if got is None:
                continue
            ch, cov1, agree = got
            rec.admit, rec.channel, rec.provenance, rec.char = True, "match_char_track", "match_char_track", ch
            rec.doubts = []
            rec.evidence = {**rec.evidence, "no_glyph_lib": True,
                            "char_track": {"char": ch, "agree": agree, "disagree": 0, "cov": round(cov1, 4)}}
            n += 1
    return n
