# -*- coding: utf-8 -*-
"""放行后置闸收敛（PATCH C，CV4 2026-12-22）：把分散在 `seed_admit_post` 各阶段里的后置遍按块搬到这里，**只搬不改**。

规则（见 ai-team domain/CV/CV4/后置闸搬家-清单-1222.md）：
- 块里每个遍的函数体、开关、调用次序、疑问码逐字不变（语句原样复制，缩进一致），不夹带任何规则改动；收紧另走 PATCH D。
- 次序即语义：每一块在原阶段里占的位置不变（块前、块后的语句仍留在原阶段），块内次序＝原次序。
- 夹在升级遍中间的降级遍、写在通道里的闸（witness3_near_pair、rare_ref 文意闸）这里不搬。

块表：
- `C1`（checks 阶段，原 `checks_phase` 里 stroke_veto…ref_diff_hold 一段）：笔画反向护栏、字形对改放、参校错表、简体字闸、
  异体对近平分、简笔俗字平分、机器≠参校通道拦。
"""
from __future__ import annotations

from .seed_admit_groups import gated_shape_pass
from .seed_admit_lanes import (
    _pair_form_pass,
    _ref_conv_pass,
    _ref_diff_hold_pass,
    _ref_error_pass,
    _ref_simplified_pass,
    _simp_tie_pass,
    _variant_tie_pass,
)
from .seed_admit_shapes import _stroke_veto_pass

#: 块名 → 说明；`seed_admit_post` 按块名调用
GATE_BLOCKS = {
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
        _conv = frozenset(c.id for c in (getattr(_ar, "chars", None) or []) if getattr(c, "conv", False))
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
