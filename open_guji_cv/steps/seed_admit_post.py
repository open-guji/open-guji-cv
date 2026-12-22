"""收尾 char_decide 的后处理阶段（自 `seed_admit._run_page` 逐字搬出，2026-12-15 CV4 整理第一步：只拆分、不改逻辑）。

`_run_page` 原是一个 1000 多行的大函数：准备 → 逐格准入主循环 → 一串「升／降」后处理遍 → 组装 PageAdmit。
这里是主循环之后的四个阶段，**次序即语义（改次序＝改产物）**，由 `_run_page` 依次调：

1. `group_flow_phase`：字组统一流程（缺省开）及其后各 shape／knn／fold 遍；
2. `lanes_phase`：rare_ref／shadow_veto／seal／各复核通道／follow_ref／edge_pair／ref_lib／solo_5b／book_lanes／5b 否决；
3. `checks_phase`：码位表／文意缓存／符号／共识／否决／字形对／参校错／差异拦／人裁丢失；
4. `holds_phase`：撤库／人跳过／夹注不齐／字框外来墨／印记／开集／码位不符／影子，最后组装 PageAdmit。

各阶段的入参是 `_run_page` 里的局部状态（out／mmap／amap／n_auto／n_review 等），返回净增数；函数体与原来逐字相同
（只是缩进少一级），指纹靠 `core/code_equiv.SPLITS` 合回原来的 seed_admit 一项，各书产物不过期。
"""

from __future__ import annotations

from ..core.decide_names import ADMIT_STEP_ACTIVE
from ..core.step import RunContext
from ..products.kinds.recog import PageAdmit
from .decide import _opt, coord_refs as _coord_refs_of, open_set_pass
from .seed_admit_altcut import _NO_P_REF
from .seed_admit_tall import _tall_cell_pass
from .seed_admit_cell_state import (
    _blank_ink_pass,
    _foreign_hold_pass,
    _header_formula_pass,
    _ink_mark_pass,
    _jiazhu_uneven_pass,
    _seal_blank_flip,
    _flat_bar_pass,
    near_agree_pass,
    _seg_box_pass,
    _coord_dup_as_blank,
    _symbol_ref_blank_pass,
    _symbol_review_pass,
    _symbol_shape_pass,
    foreign_holds,
    quality_hold_heads,
)
from .seed_admit_groups import (
    _anchor_cells_sha,
    _fold_pass,
    _group_flow_pass,
    _seed_wenyi_pass,
    _uid_map,
    _vis_cache,
    _vis_ruling_pass,
    _warn_u_miss,
    _wenyi_cache_pass,
    _wenyi_stable,
    _wenyi_umap,
    gated_shape_pass,
)
from .seed_admit_lanes import (
    _char_track_pass,
    char_track_table,
    _agree_admit_pass,
    _consensus_lib_pass,
    _edge_pair_pass,
    _evict_review_pass,
    _follow_ref_pass,
    _ai_pin_second_pass,
    _ai_veto_pass,
    _iron_near_pair_pass,
    _near_pair_noref_pass,
    _group_flow_variant_weak_pass,
    _human_skip_pass,
    _human_unbound_pass,
    _p_ref_pass,
    _pair_form_pass,
    _pua_rule_pass,
    _rare_ref_pass,
    _rare_ref_sparse_pass,
    _ref_diff_hold_pass,
    _ref_error_pass,
    _ref_simplified_pass,
    _simp_tie_pass,
    _variant_tie_pass,
    _ref_lib_5b_veto_pass,
    _ref_lib_coord_pass,
    _ref_topk_pass,
    _review_lanes_pass,
    _solo_5b_pass,
    ref_agree_keep_ids,
)
from .seed_admit_page_params import _no_ref_page
from .seed_admit_pick import (
    _AdmitFacts,
    _admit_lanes_hook,
    _codepoint_exempt,
    _follow_ref_rival_hook,
    _keben_counts,
    _lane_variant_hook,
    _lane_witnesses,
    _pua_code_admit_pass,
    _pua_code_pass,
    _pua_pin,
    _trusted_keben_counts,
)
from .seed_admit_shapes import (
    _book_knn_pass,
    _hou_shape_pass,
    _near_knn_pass,
    _pair_shape_pass,
    _part_shape_pass,
    _rr_shape_pass,
    _stroke_veto_pass,
    _wu_shape_pass,
)
from .seed_admit_veto import _shadow_veto_pass, _witness3_knn_veto_fn


def _coord_refs(ctx: RunContext, page: int, cache: dict) -> dict[str, str]:
    """本页 `align_ref.coord` → {字位 id: 整理本字（空串 = 坐标对位说是空格位）}；页内缓存。"""
    if "coord" not in cache:
        cache["coord"] = _coord_refs_of(_opt(ctx, "align_ref", page))   # 解析在 steps/decide.py
    return cache["coord"]


def group_flow_phase(ctx, page, p, *, amap, coord_cache, dmap, gate, mmap, n_auto, n_review, out, patch_missing):
    """字组统一流程阶段（`group_flow`）：字组判，加各 shape／knn／fold 遍；返回 (n_auto, n_review)。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    if p.group_flow:
        # `ruling_by_u`：字组文意在线问前查缓存时，窗口键没中再按本格 u 查同版本裁定（CV0 T3 11-25）；关时不设、不读账
        _um = _uid_map(p, ctx, page) if getattr(p, "ruling_by_u", False) else None
        if _um:
            from ..feedback.rulings import UMAP_SCOPE
            _tok = UMAP_SCOPE.set(_um)
            try:
                d_gf = _group_flow_pass(p, out, amap, mmap, ctx, page, patch_missing, gate)
            finally:
                UMAP_SCOPE.reset(_tok)
        else:
            d_gf = _group_flow_pass(p, out, amap, mmap, ctx, page, patch_missing, gate)
        n_auto += d_gf
        n_review -= d_gf
        if p.group_flow_rr_shape:
            d_rs = gated_shape_pass(gate, "rr_shape", out, lambda: _rr_shape_pass(p, out, amap, ctx, page, patch_missing))
            n_auto += d_rs
            n_review -= d_rs
        if p.group_flow_wu_shape:
            d_ws = gated_shape_pass(gate, "wu_shape", out, lambda: _wu_shape_pass(p, out, amap, ctx, page, patch_missing))
            n_auto += d_ws
            n_review -= d_ws
        if p.group_flow_hou_shape:
            gated_shape_pass(gate, "hou_shape", out, lambda: _hou_shape_pass(p, out, ctx, page, patch_missing))
        if p.group_flow_part_shape:
            d_pt = gated_shape_pass(gate, "part_shape", out, lambda: _part_shape_pass(p, out, amap, ctx, page, patch_missing))
            n_auto += d_pt
            n_review -= d_pt
        if p.group_flow_pair_shape:
            d_ps = gated_shape_pass(gate, "pair_shape", out, lambda: _pair_shape_pass(p, out, amap, ctx, page, patch_missing, _coord_refs(ctx, page, coord_cache)))
            n_auto += d_ps
            n_review -= d_ps
        _nm5 = None
        if p.group_flow_pair_shape_nm_5b and p.group_flow_pair_shapes:
            from .align_ref import topk_src_map
            _nm5 = {k: v[0] for k, v in topk_src_map(ctx, page, 1, getattr(p, "read_3c", False)).items() if v}
        for _pair in sorted(p.group_flow_pair_shapes):      # 多对两字刻形（墨量图），逐对补放；开 veto 时再降刻形强烈反对的已放行格
            d_ps = gated_shape_pass(gate, "pair_shape", out, lambda _pair=_pair: _pair_shape_pass(
                p, out, amap, ctx, page, patch_missing, _coord_refs(ctx, page, coord_cache),
                model_path=p.group_flow_pair_shapes[_pair], veto=p.group_flow_pair_shape_veto, nm_5b=_nm5))
            n_auto += d_ps
            n_review -= d_ps
        if p.group_flow_book_knn:
            d_bk = gated_shape_pass(gate, "book_knn", out, lambda: _book_knn_pass(p, out, amap, ctx, page, patch_missing))
            n_auto += d_bk
            n_review -= d_bk
        if p.group_flow_near_knn:
            d_nk = _near_knn_pass(p, out, amap, mmap, ctx, page, patch_missing)
            n_auto += d_nk
            n_review -= d_nk
        if p.p_ref_admit and not _NO_P_REF.get():
            d_pr = _p_ref_pass(p, out, amap, mmap)
            n_auto += d_pr
            n_review -= d_pr
        if p.fold_groups:
            # 4d（2026-11-28 起缺省开、必需上游）：字框宽高一律读 `group_decision` 产物，不再从 char_index 现算
            _gd = ctx.product("group_decision", page)
            _wh = p.fold_aspect and "wh" in _gd.ran
            d_fd = _fold_pass(p, out, amap, mmap,
                              coord=_coord_refs(ctx, page, coord_cache) if p.fold_coord_ref else None,
                              wh=_gd.wh_map() if _wh else None,
                              aspect=({c.id: c.aspect for c in _gd.cells} if _wh else None),
                              dmap=dmap if p.fold_aspect_ctx_veto is not None else None,
                              cells_sha=_anchor_cells_sha(ctx, page) if (p.fold_ruling_first or not p.fold_ref_char) else None,
                              umap=_uid_map(p, ctx, page) if (p.fold_ruling_first or not p.fold_ref_char) else None,
                              gate=gate, same=ctx.book.codepoint_equal)
            n_auto += d_fd
            n_review -= d_fd
    return n_auto, n_review


def _rare_emb_kw(ctx, page, p) -> dict:
    """`rare_ref_variant_hold` 的入参：5-b `rare_candidates` 里每格 emb 来源的 {字: 分}（`read_3c` 开时无分数、不判）。"""
    if not getattr(p, "rare_ref_variant_hold", False) or getattr(p, "read_3c", False):
        return {}
    rare = _opt(ctx, "rare_candidates", page)
    if rare is None:
        return {}
    emb = {r.id: {c.char: c.score for c in r.candidates if c.char and c.font == "emb" and c.score is not None}
           for cc in rare.columns for r in cc.chars}
    folded = frozenset((a, b) for a, b in (ctx.book.codepoints or {}).items())
    return {"emb": emb, "variant_margin": p.rare_ref_variant_margin, "folded": folded}


def lanes_phase(ctx, page, p, *, amap, coord_cache, cstate, dmap, mmap, mmap_raw, n_auto, n_review, out, rtop, vmap):
    """补放与降级阶段：rare_ref／shadow_veto／seal／各复核通道／follow_ref／edge_pair／ref_lib／solo_5b／book_lanes／5b 否决。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    if p.rare_ref:
        d_rr = _rare_ref_pass(out, mmap, amap, rtop, keep_ref_review=True, wenyi_hold=p.rare_ref_wenyi_hold,
                              **_rare_emb_kw(ctx, page, p))
        n_auto += d_rr
        n_review -= d_rr
    if p.shadow_veto:
        d_veto = _shadow_veto_pass(ctx, page, p, out, mmap, amap)
        n_auto -= d_veto
        n_review += d_veto
    if p.seal_blank_page and p.lane_seal:
        d_seal = _seal_blank_flip(out, cstate.seal_blank_map(),
                                  _coord_refs(ctx, page, coord_cache))
        n_auto -= d_seal
        n_review += d_seal
    if p.lane_witness3 or p.lane_coord or p.lane_seal:
        d_lane = _review_lanes_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), vmap,
                                    (lambda: _lane_witnesses(ctx.book, p))
                                    if (p.lane_witness3 or p.lane_coord) else None,
                                    canon=ctx.book.canonical_char if ctx.book.codepoints else None,
                                    variant_hook=_lane_variant_hook(ctx),
                                    rank_hook=_lane_variant_hook(ctx, "variant_rank"),
                                    knn_veto=(_witness3_knn_veto_fn(p, ctx, page)
                                              if p.witness3_knn_veto and p.group_flow_near_knn else None),
                                    lib_n=(_keben_counts(p.db_path) or None)
                                    if ((p.lane_seal and p.lane_seal_lib_veto_min_n > 0) or p.lane_coord_blind_guard) else None)
        n_auto += d_lane
        n_review -= d_lane
    if p.blank_ink_nonchar:
        _aref_bi = _opt(ctx, "align_ref", page)
        d_bi = _blank_ink_pass(p, out, mmap, _coord_refs(ctx, page, coord_cache),
                               frozenset(getattr(_aref_bi, "coord_conflict_ids", None) or []), vmap)
        n_auto += d_bi
        n_review -= d_bi
    if p.lane_header_formula:
        d_hf = _header_formula_pass(ctx, page, p, out, cstate.header_line_map())
        n_auto += d_hf
        n_review -= d_hf
    if p.pua_rules:
        # 5a pua_rule（升）：整理本缺字（〓）按人定的刻形规则表录字
        d_pua = _pua_rule_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache))
        n_auto += d_pua
        n_review -= d_pua
    if p.follow_ref or p.follow_ref_seen or p._follow_variants():
        # 5a' follow_ref（升＋改字）：照录整理本的异体对
        d_fr = _follow_ref_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), dmap,
                                vmap if p._follow_variants() else None, _follow_ref_rival_hook(ctx))
        n_auto += d_fr
        n_review -= d_fr
    # 5a'' edge_pair（升）：库首位与整理本是边表自动认的同词异形对 → 暂归一放常见形
    d_ep = _edge_pair_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), dmap)
    n_auto += d_ep
    n_review -= d_ep
    if p._rt_rank() >= 1 or p.ref_lib_coord:
        # 5a''' ref_lib_coord（升）：坐标对位的整理本字＝库首位，按整理本放（史記 2026-11-01）
        d_rlc = _ref_lib_coord_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), vmap)
        n_auto += d_rlc
        n_review -= d_rlc
        if p.ref_topk_follow and p._rt_rank() >= 2:
            d_tk = _ref_topk_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), vmap)
            n_auto += d_tk
            n_review -= d_tk
    if p.rare_ref and amap:
        # 5b rare_ref_coord（升）：排在审路之后，坐标对位兜底（coord_fallback）已接走的格不改通道
        d_rc = _rare_ref_pass(out, mmap, amap, rtop, _coord_refs(ctx, page, coord_cache), p.lane_variant_topk,
                              keep_ref_review=True, wenyi_hold=p.rare_ref_wenyi_hold, **_rare_emb_kw(ctx, page, p),
                              coord_min_cov=p.rare_ref_coord_min_cov,
                              group_top_ok=p.rare_ref_coord_group_top,
                              nf=((_keben_counts(p.db_path), p.rare_ref_nf_max_n, p.rare_ref_nf_cov,
                                   frozenset(k for kv in (ctx.book.codepoints or {}).items() for k in kv))))
        n_auto += d_rc
        n_review -= d_rc
    if p.rare_ref_sparse:
        # 5b'' rare_ref_sparse（升）：少刻例整理本字、5-b 首位作证（A23 L02，缺省关）
        d_rs = _rare_ref_sparse_pass(p, out, mmap, amap, _opt(ctx, "rare_candidates", page),
                                     _coord_refs(ctx, page, coord_cache), _keben_counts(p.db_path))
        n_auto += d_rs
        n_review -= d_rs
    if p.solo_5b_cov is not None:
        # 5b-s solo_5b（升）：无参照格，库首位 cov／领先／刻例够，5-b 首位作证（形近字线 001/002，缺省关）
        _r3 = getattr(p, "read_3c", False)       # read_3c：「按图首位」读 3c 余弦首位（A7）
        d_s5 = _solo_5b_pass(p, out, mmap, amap, None if _r3 else _opt(ctx, "rare_candidates", page),
                             _coord_refs(ctx, page, coord_cache),
                             _trusted_keben_counts(p.db_path),
                             mmap_raw=mmap_raw,
                             lacuna_only=p.solo_5b_scope == "no_ref" and not _no_ref_page(ctx.book, p, page),
                             cand=_opt(ctx, "glyph_candidate", page) if _r3 else None)
        n_auto += d_s5
        n_review -= d_s5
    _ct = char_track_table(ctx.book.id)
    if _ct:
        # 5b-t char_track（升）：参校本此位无可用字，库首位字在本书字史里 agree≥N、0 次被人推翻（2026-12-15；缺字史表＝不运行）
        d_ct = _char_track_pass(p, out, mmap, amap, _coord_refs(ctx, page, coord_cache), _ct)
        n_auto += d_ct
        n_review -= d_ct
    if p.book_lanes:
        # 5b-b 书级无参照补放（升）：书仓 code/ 覆盖 impl/keben/admit_lanes.noref_lanes 才有（全唐文 001–003 的
        # solo_adapt／num_run／solo_cal／lead_5b 四条通道 2026-11-24 搬进书仓，位置同原来）
        d_bl = _admit_lanes_hook(ctx)(out=out, mmap=mmap, amap=amap, rare=_opt(ctx, "rare_candidates", page),
                                      coord=_coord_refs(ctx, page, coord_cache), params=p.book_lanes,
                                      facts=_AdmitFacts(ctx))
        n_auto += d_bl
        n_review -= d_bl
    if p.ref_lib_5b_veto is not None:
        # 5b-v ref_lib_5b_veto（降）：整理本＝库首位放行、5-b 明确偏向别的字 → 退回人审（缺省关）
        d_rv = _ref_lib_5b_veto_pass(p, out, _opt(ctx, "rare_candidates", page))
        n_auto -= d_rv
        n_review += d_rv
    return n_auto, n_review


def checks_phase(ctx, page, p, *, _aref, amap, coord_cache, gate, human_lost, human_shapes, mmap, mmap_raw, n_auto, n_review, out, patch_missing, vmap):
    """码位／文意／符号／共识／否决／字形对／参校错／差异拦／人裁丢失阶段。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    n_code_fix = n_code_mismatch = 0
    if p.pua_code_table:
        # 5b' code_table（改字，不降审）：格的私用码在码表里、非人裁放行字≠码表字 → 改放码表字；族外字降审。放在 vis_ruling 之前
        n_code_fix, n_code_mismatch, d_cd = _pua_code_pass(out, amap, p=p, pin=_pua_pin(ctx))
        n_auto -= d_cd
        n_review += d_cd
        if p.pua_code_admit:
            # 5b'' code_table 放行（升）：未放行格，码表字＝库首位 → 放（缺省关）
            d_ca = _pua_code_admit_pass(out, amap, mmap, p=p, pin=_pua_pin(ctx))
            n_auto += d_ca
            n_review -= d_ca
    # 5c vis_ruling（升）：待审格的窗口命中看图判裁定 → 放行（无组入口，裁定库缓存；放在降审遍之前）
    if p.wenyi_read or (getattr(p, "ruling_by_u", False) and _vis_cache().store_.has_u()):
        _warn_u_miss(ctx, page, out)     # 只打日志：这页有格取不到 u（两个按 u 查的读口共用）
    d_vr = _vis_ruling_pass(p, out, amap, cells_sha=_anchor_cells_sha(ctx, page), mmap=mmap, umap=_uid_map(p, ctx, page),
                            same=ctx.book.codepoint_equal,
                            stable=(_wenyi_stable(_aref, ctx.product("glyph_match", page))
                                    if getattr(p, "vis_ruling_stable_ctx", False) else None))
    if getattr(p, "vis_ruling_stable_ctx", False):
        _hk = [(r.evidence or {}).get("vis_ruling", {}).get("ctx_hit") for c in out for r in c.chars]
        if any(_hk):
            ctx.log(f"seed_admit p{page}: vis_ruling 窗口键命中 new {_hk.count('new')}／old {_hk.count('old')}")
    n_auto += d_vr
    n_review -= d_vr
    if p.wenyi_read:
        # 5c' 文意缓存读口（升，缺省关）：vis_ruling 之后、只收它没放的待审格；同格不两条都走（已放行的跳过）
        d_wy = _wenyi_cache_pass(p, out, amap, _wenyi_umap(ctx, page),
                                 stable=_wenyi_stable(_aref, ctx.product("glyph_match", page)))   # 3a 原始首位，不取共识退档后的
        n_auto += d_wy
        n_review -= d_wy
        d_sw = _seed_wenyi_pass(out)
        n_auto -= d_sw
        n_review += d_sw
    if d_vr and p.group_flow_hou_shape_late and p.group_flow and p.group_flow_hou_shape:
        # 5c 补放的 候／𠋫 格补跑刻形判（只判还没判过的格；只改字、不改放行）
        gated_shape_pass(gate, "hou_shape", out, lambda: _hou_shape_pass(p, out, ctx, page, patch_missing, only_unjudged=True))
    if p.symbol_review:
        d_sym = _symbol_review_pass(ctx, page, p, out, mmap, human_shapes)
        n_auto -= d_sym
        n_review += d_sym
    coord_sym = _coord_refs(ctx, page, coord_cache)
    if getattr(p, "symbol_coord_dup", False) and (p.symbol_ref_blank or p.symbol_shape):
        coord_sym = _coord_dup_as_blank(out, amap, coord_sym)     # 坐标字只是借了相邻格的锚定对位字：当空格位给符号通道
    if p.symbol_ref_blank:
        d_srb = _symbol_ref_blank_pass(p, out, mmap, coord_sym)
        n_auto += d_srb
        n_review -= d_srb
    if p.symbol_shape:
        # 符号圈通道（升，缺省关、按书开）：整理本字是 ○、字块判形为圈／断口圈 → 放行 ○（通道 symbol_shape；排在 symbol_review 之后，不被它降回）
        d_ss = _symbol_shape_pass(ctx, page, p, out, amap, coord_sym, patch_missing)
        n_auto += d_ss
        n_review -= d_ss
    if p.near_knn_gap and p.group_flow and p.group_flow_near_knn:
        # near_knn 入口放宽：排在各补放通道之后，只收它们都没放的格（见 `_near_knn_pass` 的 stage）
        d_ng = _near_knn_pass(p, out, amap, mmap, ctx, page, patch_missing, stage="gap")
        n_auto += d_ng
        n_review -= d_ng
    if p.consensus_lib_cov is not None:
        # 5b-c consensus_lib（升）：共识升档 same、库字＝库首位、cov 够、无护栏、字组没留审 → 放库字
        # （字形线 f4，缺省关；排在各补放通道与 near_knn_gap 之后，只收它们都没放的格）
        d_cl = _consensus_lib_pass(p, out, mmap_raw, amap, _coord_refs(ctx, page, coord_cache))
        n_auto += d_cl
        n_review -= d_cl
    if p.agree_admit and p.agree_as_unsure:
        # agree_admit（升）：3a 一致度升档 same、库字＝库首位、cov 够、无护栏、字组没留审、与整理本字一致 → 放库字（缺省关；
        # mmap_raw 是退档前的记录；排在 consensus_lib 之后，只收前面通道都没放的格）
        d_ag = _agree_admit_pass(p, out, mmap_raw, amap, _coord_refs(ctx, page, coord_cache))
        n_auto += d_ag
        n_review -= d_ag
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
    if human_lost:
        # 顺移豁免对位表：现役对位为主，缺格的补坐标对位字（coord_fallback 放行的格没有现役对位；史記 2026-11-03）
        d_hu = _human_unbound_pass(ctx, page, out, human_lost,
                                   ({**{k: (v,) for k, v in _coord_refs(ctx, page, coord_cache).items() if v}, **(amap or {})}
                                    if p.human_unbound_shift_ok else None))
        n_auto -= d_hu
        n_review += d_hu
    return n_auto, n_code_fix, n_code_mismatch, n_review


def holds_phase(ctx, page, p, *, amap, coord_cache, cstate, evict_rv, human_skip, ai_veto=None, dmap=None, mmap, mmap_raw, n_auto, n_code_fix, n_code_mismatch, n_excluded, n_review, os_claims, out, patch_missing):
    """收尾阶段：撤库／人跳过／夹注不齐／字框／外来墨／印记／开集／码位不符／影子／缺块，最后组装 PageAdmit 返回。

    自 `SeedAdmitStep._run_page` 逐字搬出（2026-12-15 CV4 整理，纯搬家、逻辑未改）。"""
    keep_ids = ref_agree_keep_ids(p, out, mmap_raw, amap)                                  # 字框外来墨闸用（hold_keep_ref_agree）
    keep_evict = ref_agree_keep_ids(p, out, mmap_raw, amap, "evict_keep_ref_agree")        # 撤库闸用（evict_keep_ref_agree，另一个开关）
    if p.hold_cols:
        # 书级点名整列退回待审（降，CV3 12-16，缺省空＝不生效）：并进撤库重审闸的名单，来源记 param:hold_cols，不吃 evict_keep_ref_agree 豁免
        _pre = tuple(f"{c.strip()}:" for c in p.hold_cols if c.strip())
        _hold = {r.id: {"char": None, "event": "param:hold_cols"} for col in out for r in (col.chars or [])
                 if str(r.id).startswith(_pre) and r.id not in evict_rv}
        evict_rv = {**evict_rv, **_hold}
        keep_evict = keep_evict - frozenset(_hold)
    if evict_rv:
        d_ev = _evict_review_pass(ctx, page, out, evict_rv, keep_evict)
        n_auto -= d_ev
        n_review += d_ev
    if human_skip:
        d_sk = _human_skip_pass(ctx, page, out, human_skip)
        n_auto -= d_sk
        n_review += d_sk
    if ai_veto:
        d_av = _ai_veto_pass(ctx, page, out, ai_veto)
        n_auto -= d_av
        n_review += d_av
    if p.ai_pin_second_evidence:
        # AI 钉第二证据闸（降，CV4 12-22，缺省开、不分书，缺省只管夹注半格）：人裁通道里 level=ai 的钉，字不是库首位／整理本字／坐标对位字（归一后同也算）→ 送审，疑问码 ai_pin_alone
        _vm = None
        try:
            from ..clustering.variants import VariantMap
            _vm = VariantMap.load(p.variants or None)
        except Exception:      # 异体表读不到只少一路归一，不拦
            _vm = None
        d_ap = _ai_pin_second_pass(ctx, page, out, mmap, amap, _coord_refs(ctx, page, coord_cache), _vm, p.ai_pin_second_scope, tuple(p.ai_pin_second_bases))
        n_auto -= d_ap
        n_review += d_ap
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
    if p.tall_cell_veto:
        # 并格闸（降，CV4 12-22，缺省开、不分书）：格高 ≥1.6×列中位且高过该字惯常格高 1.3 倍（一格里是两个字）→ 送审，归 seg_defect／merged
        d_tc = _tall_cell_pass(ctx, page, out)
        n_auto -= d_tc
        n_review += d_tc
    if p.near_agree_veto:
        # 3b 近字组结论冲突闸（降，CV4 12-22，缺省开、不分书）：放行字与 3b 该近字组的 agree 结论是同组另一个字 → 送审，落 near_form_guard
        d_na = near_agree_pass(ctx, page, out, p)
        n_auto -= d_na
        n_review += d_na
    # 字框外来墨高置信闸（降，CV0 11-30，缺省开；开关在 cut_gate.foreign_hold_nb）：出口闸标了 hold 的格送审，归 seg_defect／bleed
    # `hold_keep_ref_agree` 只豁免 nb 档（邻字墨比例）的 hold；字框质量模型（cells_quality）拦的 trunc／merge／split／foreign 不豁免——
    # 依据（QTW 12-10 看图 90/90）只覆盖 nb 0.29–0.53 档，质量模型拦截档没验过
    _qh = quality_hold_heads(ctx, page) if (p.cut_quality_detail or keep_ids) else None
    d_fh = _foreign_hold_pass(ctx, page, out, foreign_holds(ctx, page), _qh if p.cut_quality_detail else None,
                              keep_ids - frozenset(_qh or ()))
    n_auto -= d_fh
    n_review += d_fh
    if p.ink_marks:
        # 格级墨迹记号（升降都有，CV2 11-28，缺省关、按书开）：印、墨点对位无字判非字放行，对位有字送审
        d_im = _ink_mark_pass(ctx, page, out, amap, cstate.ink_facts())
        n_auto += d_im
        n_review -= d_im
    if os_claims:
        d_os = open_set_pass([rec for col in out for rec in (col.chars or [])], os_claims)
        n_auto -= d_os
        n_review += d_os
    if ctx.book.codepoints:
        # 放行字落到册指定码位。放在所有后处理遍之后：`group_flow` 的文意 L2 表键是按整理本原字
        # 建的（`_clf_ctx` 取邻格放行字），提前改邻格字会让键对不上、组内格被误降。
        for col in out:
            for rec in col.chars or []:
                if rec.admit and rec.char and not _codepoint_exempt(rec, ctx.book, p.codepoint_no_exempt):
                    rec.char = ctx.book.canonical_char(rec.char)
    if p.vis3_shadow:
        # 影子（只记录）：3e glyph_vis 的看图结论与现行 vis_llm 逐格对比，写 evidence.vis3_shadow，不动放行
        from .seed_admit_vis3 import vis3_shadow_pass
        _v3 = vis3_shadow_pass(_opt(ctx, "glyph_analyzer", page), out)
        ctx.log(f"seed_admit p{page}: vis3 影子 {dict(sorted(_v3.items()))}")
    if patch_missing:
        lanes: dict[str, int] = {}
        for v in patch_missing.values():
            for k in v:
                lanes[k] = lanes.get(k, 0) + 1
        ctx.log(f"seed_admit p{page}: patch_missing=skip，{len(patch_missing)} 格读不到字块、"
                f"跳过 {lanes}（见各格 evidence.patch_missing）")
    return {ADMIT_STEP_ACTIVE: PageAdmit(page=page, n_auto=n_auto, n_excluded=n_excluded,
                                    n_review=n_review, columns=out,
                                    n_code_fix=n_code_fix, n_code_mismatch=n_code_mismatch)}
