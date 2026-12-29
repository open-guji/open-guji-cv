# -*- coding: utf-8 -*-
"""放行后置闸收敛（PATCH C，CV4 2026-12-22）：把分散在 `seed_admit_post` 各阶段里的后置遍按块搬到这里，**只搬不改**。

规则（见 ai-team domain/CV/CV4/后置闸搬家-清单-1222.md）：
- 块里每个遍的函数体、开关、调用次序、疑问码逐字不变（语句原样复制，缩进一致），不夹带任何规则改动；收紧另走 PATCH D。
- 次序即语义：每一块在原阶段里占的位置不变（块前、块后的语句仍留在原阶段），块内次序＝原次序。
- 夹在升级遍中间的降级遍、写在通道里的闸（witness3_near_pair、rare_ref 文意闸）这里不搬。

块表：
- `C1`（checks 阶段，原 `checks_phase` 里 stroke_veto…ref_diff_hold 一段）：笔画反向护栏、字形对改放、参校错表、简体字闸、
  异体对近平分、简笔俗字平分、机器≠参校通道拦。
- `C2`（holds 阶段，原 `holds_phase` 里 iron_near_pair…near_agree 一段，现共 11 道闸）：铁证近形对近平手、差一横字对无参照、字组异体弱证据、夹注不齐、
  字框几何、扁条、细长竖条旗、一框吞两字、过小框、无整理本字的一二三、3b 近字组结论冲突。**次序固定**：iron_near_pair → near_pair_noref → iron_noref → group_flow_variant_weak → jiazhu_uneven → seg_box → flat_bar → scratch_suspect → tall_box → small_box → noref_bar → near_agree；
  jiazhu_uneven、seg_box 对未放行格也写 doubts／evidence，不能改成「已降过就跳过」。
"""
from __future__ import annotations

from .seed_admit_cell_state import (
    _flat_bar_pass,
    _ghost_u_jump_pass,
    _jiazhu_uneven_pass,
    _noref_bar_pass,
    _scratch_suspect_pass,
    _seal_channel_guard_pass,
    _seg_box_pass,
    _small_box_pass,
    _tall_box_pass,
    near_agree_pass,
)
from .seed_admit_groups import gated_shape_pass
from .seed_admit_lanes import (
    _group_flow_variant_weak_pass,
    _iron_near_pair_pass,
    _near_pair_noref_pass,
    _iron_noref_pass,
    _pair_form_pass,
    _ref_conv_pass,
    _ref_diff_hold_pass,
    _ref_error_pass,
    _ref_simplified_pass,
    _simp_tie_pass,
    _variant_tie_pass,
)
from .seed_admit_shapes import _stroke_veto_pass
from . import admit_score as _score

_score.install(globals())     # 证据计分一期：块里各遍的变化记进 evidence.trail

#: 块名 → 说明；`seed_admit_post` 按块名调用
GATE_BLOCKS = {
    "C2": "holds 阶段（14 道）：iron_near_pair → near_pair_noref → iron_noref → group_flow_variant_weak → jiazhu_uneven → seg_box → flat_bar → scratch_suspect → tall_box → small_box → noref_bar → seal_channel_guard → ghost_u_jump → near_agree",
    "C1": "checks 阶段：stroke_veto → pair_form → ref_error → ref_simplified → variant_tie → simp_tie → ref_diff_hold",
}


def checks_downgrade_block(ctx, page, p, *, gate, out, patch_missing, mmap, mmap_raw, amap, coord_cache, vmap,
                           n_auto, n_review, _coord_refs):
    """C1 块：原 `checks_phase` 里 `if p.stroke_veto:` 到 `if human_lost:` 之前的语句，逐字搬出；`_coord_refs` 由调用方传入（仍在 seed_admit_post）。
    返回新的 (n_auto, n_review)。"""
    if p.stroke_veto:
        # 笔画反向护栏（降）：已放行非人裁格，笔画判与放行字相反 → 降审（排在各补放通道之后，缺省关）
        d_sv = gated_shape_pass(gate, "stroke_veto", out, lambda: _stroke_veto_pass(p, out, ctx, page, patch_missing), veto=True)
        n_auto -= d_sv
        n_review += d_sv
    if p.pair_form:
        # 放行字按刻形改（升前的字、不降审）：5a.3 在第 5 步给了字的格，放行字是同一对里的另一个字 → 改放刻形字（缺省关）
        _pf_n = _pair_form_pass(p, out, mmap, ctx)
    if p.ref_error_table:
        # 书级词条字表（降，CV4 12-02，缺省空＝不生效）：整理本系统性错字不按整理本放行；库首位是真字则改放真字，否则送审
        d_re = _ref_error_pass(p, out, mmap, amap or {}, _coord_refs(ctx, page, coord_cache))
        n_auto -= d_re
        n_review += d_re
    if p.ref_simplified_veto:
        # 简体字闸（CV4 12-17，缺省开）：放行字是整理本的简体字（纯简体清单，或库首位是它的繁体）→ 库首位是对应繁体就换繁体，否则退回待审
        d_rs = _ref_simplified_pass(p, out, mmap, amap or {}, _coord_refs(ctx, page, coord_cache), vmap,
                                    ctx.book.canonical_char if ctx.book.codepoints else None)
        n_auto -= d_rs
        n_review += d_rs
    if p.ref_conv_hold:
        # 转繁出来的整理本字要有字形这一路证据（CV4 12-23，缺省开）：对位产物标了 conv 的字位，放行字＝整理本字而库首位不是它（且不是 rare_ref）→ 退回待审
        from .decide import _opt
        _ar = _opt(ctx, "align_ref", page)
        # 备用参校本（align_ref `src="ref2"`，主本整页锚不上时换本重锚）的字位同样只对位、不单独定字形（CV4 12-24）
        _conv = {c.id: ("ref2" if getattr(c, "src", "") == "ref2" else "conv") for c in (getattr(_ar, "chars", None) or [])
                 if getattr(c, "conv", False) or getattr(c, "src", "") == "ref2"}
        if _conv:
            d_rc = _ref_conv_pass(p, out, mmap, amap or {}, _coord_refs(ctx, page, coord_cache), _conv)
            n_auto -= d_rc
            n_review += d_rc
    if p.variant_tie_gap > 0:
        # 异体对近平分不换整理本形（CV4 12-22，缺省开）：整理本通道／witness3／context／seal 放了整理本形、库首位是其异体且分差≤gap → 退待审
        d_vt = _variant_tie_pass(p, out, mmap, amap or {}, _coord_refs(ctx, page, coord_cache),
                                 ctx.book.canonical_char if ctx.book.codepoints else None)
        n_auto -= d_vt
        n_review += d_vt
    if p.ref_simp_tie_hold:
        # 库首位是整理本字的简笔俗字不换整理本字（CV4 12-22，缺省开；康熙 03 万→萬、与→與）
        d_st = _simp_tie_pass(p, out, mmap, amap or {}, _coord_refs(ctx, page, coord_cache),
                              ctx.book.canonical_char if ctx.book.codepoints else None)
        n_auto -= d_st
        n_review += d_st
    if p.ref_diff_hold_channels:
        # 机器≠参校、非同组时这些通道不放行（降，CV4 12-10，缺省空＝不生效；QTW 金标回测，各通道须本书金标回放 ≥30 格 0 错才可不列）
        d_rd = _ref_diff_hold_pass(p, out, mmap_raw, amap or {}, _coord_refs(ctx, page, coord_cache), vmap)
        n_auto -= d_rd
        n_review += d_rd
    return n_auto, n_review


def holds_downgrade_block(ctx, page, p, *, out, mmap, mmap_raw, amap, dmap, cstate, coord_cache, n_auto, n_review, _coord_refs):
    """C2 块：原 `holds_phase` 里 `if p.iron_near_pair_gate:` 到「字框外来墨高置信闸」之前的语句，逐字搬出；`_coord_refs` 由调用方传入。
    返回新的 (n_auto, n_review)。"""
    if p.iron_near_pair_gate:
        # 铁证近形对近平手闸（降，CV4 12-22，缺省开、不分书）：iron 放行字与近形对伴字 cov 近平手且整理本不撑放行字 → 送审，疑问码 iron_near_pair
        d_ip = _iron_near_pair_pass(ctx, page, out, mmap_raw, amap, frozenset(frozenset(q) for q in p.iron_near_pair_pairs), p.iron_near_pair_gap, dmap, p.iron_near_pair_ctx_margin,
                                   any_gap=p.iron_pair_gap, any_skip=frozenset(frozenset(q) for q in ("己已", "己巳", "已巳")),
                                   ordinal_chars="干千" if p.iron_ordinal_hold else "", ordinal_prev="第卷",
                                   digit_chars="干" if p.iron_ordinal_hold else "", digit_set="一二三四五六七八九")
        n_auto -= d_ip
        n_review += d_ip
    if p.near_pair_noref_hold:
        # 差一横字对无参照闸（降，CV4 12-22，缺省开、不分书）：放行字属氏氐／木本／正止／末未、这格没有整理本对位字 → 送审，疑问码 iron_near_pair
        d_np = _near_pair_noref_pass(ctx, page, out, amap, frozenset(frozenset(q) for q in p.iron_near_pair_pairs))
        n_auto -= d_np
        n_review += d_np
    if p.iron_noref_hold:
        # 铁证单证据闸（降，CV0 12-29，缺省开、不分书）：iron 放行、整理本与坐标对位都不撑 → 送审，疑问码 iron_noref
        d_nr = _iron_noref_pass(ctx, page, out, amap, _coord_refs(ctx, page, coord_cache) if any(
            r.admit and r.channel == "iron" for col in out for r in col.chars or []) else {})
        n_auto -= d_nr
        n_review += d_nr
    if p.group_flow_variant_weak_margin > 0:
        # 字组放行异体弱证据闸（降，CV4 12-22，缺省开、不分书）：group_flow 放的字在组里有登记异体伴字、整理本不撑、解法 margin 太小 → 送审，疑问码 iron_near_pair
        d_gw = _group_flow_variant_weak_pass(ctx, page, out, amap, p.group_flow_variant_weak_margin)
        n_auto -= d_gw
        n_review += d_gw
    d_ju = _jiazhu_uneven_pass(ctx, page, out, mmap, amap, _coord_refs(ctx, page, coord_cache),
                               cstate.uneven_spans())
    n_auto -= d_ju
    n_review += d_ju
    if p.seg_box_check:
        # 字框几何闸（降，CV2 11-27，缺省关、按书开）：碎格／框线扁条／墨点／一字劈两框／过高框送审，归 seg_defect
        d_sb = _seg_box_pass(ctx, page, out, p.seg_box_check, cstate.seg_box)
        n_auto -= d_sb
        n_review += d_sb
    if p.flat_bar_veto:
        # 扁条闸（降，CV4 12-21，缺省开、不分书）：放行字是 一二三丁、字框像框线残段（框顶线／列端扁条／长线）→ 送审，归 seg_defect
        d_fb = _flat_bar_pass(ctx, page, out)
        n_auto -= d_fb
        n_review += d_fb
    # 细长竖条旗闸（降，CV4 12-24，CV0 定，恒开、不分书）：cell_shrink 打了 scratch_suspect 的已放行格（用户裁定人裁钉除外）一律送审，归 seg_defect
    d_ss = _scratch_suspect_pass(ctx, page, out)
    n_auto -= d_ss
    n_review += d_ss
    # 一框吞两字闸（降，CV4 12-24，CV0 令，恒开、不分书）：框高 ≥ 本列中位 1.5 倍且比邻格高、整理本字空、cell_type=char 的已放行格（用户裁定人裁钉除外）送审，归 seg_defect
    d_tb = _tall_box_pass(ctx, page, out)
    n_auto -= d_tb
    n_review += d_tb
    # 过小框闸（降，CV4 12-24，CV2 盘点转来，恒开、不分书）：框在本列相对口径下过小（扁长条／墨点／碎框），一二三＋整理本同字的除外（用户裁定人裁钉不动）→ 送审，归 seg_defect
    d_sm = _small_box_pass(ctx, page, out)
    n_auto -= d_sm
    n_review += d_sm
    # 无整理本字的一二三闸（降，CV4 12-25，CV0 定，恒开、不分书）：放行字是 一二三、整理本这一位没有字的已放行格（lone_yi、用户裁定人裁钉除外）一律送审，归 seg_defect
    d_nb = _noref_bar_pass(ctx, page, out)
    n_auto -= d_nb
    n_review += d_nb
    # U6: seal 通道自动放行护栏（降，恒开）：重复片段／缺独立高置信非印章证据的 seal 通道带字格送审，归 seg_defect
    d_sg = _seal_channel_guard_pass(ctx, page, out, mmap=mmap, amap=amap,
                                    cmap=_coord_refs(ctx, page, coord_cache))
    n_auto -= d_sg
    n_review += d_sg
    # U7: u 跳号幽灵格闸（降，恒开）：同列同车道 |next.u - prev.u| <= 2 且 |cur.u - prev.u| > 100 且无锚定/人裁/强参校背书 → 送审，归 seg_defect
    d_gu = _ghost_u_jump_pass(ctx, page, out, umap=_resolve_page_umap(ctx, page, p), amap=amap,
                              coord=_coord_refs(ctx, page, coord_cache), mmap=mmap)
    n_auto -= d_gu
    n_review += d_gu
    if p.near_agree_veto:
        # 3b 近字组结论冲突闸（降，CV4 12-22，缺省开、不分书）：放行字与 3b 该近字组的 agree 结论是同组另一个字 → 送审，落 near_form_guard
        d_na = near_agree_pass(ctx, page, out, p)
        n_auto -= d_na
        n_review += d_na
    return n_auto, n_review


def _resolve_page_umap(ctx, page: int, p) -> dict | None:
    """安全读取本页 `{格号: u}` 映射（缺 store/账/环境变量时返回 None，不阻断收尾）。"""
    try:
        from .seed_admit_groups import _uid_map
        return _uid_map(p, ctx, page)
    except Exception:                     # noqa: BLE001
        return None
