"""C1 进库准入（`seed_admit`）的「格况」判定（第四步 4c `cell_state`）：这一格有没有字、被印章／墨点／切坏／符号占了没有。

判完怎么放行仍由收尾（`seed_admit.SeedAdmitStep`）定。CV4 整理 P1a（2026-11-28）从 seed_admit.py、seed_admit_lanes.py **原样搬来，不改行为**。
"""

from __future__ import annotations

from ..core.ruling_class import is_user_pin
from ..core.step import RunContext
from ..core.table_cols import is_table_col
from ..utils.gap import is_gap
from .cell_detectors import (  # noqa: F401  —— W2-CV-S1 搬迁，向后兼容 re-export（含 guji-manager/_cv.py 兜底依赖的 tall_box_defects / SCRATCH_FLAG）
    ALT_HOLD_DEFER,
    FLAT_BAR_CHARS,
    FLAT_BAR_END_H,
    FLAT_BAR_LONG_AR,
    FLAT_BAR_MIN_LANE,
    FLAT_BAR_NARROW_W,
    FLAT_BAR_THICK_AR,
    FLAT_BAR_THICK_INK,
    FLAT_BAR_THIN_H,
    NORMAL_FLAT_AR_HI,
    NORMAL_FLAT_AR_LO,
    NORMAL_FLAT_CHARS,
    NORMAL_FLAT_MIN_H_REL,
    ORDINAL_MAX_AR,
    ORDINAL_MIN_H_REL,
    ORDINAL_NUM_CHARS,
    ORDINAL_PREV_CHARS,
    SCRATCH_FLAG,
    SEG_BOX_CRITERIA,
    SEG_BOX_FRAME_H,
    SEG_BOX_FRAME_W,
    SEG_BOX_KIND,
    SEG_BOX_SLIVER,
    SEG_BOX_SPECK,
    SEG_BOX_SPLIT_H,
    SEG_BOX_SPLIT_NB,
    SEG_BOX_SPLIT_SUM,
    SEG_BOX_SPLIT_W,
    SEG_BOX_TALL,
    SMALL_BOX_FLAT_ASPECT,
    SMALL_BOX_FLAT_CHARS,
    SMALL_BOX_FLAT_REL,
    SMALL_BOX_FRAME_H,
    SMALL_BOX_FRAME_W,
    SMALL_BOX_MIN_CELLS,
    SMALL_BOX_PAIR_EACH,
    SMALL_BOX_PAIR_SPAN,
    SMALL_BOX_PAIR_UNEVEN,
    SMALL_BOX_SLIVER,
    SMALL_BOX_SPECK,
    SPECK_HALF_GAP,
    TALL_BOX_LOCAL,
    TALL_BOX_MIN_CELLS,
    TALL_BOX_NEAR,
    TALL_BOX_RATIO,
    VBAR_AR,
    VBAR_CHARS,
    _CIRCLE_ASPECT,
    _CIRCLE_BAND,
    _CIRCLE_CORNER_MAX,
    _CIRCLE_MIN_INK,
    _CIRCLE_MIN_SIDE,
    _CIRCLE_SECTORS,
    _JIAZHU_UNEVEN_RE,
    _KEEP_INK_COV,
    _SMALL_BOX_SKIP,
    _alt_quality_cols,
    _corner_frac,
    _g,
    _hold_rec,
    _ink_kept,
    _lib_reads_char,
    _manual_seal_cells,
    _occluded,
    _patch_ink,
    _round95,
    _small_box_pairs,
    _speck_halves,
    _view_columns,
    circle_shape,
    flat_bar_defects,
    foreign_holds,
    header_formula_lines,
    ink_mark_facts,
    is_normal_flat_glyph,
    is_ordinal_char,
    jiazhu_uneven_spans,
    page_geom_flags,
    quality_hold_heads,
    seg_box_bad,
    seg_box_defects,
    small_box_defects,
    tall_box_defects,
    vbar_defects,
)
from .decide import _opt  # noqa: F401
from .seed_admit_common import _LANE_HARD, _demote, _pinned_char
from .seed_admit_params import SeedAdmitParams


def _is_human_marked(rec) -> bool:
    return rec.provenance == "human" or rec.channel == "human"



def _jiazhu_uneven_pass(ctx: RunContext, page: int, out: list, mmap: dict | None = None,
                        amap: dict | None = None, coord: dict | None = None,
                        spans: dict[int, list[tuple[int, int]]] | None = None) -> int:
    """雙行小注分法不均闸（只降级）。→ 降级格数。

    Step3 雙行小注逐步切（书级钩子 `impl/keben/jiazhu_step`，史記书仓覆盖）按整理本分法切、两行分法不是 ⌈N/2⌉／⌊N/2⌋ 的段，
    列旗记 `jiazhu_uneven:<首格>-<末格>`；段内的夹注格（sub a／b）送审，doubt 码 `jiazhu_uneven`、
    `evidence.seg_kind=jiazhu_uneven`（待审归 seg_defect，细分 jiazhu_uneven，review/reasons.py，A31 11-04 定）。
    已放行、且放行字＝字形库首选＝整理本字（三者一致，图上有字形证据）的格不降（第 10 轮整列送审 8 列 276 格、其中 210 格三者一致，11-04 收窄）。
    没有这面列旗（开关关、别的书）时什么都不做。备选格网（alt_columns）的列旗一并认：换了列的格也送审。人裁不动。
    `spans`：4c `cell_state` 产物里存的列旗（`jiazhu_uneven_spans` 的结果；2026-11-28 起必给，不再现算）。"""
    if spans is None:
        raise ValueError("_jiazhu_uneven_pass 必给 spans（4c cell_state 产物）")
    if not spans:
        return 0
    n = 0
    for col in out:
        sp = spans.get(col.col)
        if not sp:
            continue
        for rec in col.chars or []:
            if rec.sub not in ("a", "b") or not any(a <= rec.slot <= b for a, b in sp):
                continue
            if is_user_pin(rec):
                continue
            if rec.admit and _jiazhu_three_agree(rec, (mmap or {}).get(rec.id), amap or {}, coord or {}):
                continue                      # 放行字＝库首选＝整理本字：图上有字形证据说这格切对了，不降（第 10 轮 8 列 210 格，11-04）
            if "jiazhu_uneven" not in (rec.doubts or []):
                rec.doubts = list(rec.doubts or []) + ["jiazhu_uneven"]
            rec.evidence = {**(rec.evidence or {}), "seg_kind": "jiazhu_uneven"}
            if rec.admit:
                _demote(rec, "jiazhu_uneven")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    return n


def _jiazhu_three_agree(rec, m, amap: dict, coord: dict) -> bool:
    """放行字、字形库首选、整理本字（现役对位，没有就坐标对位）三者相同。"""
    top = (m.candidates[0][0] if m is not None and m.candidates else None)
    ref = (amap.get(rec.id) or (None, None))[0] or coord.get(rec.id)
    return bool(rec.char) and top == rec.char and ref == rec.char


_LIB_CHANNELS = ("match_", "dual", "iron")


def _symbol_review_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, mmap: dict,
                        human_shapes: dict) -> int:
    """特殊符号送审（只降级，放在各补放遍之后、human_unbound 之前）。→ 降级格数。见 `SeedAdmitParams.symbol_review`。"""
    from collections import Counter

    from .align_ref import topk_src_map
    from ..hanzi.symbols import is_symbol
    rtop = topk_src_map(ctx, page, 1, getattr(p, "read_3c", False))
    n_human = Counter(c for c in human_shapes.values() if is_symbol(c))
    n = 0
    for col in out:
        for rec in col.chars or []:
            if is_user_pin(rec):
                continue
            m = mmap.get(rec.id)
            lib_top = getattr(m, "char", None) if m is not None else None
            rare_top = (rtop.get(rec.id) or [None])[0]
            hint = [c for c in (rec.char, lib_top, rare_top) if c and is_symbol(c)]
            if not hint:
                continue
            ch_ = rec.channel or ""
            if rec.admit and rec.char and is_symbol(rec.char):
                down = not (ch_.startswith(_LIB_CHANNELS) and n_human[rec.char] >= p.symbol_min_human)
            else:
                down = rec.admit and ch_.startswith("context")
            if down:
                _demote(rec, "symbol_review")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
            if not rec.admit:
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["symbol"]))
                rec.evidence = {**(rec.evidence or {}), "symbol": hint[0]}
    if n:
        ctx.log(f"seed_admit p{page}: 特殊符号送审 {n} 格（doubt symbol）")
    return n


#: 盖章空栏判空不碰的强通道（context 不在内：vol04 p220 那个经 context 误放行的「一」要能改掉）
_SEAL_STRONG = frozenset({"match_ref", "match_solo", "witness3", "match_margin", "iron"})


def _seal_blank_flip(out: list, seal: dict, coord: dict, kept: set = frozenset()) -> int:
    """盖章空栏判空的格级保险（`seal_blank_page`，道 B 规格 overview#493）。→ 从放行挪走的格数。

    `seal` 是 `occlusion.page_seal_blank` 的候选格（印框内、重叠够）。候选格同时满足下列三条才挪：
    ①坐标对位无字（缺失或空串；`〓` 占位算有字）；②未被强通道放行（`_SEAL_STRONG`）；③非人裁、非排除、
    不是已被密度遮挡闸（`occluded`）管着的格。挪法：`admit=False`、`char=None`、doubts 记 `occluded`、
    evidence 记 `occluded.via=coord_blank、ref_blank=True`——与 `_review_lanes_pass` 的 coord_blank 分支接上。
    只改格、不改别的；不做任何判空，判非字由 lane 的 `lane_seal` 来做。"""
    if not seal:
        return 0
    demoted = 0
    for col in out:
        for rec in col.chars or []:
            hit = seal.get((col.col, rec.slot, rec.sub or ""))
            if hit is None or is_user_pin(rec):
                continue
            doubts = set(rec.doubts or [])
            if "excluded" in doubts or "occluded" in doubts:
                continue
            if rec.admit and rec.channel in _SEAL_STRONG:
                continue
            if coord.get(rec.id):                # 坐标对位有字（非空串）：不是空栏
                continue
            if rec.admit:
                demoted += 1
            non_user_human = _is_human_marked(rec) and not is_user_pin(rec)
            _demote(rec, "seal_blank_flip")
            if non_user_human:
                # 非 user 级的 human 标记格（AI 钉／老库未知级别）只退待审，不直接清字、不标 coord_blank 判非字
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = sorted(doubts | {"occluded"})
                rec.evidence = {**(rec.evidence or {}),
                                "occluded": {"via": "none", "seal_blank": hit["seal_score"], "overlap": hit["overlap"]}}
                continue
            rec.admit, rec.channel, rec.char, rec.provenance = False, None, None, ""
            rec.doubts = sorted(doubts | {"occluded"})
            oev = {"via": "none"} if rec.id in kept else {"via": "coord_blank", "ref_blank": True}   # 有字的格只退待审，不判非字
            rec.evidence = {**(rec.evidence or {}),
                            "occluded": {**oev, "seal_blank": hit["seal_score"], "overlap": hit["overlap"]}}
    return demoted


#: 1：`follow_ref` 表里有整理本形、本格字不是表里那一形时，仍按参校本取异体（cv#1438）。





def _header_formula_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list,
                         lines: dict[int, str]) -> int:
    """`lane_header_formula`：题列（列旗 `header_ref:<整理本行>`）整行是套语、字格数＝字数 → 未放行的格按整理本行逐字放行。→ 放行格数。
    `lines`：4c `cell_state` 产物里存的题列（`header_formula_lines` 的结果）；必给，不再现算。"""
    n = 0
    for col in out:
        line = lines.get(col.col)
        if not line:
            continue
        recs = [r for r in (col.chars or []) if "excluded" not in (r.doubts or []) or r.char]
        try:
            recs.sort(key=lambda r: int(str(r.id).split(":")[3].rstrip("ab")))
        except (IndexError, ValueError):
            continue
        if len(recs) != len(line):
            continue
        # 已放行的格与整理本行同位字不一致：个别格是机器放错（一/二、九/十 近形，目錄页题列常见），按整理本改；
        # 超过三分之一不一致＝整列错位（字数碰巧相等），整列不动。人裁的格不碰。
        conflicts = sum(1 for r, ch in zip(recs, line)
                        if r.admit and r.char and r.char != ch and r.channel != "human" and r.provenance != "human")
        if conflicts * 3 > len(recs):
            continue
        for rec, ch in zip(recs, line):
            if rec.channel == "human" or rec.provenance == "human" or (rec.admit and rec.char == ch):
                continue
            ev = rec.evidence or {}
            prev_char, prev_admit = rec.char, rec.admit
            rec.admit, rec.channel, rec.provenance, rec.char = True, "header_formula", "align", ch
            rec.evidence = {**ev, "lane": {"lane": "header_formula", "line": line, "prev_admit": prev_admit,
                                           "prev_doubts": list(rec.doubts or []), "prev_char": prev_char},
                            "no_glyph_lib": True}
            rec.doubts = ["lane_header_formula"]
            n += 1 if not prev_admit else 0
    return n




_SRB_FROM_MAX_GAP = 0.03   # symbol_ref_blank_from：○ 与库首位（口囗□日四）的 cov 差上限（SJ 17/40/41 册实测 0.003–0.02）


def _coord_dup_as_blank(out: list, amap: dict, coord: dict) -> dict:
    """`symbol_coord_dup`：坐标对位只是兜底、给了字，但**锚定对位没给这一格任何字，且这个字恰是同列同行（同 sub）相邻格锚定对位字**——
    说明这一格是印本多出来的字位（○ 圈号、整理本不录），坐标兜底顺着往后数、借了下一格的字（汉书 36–53 的「○宋祁曰」：○ 的坐标字是「宋」，
    而下一格「宋」锚定对位就是「宋」）。这种格把坐标字当空格位（`""`），交给 `symbol_ref_blank`／`symbol_shape` 去认圈。
    只改给符号通道看的这份坐标表，不动别处；返回新字典。"""
    res = dict(coord)
    for col in out:
        rows: dict = {}
        for rec in col.chars or []:
            rows.setdefault(rec.sub or "", []).append(rec)
        for recs in rows.values():
            recs.sort(key=lambda r: r.slot)
            for i, rec in enumerate(recs):
                ref = coord.get(rec.id)
                if not ref or (amap.get(rec.id) or (None,))[0]:
                    continue
                near = {(amap.get(recs[j].id) or (None,))[0] for j in (i - 1, i + 1) if 0 <= j < len(recs)}
                if ref in near:
                    res[rec.id] = ""
    return res


def _symbol_ref_blank_pass(p: "SeedAdmitParams", out: list, mmap: dict, coord: dict) -> int:
    """符号字块遇整理本空格位（`symbol_ref_blank`）：库首位是册里点名的符号、cov 够、对位说此位是空格 → 放行为该符号（升）。
    → 新放行格数。放在 `symbol_review` 之后，把它降下去的那批圈号接回来。"""
    syms = frozenset(p.symbol_ref_blank)
    frm = frozenset(p.symbol_ref_blank_from)
    n = 0
    for col in out:
        col_cov = sum(1 for r in col.chars or [] if coord.get(r.id) is not None) if p.symbol_ref_gap else 0
        for rec in col.chars or []:
            if rec.provenance == "human" or rec.channel == "human":
                continue
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            c0 = coord.get(rec.id)
            gap = c0 is None and p.symbol_ref_gap and col_cov >= p.symbol_ref_gap_min_col
            if c0 != "" and not gap:
                continue
            from_ok = bool(rec.char) and rec.char not in syms and rec.char in frm
            if rec.char and rec.char not in syms and not from_ok:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            thr = p.symbol_ref_gap_cov if gap else p.symbol_ref_blank_cov
            if from_ok:
                # `symbol_ref_blank_from`：本格字被误判成 口囗□日四（圈号 ○ 的图），库首位也是它、○ 在库前三名、cov 够、与首位差不超过 _SRB_FROM_MAX_GAP
                top3 = cands[:3]
                if not top3 or top3[0][0] not in frm or float(top3[0][1]) < thr - _SRB_FROM_MAX_GAP:
                    continue
                hit = next(((c, float(v)) for c, v in top3 if c in syms and float(v) >= thr and float(top3[0][1]) - float(v) <= _SRB_FROM_MAX_GAP), None)
                if hit is None:
                    continue
                sym, cov = hit
            else:
                if not cands or cands[0][0] not in syms or float(cands[0][1]) < thr:
                    continue
                sym, cov = cands[0][0], float(cands[0][1])
            _demote(rec, "symbol_ref_blank")
            ev = dict(rec.evidence or {})
            ev["lane"] = {"lane": "symbol_ref_blank", "lib": sym, "cov": round(cov, 4),
                          "prev_doubts": list(rec.doubts or []), **({"via": "gap"} if gap else {}),
                          **({"from": rec.char} if from_ok else {})}
            ev.pop("symbol", None)
            rec.evidence = ev
            rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_ref_blank", "match", sym
            rec.doubts = ["lane_symbol_ref_blank"]
            n += 1
    return n




def _symbol_shape_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, amap: dict, coord: dict,
                       patch_missing: dict) -> int:
    """符号圈通道（`symbol_shape`，缺省关、按书开）：整理本此位**没字（缺／空格位）或就是**名单里的符号（目前只有 ○，汉书整理本的 ○ 在对位里常是空格位）、
    格自己也往符号上靠（库／放行字是 ○，或是 `symbol_shape_from` 里的口囗□日曰四〇◯，或有 symbol 提示——`symbol_review` 写的 `evidence.symbol`，即 5-b 按图首位是符号；
    参校位缺（ref_gap）、库首位是 巴／說 这类不在名单里的字时就靠这条，前提是册配置 `font.charset.symbols: true` 让 5-b 字表收符号；或开 `symbol_shape_gap`，参校位无字时不要求这一条、判形独立作证）、字块判形为闭合圈（或断口圈）→ 放行为该符号，
    通道 `symbol_shape`，不走库匹配（库对 ○ 的近邻口／日／曰总是 unsure）。排在 `symbol_review`／`symbol_ref_blank` 之后，故不会被前者降回去。
    不碰人裁格、不碰 occluded／excluded 格。已放行成别字的格（整理本是 ○、图是圈）也改放 ○，原放行记在 `evidence.demoted_from`。
    → 净新增放行格数（原已放行的格改字不计）。"""
    from .seed_admit_common import PatchUnavailable, _page_patch
    syms = frozenset(p.symbol_shape)
    frm = frozenset(p.symbol_shape_from)
    allow_broken = True
    kw = dict(in_band_min=p.symbol_shape_in_band, center_max=p.symbol_shape_center_max,
              ring_cov=p.symbol_shape_ring_cov, broken_cov=p.symbol_shape_broken_cov,
              round_max=p.symbol_shape_round_max)
    n = 0
    for col in out:
        for rec in col.chars or []:
            if is_user_pin(rec):
                continue
            ref = (amap.get(rec.id) or (None,))[0] or coord.get(rec.id)
            if ref and ref not in syms:
                continue                       # 整理本此位是别的字：不碰（真圈也不改，留人审）
            sym = ref if ref in syms else (rec.char if rec.char in syms else (rec.evidence or {}).get("symbol"))
            gap_ok = bool(getattr(p, "symbol_shape_gap", False)) and not ref      # 参校位无字：不要求格往符号上靠，由判形独立作证
            if sym not in syms and not (rec.char and rec.char in frm) and not gap_ok:
                continue                       # 格自己也没往符号上靠（不是 ○、不是 口囗□日曰四〇◯、无 symbol 提示）
            sym = sym if sym in syms else next(iter(syms))
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            if rec.admit and rec.char == sym:
                continue
            try:
                img = _page_patch(ctx, page, col.col, rec.slot, rec.sub)
            except PatchUnavailable:
                if p.patch_missing != "skip":
                    raise
                patch_missing.setdefault(rec.id, []).append("symbol_shape")
                continue
            label, feat = circle_shape(_patch_ink(img), **kw)
            if label != "ring" and not (allow_broken and label == "broken_ring"):
                continue
            was = rec.admit
            non_user_human = _is_human_marked(rec) and not is_user_pin(rec)
            _demote(rec, "symbol_shape")
            ev = dict(rec.evidence or {})
            ev["symbol_shape"] = {"sym": sym, "shape": label, "prev": rec.char, "prev_doubts": list(rec.doubts or []),
                                  **{k: feat[k] for k in ("aspect", "in_band", "center", "cov") if k in feat}}
            if non_user_human:
                # 非 user 级的 human 标记格（AI 钉／老库未知级别）只退待审，不改放 ○（与 _ring_guard_pass 护栏同口径）
                ev["symbol_shape"]["via"] = "hold"
                rec.evidence = ev
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["symbol"]))
                continue
            ev.pop("symbol", None)
            rec.evidence = ev
            rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_shape", "match", sym
            rec.doubts = []
            if not was:
                n += 1
    return n


#: 圈形守卫放过的字（真字形可能判成圈的方环字＋圈号本身；CV3 12-23 名单）：放行字在这里面的格不碰。
RING_GUARD_KEEP = frozenset("○〇◯口囗□日曰四")


def _ring_guard_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, amap: dict, coord: dict,
                     mmap: dict, patch_missing: dict) -> tuple[int, int]:
    """圈形守卫（2026-12-23 CV4，汉书圆圈 ○ 被字形库里标成「宋」的圆圈刻例放成「宋」，247 格；恒开、不进参数）：
    非人裁、已放行、放行字不在 `RING_GUARD_KEEP` 的格，字块图判为圈（`utils.symbol_guard.classify_symbol`＝ring，断弧也算）时不许当字放行：
    ①整理本此位无字（缺／空格位）或就是符号 → 改放 ○（通道 `symbol_shape`，`evidence.ring_guard.via` 记 ref_empty／ref_symbol）；
    ②整理本此位有别的字 r：下一格（同列同半格、格号+1）的最终字或库首位恰是 r ＝ 参校字错开一格 → 改放 ○（via=ref_shift）；
    ③其余（参校字没落到下一格）→ 退待审（doubt `symbol`，同 `symbol_review`），不改字。
    不碰人裁、occluded／excluded 格。→ (新增放行格数——改放的格原本已放行，不计；退待审格数)。"""
    from ..utils.symbol_guard import RING, classify_symbol
    from .seed_admit_common import PatchUnavailable, _page_patch
    n_back = n_skip = 0
    for col in out:
        by_pos = {(r.slot, r.sub or ""): r for r in (col.chars or [])}
        for rec in col.chars or []:
            if not rec.admit or is_user_pin(rec):
                continue
            if not rec.char or rec.char in RING_GUARD_KEEP:
                continue
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            try:
                img = _page_patch(ctx, page, col.col, rec.slot, rec.sub)
            except PatchUnavailable:             # 守卫只处理圈格：读不到字块不停页、也不记 patch_missing（要字块的别的遍自会按 patch_missing 处理），只在页尾打一行日志
                n_skip += 1
                continue
            kind, feat = classify_symbol(img)
            if kind != RING:
                continue
            ref = (amap.get(rec.id) or (None,))[0] or coord.get(rec.id)
            if ref and (ref in RING_GUARD_KEEP and ref not in "○〇◯"):
                continue                       # 整理本此位是口囗日曰四：圈形像这些字，留给原放行判
            prev = rec.char
            if not ref or is_gap(ref) or ref in "○〇◯":
                via = "ref_empty" if not ref or is_gap(ref) else "ref_symbol"
            else:
                nxt = by_pos.get((rec.slot + 1, rec.sub or ""))
                nm = mmap.get(nxt.id) if nxt is not None else None
                nxt_chars = {c for c in (getattr(nxt, "char", None), getattr(nm, "char", None)) if c}
                via = "ref_shift" if ref in nxt_chars else None
            if via and (rec.provenance == "human" or rec.channel == "human"):
                via = None                     # 非 user 级的 human 标记格（AI 钉／老库未知级别）只退待审，不盲改放 ○
            _demote(rec, "ring_guard")
            ev = dict(rec.evidence or {})
            ring = {"via": via or "hold", "prev": prev, "ref": ref,
                    **{k: round(float(v), 3) for k, v in feat.items()}}
            if via:
                ev["symbol_shape"] = {"sym": "○", "shape": "ring", "prev": prev}
                ev["ring_guard"] = ring
                rec.evidence = ev
                rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_shape", "match", "○"
                rec.doubts = []
            else:
                ev["ring_guard"] = ring
                ev["symbol"] = "○"
                rec.evidence = ev
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["symbol"]))
                n_back += 1
    if n_skip and hasattr(ctx, "log"):
        ctx.log(f"seed_admit p{page}: 圈形守卫 {n_skip} 格读不到字块、没判")
    return 0, n_back


def _blank_ink_pass(p: "SeedAdmitParams", out: list, mmap: dict, coord: dict, conflict: frozenset, vmap) -> int:
    """`blank_ink_nonchar`：整理本空格位上有墨、库认不出的格判非字放行。→ 放行格数。只升不降。"""
    n = 0
    for col in out:
        recs = col.chars or []
        ref_n = agree = 0
        for rec in recs:
            ch = coord.get(rec.id)
            if not ch or is_gap(ch):
                continue
            ref_n += 1
            m = mmap.get(rec.id)
            top = (m.candidates[0][0] if m and m.candidates else None) or rec.char
            agree += int(bool(top) and vmap.semantic(top) == vmap.semantic(ch))
        if agree < p.blank_ink_col_min_agree or agree < p.blank_ink_col_min_frac * ref_n:
            continue
        for rec in recs:
            doubts = set(rec.doubts or [])
            if (rec.admit or rec.channel == "human" or rec.provenance == "human" or "excluded" in doubts
                    or "occluded" in doubts or doubts & _LANE_HARD):
                continue
            if coord.get(rec.id, None) != "" or rec.id in conflict:
                continue
            m = mmap.get(rec.id)
            if m is None:
                continue
            top = m.candidates[0] if m.candidates else None
            cov = float(top[1]) if top else 0.0
            if m.verdict == "same" or cov >= p.blank_ink_max_cov:
                continue
            ev = rec.evidence or {}
            rec.admit, rec.channel, rec.provenance, rec.char = True, "blank_ink", "blank_ink", None
            rec.evidence = {**ev, "lane": {"lane": "blank_ink", "nonchar": True, "ref_blank": True,
                                           "verdict": m.verdict, "lib": top[0] if top else None,
                                           "cov": round(cov, 4), "prev_doubts": sorted(doubts)},
                            "no_glyph_lib": True}
            rec.doubts = ["blank_ink"]
            n += 1
    return n




def _rec_slot(rec) -> int | None:
    """从 AdmitRec（或其替身）取整数 slot；缺失时从 `book:page:col:slot[ab]` id 解析。"""
    s = getattr(rec, "slot", None)
    if isinstance(s, int) and not isinstance(s, bool):
        return s
    parts = str(getattr(rec, "id", "") or "").split(":")
    if len(parts) >= 4:
        tail = parts[3].rstrip("ab")
        if tail.isdigit():
            return int(tail)
    return None


def _prev_admitted_in_lane(out: list) -> dict[str, object]:
    """每列各车道（`sub or ""`）内按 slot 排序，返回 `{rec.id: prev_rec}`（仅相邻 slot 且 prev 已放行）。"""
    out_map: dict[str, object] = {}
    for col in out or []:
        lanes: dict[str, list[tuple[int, object]]] = {}
        for rec in getattr(col, "chars", None) or []:
            sl = _rec_slot(rec)
            if sl is None:
                continue
            sub = getattr(rec, "sub", None) or ""
            lanes.setdefault(sub, []).append((sl, rec))
        for lane in lanes.values():
            lane.sort(key=lambda t: t[0])
            for i in range(1, len(lane)):
                prev_sl, prev_rec = lane[i - 1]
                cur_sl, cur_rec = lane[i]
                if cur_sl == prev_sl + 1 and getattr(prev_rec, "admit", False):
                    out_map[cur_rec.id] = prev_rec
    return out_map


def _char_lane_geom(ctx: RunContext, page: int) -> dict[str, tuple[float, float, float]]:
    """读取 `char_index` 的每格 `(w, h, lane_median_h)`（缺产物返回空表，不报错）。"""
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return {}
    geom: dict[str, tuple[float, float, float]] = {}
    for c in _view_columns(ctx, page, ci):
        lanes: dict[str, list] = {}
        for x in _g(c, "chars") or []:
            if _g(x, "cell_type") == "char":
                lanes.setdefault(_g(x, "sub") or "", []).append(x)
        for lane in lanes.values():
            dims = []
            for x in lane:
                w = float(_g(x, "width") or 0.0)
                h = float(_g(x, "height") or 0.0)
                bb = _g(x, "bbox_page")
                if bb and (w <= 0 or h <= 0):
                    w = float(bb[2]) - float(bb[0])
                    h = float(bb[3]) - float(bb[1])
                if w > 0 and h > 0:
                    dims.append((str(_g(x, "id")), w, h))
            if not dims:
                continue
            hs = sorted(h for _, _, h in dims)
            mh = hs[len(hs) // 2]
            if mh <= 0:
                continue
            for cid, w, h in dims:
                geom[cid] = (w, h, mh)
    return geom


def _seg_box_pass(ctx: RunContext, page: int, out: list, kinds,
                  bad: dict[str, list[str]]) -> int:
    """字框几何闸（只降级，`SeedAdmitParams.seg_box_check`）。→ 降级格数。碎格、框线扁条、墨点、一字劈两框、过高框一律送审：
    doubt 码 `seg_defect`（待审原因归 seg_defect），`evidence.seg_box` 记判据、能对上 SEG_KINDS 的写 `evidence.seg_kind`。人裁不动。
    U8 校准：仅命中 `frame_line`／`split_pair`（不含 tall／speck／sliver）且字为正常扁字（一二三九）或序数上下文（其三／其五／第X／卷X）、
    同时满足宽高比 ∈ (1.6, 3.0] 且框高 ≥ 0.7×中位数时豁免，不误伤正常扁字。
    `bad`：4c `cell_state` 产物里存的判据（`seg_box_bad` 的结果）；必给，不再现算。"""
    if not bad:
        return 0
    prev_map = _prev_admitted_in_lane(out)
    geom: dict[str, tuple[float, float, float]] | None = None
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why or is_user_pin(rec):
                continue
            if rec.char and set(why) <= {"frame_line", "split_pair"}:
                prev = prev_map.get(rec.id)
                is_cand = rec.char in NORMAL_FLAT_CHARS or (prev is not None and is_ordinal_char(getattr(prev, "char", None), rec.char))
                if is_cand:
                    if geom is None:
                        geom = _char_lane_geom(ctx, page)
                    g = geom.get(rec.id)
                    if g is not None and is_normal_flat_glyph(g[0], g[1], g[2]):
                        continue
            ev = {**(rec.evidence or {}), "seg_box": list(why)}
            kind = next((SEG_BOX_KIND[w] for w in why if w in SEG_BOX_KIND), None)
            if kind:
                ev["seg_kind"] = kind
            rec.evidence = ev
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            if rec.admit:
                _demote(rec, "seg_box_check")
                hits.append(f"{rec.id}「{rec.char}」{'/'.join(why)}")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 字框几何闸 {len(hits)} 格退回待审（doubt seg_defect）：{'；'.join(hits)}")
    return n



# ── 扁条闸（flat_bar，CV4 2026-12-21，字貫册3 单横错放；缺省开、不分书）──────────────────────────────
#: 放行字是单横类（一二三丁）、而它的字框形状像框线／界栏／书名线残段而不像这个字 → 退回待审。依据：字貫册2/3/4/10 AI 逐格判读
#: 419 格（坏 206／真字 201）加殿本 3 册、史記 2 册、全唐文／汉书／三国志各 1 册放行的 3,758 格一二三丁，判据全部是**相对本列同侧
#: 格的比值**（不用绝对像素、不用墨比——墨比各书差一倍，不通用）：
#:   thin       框高 <0.10×本侧格高中位数（真一的笔画厚度比 ≥0.11，殿本 99% 分位外也只有 1/914）；
#:   lane_end   本侧列端（首／末格）且框高 <0.15×中位数（列端扁条＝框顶／框底线）；
#:   narrow     框宽 <0.6×本侧格宽中位数（残段）；
#:   long_bar   宽高比 >9（通栏长线；真一最大约 8.5）。
#: 回放：字貫坏格拦 148/206，真字误拦 1/201；其余五本 3,758 格误拦 13（0.35%）。本侧不足 4 格的不判（中位数不稳）。


def _flat_bar_pass(ctx: RunContext, page: int, out: list, chars: str = FLAT_BAR_CHARS) -> int:
    """扁条闸（只降级，`SeedAdmitParams.flat_bar_veto`，缺省开）。→ 降级格数。已放行、非人裁、放行字在 `chars`（一二三丁）里、
    字框形状像框线残段（`flat_bar_defects`）的格退回待审：doubt `seg_defect`＋`flat_bar`（待审原因归 seg_defect，细分 frame_residue），
    `evidence.flat_bar` 记判据。没放行的格不碰。读不到 char_index 就当没有、不挡收尾。"""
    cand = {rec.id for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and rec.char in chars and not is_user_pin(rec)}
    vcand = {rec.id for col in out for rec in (col.chars or [])
             if rec.admit and rec.char and rec.char in VBAR_CHARS and not is_user_pin(rec)}
    if not cand and not vcand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    thick = {rec.id for col in out for rec in (col.chars or []) if rec.id in cand and rec.channel}     # 非人裁的任何通道（cand 已排除人裁）：无整理本字的放行都没有对位背书
    have: set[str] = set()                # 有整理本字（文字对位／坐标对位）的格：thick_bar 不判、夹注半格不判 lane_end
    if cand:
        try:
            ar = ctx.product("align_ref", page)
            have = {str(_g(x, "id")) for k in ("chars", "coord") for x in (_g(ar, k) or [])}
        except Exception:                 # noqa: BLE001 — 读不到对位就不判 thick_bar，lane_end 照拦
            thick = set()
        else:
            thick -= have
    bad = flat_bar_defects(_g(ci, "columns"), cand, thick, have) if cand else {}
    bad.update(vbar_defects(_g(ci, "columns"), vcand))
    if not bad:
        return 0
    prev_map = _prev_admitted_in_lane(out)
    cand = cand | vcand
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why or rec.id not in cand:
                continue
            # U8: 序数上下文（其三／其五／第X／卷X）仅豁免 thick_bar，绝不豁免 thin／lane_end／narrow／long_bar／vbar
            prev = prev_map.get(rec.id)
            if why == ["thick_bar"] and prev is not None and is_ordinal_char(getattr(prev, "char", None), rec.char):
                continue
            rec.evidence = {**(rec.evidence or {}), "flat_bar": list(why), "seg_kind": "frame_residue"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "flat_bar"]))
            _demote(rec, "flat_bar")
            hits.append(f"{rec.id}「{rec.char}」{'/'.join(why)}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 扁条闸 {len(hits)} 格退回待审（doubt seg_defect／flat_bar）：{'；'.join(hits)}")
    return n


#: 孤立「一」放行（`lone_yi_juan`，CV4 2026-12-25，CV0 转 SGW：全上古文 001 目录页印刷「一」153 格被判 seg_defect／clipped 送审）。
#: 印刷「一」是又长又扁的框，长宽比天生 <0.35，目录页又没有整理本，所以撞「碎片格」规则（frag）；放不出去的真原因是形近护栏
#: （一与丨二三在形近表，库里 cov≈1.000 照样 never_match／conflict）。框形、框距、像素留白都分不开「真一」和「别字的一笔」（土／士／豪的横画、二的上下横），
#: 分得开的是上下文：真「一」后面紧跟「卷」（一卷），而别字的一笔后面跟着字的另一半。
#: 001 回放：目录页「一＋下接卷」未放行 101 格，逐格对原图 101 格全是整字「一」；39 格切坏碎片（别字一笔、竖线、并框、夹注半截）0 格下接卷。
LONE_YI_NEXT = "卷"
LONE_YI_COV = 0.99
LONE_YI_MIN_AR, LONE_YI_MAX_INK = 2.5, 0.4
LONE_YI_PREV_REL, LONE_YI_PREV_ASPECT = 0.6, 0.35       # 上一格不得是碎片：边长 ≥0.6×本列中位数、窄边/宽边 ≥0.35（同 frag）
LONE_YI_SOFT = ("库 unsure", "上下文 margin 不足", "护栏:conflict", "护栏:never_match")     # 只许这几类疑问（别的疑问不放）


def lone_yi_juan_ids(out, char_cols) -> dict[str, dict]:
    """未放行、机器读「一」的正文整格，字框是孤立扁条（`flat_bar_defects` 不判、宽高比 ≥2.5、墨比 <0.4、没有标记）、库 cov ≥0.99、
    疑问只有库 unsure／上下文 margin 不足／形近护栏、本列下一格读「卷」、上一格（若有）是正常字框（不是扁条也不是碎片）→ {格 id: 证据}。
    纯函数：`out`＝`PageAdmit.columns`，`char_cols`＝`char_index.columns`（或其 dict）。"""
    geo: dict[str, dict] = {}
    for c in char_cols or []:
        for x in _g(c, "chars") or []:
            w, h = float(_g(x, "width") or 0.0), float(_g(x, "height") or 0.0)
            if w > 0 and h > 0:
                geo[str(_g(x, "id"))] = {"w": w, "h": h, "ink": float(_g(x, "ink_ratio") or 0.0), "type": _g(x, "cell_type"),
                                         "flags": list(_g(x, "flags") or [])}
    res: dict[str, dict] = {}
    for col in out or []:
        lane = [r for r in (col.chars or []) if not r.sub and (r.id or "")[-1:] not in ("a", "b")]
        sizes = sorted((geo[r.id]["w"] * geo[r.id]["h"]) ** .5 for r in lane if r.id in geo and geo[r.id]["type"] == "char")
        med = sizes[len(sizes) // 2] if len(sizes) >= 3 else None
        for k, r in enumerate(lane):
            if r.admit or r.char != "一" or r.provenance == "human" or r.channel == "human" or k + 1 >= len(lane):
                continue
            nx = lane[k + 1]
            g = geo.get(r.id)
            if nx.char != LONE_YI_NEXT or not g or g["type"] != "char" or g["flags"]:
                continue
            if g["w"] / g["h"] < LONE_YI_MIN_AR or g["ink"] >= LONE_YI_MAX_INK:
                continue
            ds = [d for d in (r.doubts or []) if isinstance(d, str)]
            if any(not d.startswith(LONE_YI_SOFT) for d in ds):
                continue
            cov = (r.evidence or {}).get("cov")
            if cov is None or float(cov) < LONE_YI_COV:
                continue
            if k > 0:
                pg = geo.get(lane[k - 1].id)
                if not pg or pg["type"] != "char" or pg["w"] / pg["h"] >= LONE_YI_MIN_AR:
                    continue
                if min(pg["w"], pg["h"]) / max(pg["w"], pg["h"]) < LONE_YI_PREV_ASPECT:
                    continue
                if med is not None and (pg["w"] * pg["h"]) ** .5 < LONE_YI_PREV_REL * med:
                    continue
            res[r.id] = {"next": nx.char, "ar": round(g["w"] / g["h"], 2), "ink": round(g["ink"], 3), "cov": round(float(cov), 4)}
    if not res:
        return res
    bad = flat_bar_defects(char_cols, set(res))
    return {i: v for i, v in res.items() if i not in bad}


def _lone_yi_juan_pass(ctx: RunContext, page: int, out: list) -> int:
    """孤立「一」放行（升，`SeedAdmitParams.lone_yi_juan`，缺省开）。→ 放行格数。只碰未放行、非人裁的格（`lone_yi_juan_ids` 的条件）；
    放行后照常过后面的降级闸（扁条／过小框／细长竖条／一框吞两字等）。通道 `lone_yi`，`evidence.lone_yi` 记 {next, ar, ink, cov}。
    读不到 char_index 就当没有。"""
    if not any(r.char == "一" and not r.admit for col in out for r in (col.chars or [])):
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    hits = lone_yi_juan_ids(out, _g(ci, "columns"))
    if not hits:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            ev = hits.get(rec.id)
            if ev is None:
                continue
            rec.evidence = {**(rec.evidence or {}), "lone_yi": {**ev, "prev_doubts": list(rec.doubts or [])}}
            rec.admit, rec.channel, rec.provenance, rec.doubts = True, "lone_yi", "lone_yi", ["lane_lone_yi"]
            n += 1
    ctx.log(f"seed_admit p{page}: 孤立「一」放行 {n} 格（下接「{LONE_YI_NEXT}」）：{'、'.join(sorted(hits))}")
    return n




def _scratch_pin_exempt(rec) -> bool:
    """用户裁定的人裁钉才豁免：复用 `core.ruling_class.is_user_pin`（通道／来源是 human 且 `evidence.pin_level == "human"`；AI 钉＝level=ai、级别未知的库 human 都不算，CV0 12-24 定）。"""
    from ..core.ruling_class import is_user_pin
    return is_user_pin(rec)


_TAIL_JUNK_SUSPECT_FLAG = "tail_junk_suspect"


def _scratch_suspect_pass(ctx: RunContext, page: int, out: list) -> int:
    """细长竖条旗与列端可疑横条旗闸（只降级，恒开、不分书，CV4 2026-12-24 / CV2 2026-12-26）：
    cell_shrink 给格打了 `scratch_suspect` 或 `tail_junk_suspect`（留框待审、不置空）的**已放行格**一律退回待审——
    放行成字（十、工、土、卜、丨…）或放行成非字（空／○）都退，只有用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。
    doubt `seg_defect`＋对应旗名（待审原因归 seg_defect，不新增原因码），`evidence` 记对应旗名为 True。
    没放行的格不碰。读不到 char_index 就当没有、不挡收尾。→ 降级格数。"""
    cand = {rec.id for col in out for rec in (col.chars or []) if rec.admit and not _scratch_pin_exempt(rec)}
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    flagged: dict[str, list[str]] = {}
    for col in _view_columns(ctx, page, ci):
        for c in (_g(col, "chars") or []):
            fl = _g(c, "flags") or []
            matched = [f for f in (SCRATCH_FLAG, _TAIL_JUNK_SUSPECT_FLAG) if f in fl]
            if matched:
                flagged[str(_g(c, "id"))] = matched
    hit_ids = cand & set(flagged)
    if not hit_ids:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            if rec.id not in hit_ids:
                continue
            matched = flagged[rec.id]
            ev_add = {f: True for f in matched}
            ev_add["seg_kind"] = "frame_residue"
            rec.evidence = {**(rec.evidence or {}), **ev_add}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", *matched]))
            for f in matched:
                _demote(rec, f)
            hits.append(f"{rec.id}「{rec.char if rec.char is not None else '非字'}」({','.join(matched)})")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 竖条／列端可疑旗闸 {len(hits)} 格退回待审（doubt seg_defect）：{'；'.join(hits)}")
    return n




def _tall_box_pass(ctx: RunContext, page: int, out: list) -> int:
    """一框吞两字闸（只降级，恒开、不分书，CV4 2026-12-24，CV0 经「写定字数据驱动报告」线程令）：已放行、框高 ≥ 本列中位 1.5 倍、cell_type=char、
    整理本字空的格退回待审（doubt `seg_defect`＋`tall_box`，不新增原因码；`evidence.tall_box` 记比值）。用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。
    整理本字读不到（align_ref 缺）就不判；备选切法的列按备选列的框高与备选对位（`alt_draft.coord`）判。→ 降级格数。"""
    cand = {rec.id for col in out for rec in (col.chars or []) if rec.admit and not _scratch_pin_exempt(rec)}
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        return 0
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    ref = {str(_g(x, "id")) for x in (_g(ar, "chars") or []) if _g(x, "align_char")}
    ref |= {str(_g(x, "id")) for x in (_g(ar, "coord") or []) if _g(x, "ref_char")}
    alt_ref = {str(_g(x, "id")) for x in (_g(_g(ar, "alt_draft") or {}, "coord") or []) if _g(x, "ref_char")} if alt else set()
    cols = _view_columns(ctx, page, ci)
    main_cols = [c for c in cols if _g(c, "col") not in alt]
    alt_cols = [c for c in cols if _g(c, "col") in alt]
    bad = tall_box_defects(main_cols, cand, lambda i: i in ref)
    bad.update(tall_box_defects(alt_cols, cand, lambda i: i in alt_ref or i in ref))
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why:
                continue
            rec.evidence = {**(rec.evidence or {}), "tall_box": why, "seg_kind": "merged"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "tall_box"]))
            _demote(rec, "tall_box")
            hits.append(f"{rec.id}「{rec.char if rec.char is not None else '非字'}」×{why['ratio']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 合框闸 {len(hits)} 格退回待审（doubt seg_defect／tall_box）：{'；'.join(hits)}")
    return n


#: 过小框闸（CV4 2026-12-24，CV2 过小格盘点转来；`seg_box_check` 的 sliver／frame_line／speck 三条改成**本列相对**口径后缺省开）：
#: 单位不用页 period，用**本车道（主列／夹注 a／b 各算）框高中位数** u（车道不足 `SMALL_BOX_MIN_CELLS` 格不判）——题名列整列挤小的页
#: （史記 01:40:4 學士事 列，框高都只有页 period 的 0.55）不再被整列判碎。判据（主列格，宽按本页主列框宽中位数 rw）：
#:   frame_line  h < 0.12u 且 w ≥ 0.6rw（扁长一条：框线／界行残段）；speck  h < 0.25u 且 w < 0.25rw（墨点）；sliver  h < 0.35u（碎框）。
#: 豁免：放行字是 一二三 且整理本字（文字对位／坐标对位）也是它——真「一」框本来就扁，整理本背书的 1000 多格看图全是真字（cell_shrink 注释里
#: 「一」被 frame_line 误当框线的老问题）；没有整理本字的 一二三 不豁免（页边框线碎框放成「一」的错放全在这一类，CV2 看图约 9 成真错）。
#: pair（CV2 12-24 加；split_pair 并入它）：同车道（主列／夹注 a／b 各算）相邻槽号两格各 ≤ 0.85u、合占高 ≤ 1.3u＝一个字劈成两格
#: （康熙 04:91:3「爲」夹注半格劈开）。三道保险（史記 01:42:6:34、01:42:7:30 的「三」「等」两个字挤在一起、分两格是对的）：
#:   ① 本车道矮格（≤ 0.85u）占 ≥ 20%＝格高本来就不匀（序文页、一二三成串），整道不判；
#:   ② 一横的字（宽高比 ≥ 2 且 ≥ 本车道中位 1.5 倍）不进对；
#:   ③ 两格放行字都与整理本字同字（且是两个不同的字）＝整理本背书是两个字，不判；一二三＋整理本同字的格同上豁免。


def _small_box_pass(ctx: RunContext, page: int, out: list) -> int:
    """过小框闸（只降级，恒开、不分书，CV4 2026-12-24，CV2 盘点转来）：已放行、框在本列相对口径下过小（frame_line／speck／sliver，见 `small_box_defects`）、
    且不是「一二三＋整理本字同字」的格退回待审：doubt `seg_defect`＋`small_box`（待审原因仍归 seg_defect，不新增原因码），`evidence.small_box` 记判据与比值、
    `evidence.seg_kind=frame_residue`。用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。读不到 char_index 当没有；备选切法的列按备选对位判。→ 降级格数。"""
    cand = {rec.id: rec.char for col in out for rec in (col.chars or []) if rec.admit and rec.char and not _scratch_pin_exempt(rec)
            and rec.channel != "lone_yi"}      # lone_yi（孤立「一」下接「卷」）自带上下文证据，印刷「一」天生扁薄，不按过小框判
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    try:
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        ar = None
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    ref = {str(_g(x, "id")): _g(x, "align_char") for x in (_g(ar, "chars") or []) if _g(x, "align_char")}
    ref.update({str(_g(x, "id")): _g(x, "ref_char") for x in (_g(ar, "coord") or []) if _g(x, "ref_char")})
    alt_ref = {str(_g(x, "id")): _g(x, "ref_char") for x in (_g(_g(ar, "alt_draft") or {}, "coord") or []) if _g(x, "ref_char")} if alt else {}
    all_chars = {rec.id: rec.char for col in out for rec in (col.chars or []) if rec.admit and rec.char}
    cols = _view_columns(ctx, page, ci)
    main_cols = [c for c in cols if _g(c, "col") not in alt]
    alt_cols = [c for c in cols if _g(c, "col") in alt]
    bad = small_box_defects(main_cols, cand, ref.get, cand.get, all_char_of=all_chars.get)
    bad.update(small_box_defects(alt_cols, cand, lambda i: alt_ref.get(i) or ref.get(i), cand.get, all_char_of=all_chars.get))
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why:
                continue
            rec.evidence = {**(rec.evidence or {}), "small_box": why, "seg_kind": "frame_residue"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "small_box"]))
            _demote(rec, "small_box")
            hits.append(f"{rec.id}「{rec.char}」{why['kind']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 过小框闸 {len(hits)} 格退回待审（doubt seg_defect／small_box）：{'；'.join(hits)}")
    return n


#: 无整理本字的「一二三」闸（`noref_bar`，CV4 2026-12-25，CV0 定）：整理本没有这一位（match_solo／group_flow／context／seal／coord_fallback／iron 放行）时，
#: 放行字是 一二三 的格不放（单横类字形里只剩几道横，框切坏、残笔、空白、框线都长这样，没有第二证据分不开）。两路盲看抽样（Sonnet 5.5＋Opus，9 本）：
#: 「一」100 格里两路都读整字的 58、两路都读非整字的 25（残笔 9／空白或线 10／多字 5／看不清 1）、分歧 16；「二三」99 格里确认错 10（残笔 6／空白或线 2／看不清 1／数错横画 1）、分歧 14。
NOREF_BAR_CHARS = "一二三"


def _noref_bar_pass(ctx: RunContext, page: int, out: list) -> int:
    """无整理本字的「一二三」闸（只降级，恒开、不分书，CV4 2026-12-25，CV0 定）：已放行、放行字是 一／二／三、align_ref 这一位没有整理本字
    （chars 与 coord、备选对位都没有同字的；整理本字与放行字不同的也算没背书）的格退回待审：doubt `seg_defect`＋`no_ref_bar`（待审原因仍归 seg_defect，不新增原因码），
    `evidence.no_ref_bar` 记放行字。豁免：`lone_yi` 通道（孤立「一」下接「卷」，自带上下文证据）、用户裁定的人裁钉（`pin_level == "human"`）、
    以及序数上下文（其三／第X／卷X，前一格已放行且几何正常；U8）。
    整理本这一位是同字的格不判（整理本同意的「一」是真字）。读不到 align_ref 当没有整理本——不在这里放行任何一格，只可能多退。→ 降级格数。"""
    cand = [rec for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and rec.char in NOREF_BAR_CHARS and rec.channel != "lone_yi" and not _scratch_pin_exempt(rec)]
    if not cand:
        return 0
    try:
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        ar = None
    ref: dict[str, set] = {}
    for x in _g(ar, "chars") or []:
        if _g(x, "align_char"):
            ref.setdefault(str(_g(x, "id")), set()).add(_g(x, "align_char"))
    for x in list(_g(ar, "coord") or []) + list(_g(_g(ar, "alt_draft") or {}, "coord") or []):
        if _g(x, "ref_char"):
            ref.setdefault(str(_g(x, "id")), set()).add(_g(x, "ref_char"))
    prev_map = _prev_admitted_in_lane(out)
    geom: dict[str, tuple[float, float, float]] | None = None
    hits: list[str] = []
    for rec in cand:
        if rec.char in ref.get(rec.id, ()):       # 整理本这一位同字（逐字对位或页钉坐标）：真字，不判
            continue
        prev = prev_map.get(rec.id)
        if prev is not None and is_ordinal_char(getattr(prev, "char", None), rec.char):
            ev_now = rec.evidence or {}
            if not ev_now.get("flat_bar") and not ev_now.get("small_box"):
                if geom is None:
                    geom = _char_lane_geom(ctx, page)
                g = geom.get(rec.id)
                if g is None or (g[1] / g[2] >= SMALL_BOX_SLIVER and g[0] / g[1] <= ORDINAL_MAX_AR):
                    continue
        rec.evidence = {**(rec.evidence or {}), "no_ref_bar": {"char": rec.char, "channel": rec.channel}, "seg_kind": "bar_unbacked"}
        rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "no_ref_bar"]))
        _demote(rec, "noref_bar")
        hits.append(f"{rec.id}「{rec.char}」{rec.channel}")
        rec.admit, rec.channel, rec.provenance = False, None, ""
    if hits:
        ctx.log(f"seed_admit p{page}: 无整理本字一二三闸 {len(hits)} 格退回待审（doubt seg_defect／no_ref_bar）：{'；'.join(hits)}")
    return len(hits)


# ── U6: seal 通道自动放行护栏（seal_channel_guard）───────────────────────────────────────────────────
#: 全唐文 104:106:8:19..22（藏章被认成「宜其窒惕」且与邻列重复）、097:170:9:22（无非印章高置信证据的「一」）。
SEAL_GUARD_MIN_COV = 0.95
#: 字形本身看得清的下限：库首位＝整理本字且 cov 到这条线，整理本同字才可作放行依据（印区格库几乎从不判 same）
SEAL_GUARD_LEGIBLE_COV = 0.85
SEAL_DUP_MIN_RUN = 2


def _is_seal_flagged_text_rec(rec) -> bool:
    """是否带字的 seal 通道／印章遮挡标记格（跳过 char is None 的盖章空栏 nonchar 判定格与已排除格）。"""
    if not getattr(rec, "admit", False) or getattr(rec, "char", None) is None:
        return False
    doubts = set(getattr(rec, "doubts", None) or ())
    if "excluded" in doubts:
        return False
    ev = getattr(rec, "evidence", None) or {}
    return getattr(rec, "channel", None) == "seal" or bool(ev.get("occluded")) or ("lane_seal" in doubts)


def seal_dup_run_ids(out: list, *, min_run: int = SEAL_DUP_MIN_RUN, adj_cols: int = 2) -> dict[str, dict]:
    """检测 seal 标记格中与邻列（或同列非 seal 正文）重复的连续片段（长度 ≥ `min_run`）。
    例：QTW 104:106:8:19..22 印章格「宜其窒惕」与邻列 6–7 正文「宜其窒惕」连续重复。纯函数。"""
    cols = list(out or [])
    if not cols:
        return {}
    # 收集每列非 seal 已放行正文串（按阅读序）
    col_texts: list[tuple[int, str]] = []
    col_by_num: dict[int, list] = {}
    for col in cols:
        cnum = getattr(col, "col", 0)
        recs = list(getattr(col, "chars", None) or [])
        recs.sort(key=lambda r: (_rec_slot(r) if _rec_slot(r) is not None else 0, getattr(r, "sub", None) or ""))
        col_by_num[cnum] = recs
        txt = "".join(
            r.char for r in recs
            if getattr(r, "admit", False) and getattr(r, "char", None) and not _is_seal_flagged_text_rec(r)
        )
        col_texts.append((cnum, txt))
    col_texts.sort(key=lambda t: t[0])

    hits: dict[str, dict] = {}
    for cnum, recs in col_by_num.items():
        # 邻列（|Δcol| <= adj_cols，含跨两列拼接的正文句，如 col 6 + col 7 的「宜其窒惕」）＋本列非 seal 正文
        near_parts: list[tuple[tuple[int, ...], str]] = []
        near_entries = [(c, t) for c, t in col_texts if abs(c - cnum) <= adj_cols and t]
        for c, t in near_entries:
            near_parts.append(((c,), t))
        for i in range(len(near_entries) - 1):
            c1, t1 = near_entries[i]
            c2, t2 = near_entries[i + 1]
            if c1 != cnum and c2 != cnum:
                near_parts.append(((c1, c2), t1 + t2))
        if not near_parts:
            continue

        # 按车道拆出连续的 seal 标记字格片段（相邻 slot）
        lanes: dict[str, list] = {}
        for r in recs:
            if _is_seal_flagged_text_rec(r):
                lanes.setdefault(getattr(r, "sub", None) or "", []).append(r)
        for lane in lanes.values():
            runs: list[list] = []
            for r in lane:
                sl = _rec_slot(r)
                if runs and sl is not None and _rec_slot(runs[-1][-1]) is not None and sl == _rec_slot(runs[-1][-1]) + 1:
                    runs[-1].append(r)
                else:
                    runs.append([r])
            for run in runs:
                if len(run) < min_run:
                    continue
                run_text = "".join(r.char for r in run)
                # 最长公共连续子串 matching 任一邻列正文（长度 >= min_run）
                n = len(run)
                for src_cols, txt in near_parts:
                    i = 0
                    while i < n:
                        best_len = 0
                        for j in range(n, i + min_run - 1, -1):
                            if run_text[i:j] in txt:
                                best_len = j - i
                                break
                        if best_len >= min_run:
                            frag = run_text[i:i + best_len]
                            for r in run[i:i + best_len]:
                                prev_hit = hits.get(r.id)
                                if prev_hit is None or len(frag) > len(prev_hit["run_text"]):
                                    hits[r.id] = {
                                        "why": "dup_run",
                                        "run_text": frag,
                                        "matched_cols": list(src_cols),
                                    }
                            i += best_len
                        else:
                            i += 1
    return hits


def _seal_has_high_conf_evidence(rec, mmap: dict | None = None, amap: dict | None = None,
                                 min_cov: float = SEAL_GUARD_MIN_COV, cmap: dict | None = None) -> bool:
    """seal 标记字格是否具备独立高置信非印章证据，任一成立即可：
    1) 整列题列套语验证通过（`evidence.lane.title_formula == True`）；
    2) `align_ref` 逐字对位 `equal` 同字 且 `glyph_match` `same`、无护栏、cov ≥ `min_cov` 且同字；
    3) 整理本同字（`align_ref` `equal` 或逐位参校本 `coord`）且字形本身看得清：库首位就是这个字、
       cov ≥ `SEAL_GUARD_LEGIBLE_COV`、判定不是 `diff`、无护栏。两路整理本任一给了别的字则不成立。
    库首位不是整理本字（多为印章、墨点糊住字形）时，整理本单独不放行。"""
    lane_ev = ((getattr(rec, "evidence", None) or {}).get("lane") or {})
    if isinstance(lane_ev, dict) and lane_ev.get("title_formula") is True:
        return True
    ch = getattr(rec, "char", None)
    if not ch:
        return False
    al = (amap or {}).get(rec.id)
    al_ch = al[0] if al else None
    align_eq = bool(al and len(al) >= 2 and al_ch == ch and al[1] == "equal")
    co_ch = (cmap or {}).get(rec.id)
    m = (mmap or {}).get(rec.id)
    if m is None or getattr(m, "guard", None) is not None:
        return False
    cands = getattr(m, "candidates", None) or ()
    top_ch = getattr(m, "char", None) or (cands[0][0] if cands else None)
    cov = float(getattr(m, "cov", 0.0) or 0.0)
    verdict = getattr(m, "verdict", None)
    if top_ch != ch:
        return False
    if align_eq and verdict == "same" and cov >= min_cov:
        return True
    ref_conflict = (al_ch is not None and al_ch != ch) or (co_ch is not None and co_ch != ch)
    return (align_eq or co_ch == ch) and not ref_conflict and verdict != "diff" and cov >= SEAL_GUARD_LEGIBLE_COV


def _seal_channel_guard_pass(ctx: RunContext, page: int, out: list,
                             mmap: dict | None = None, amap: dict | None = None,
                             cmap: dict | None = None) -> int:
    """seal 通道自动放行护栏（U6，只降级，恒开）：
    已放行、非用户人裁钉（`is_user_pin`）、带字（非 `nonchar` 盖章空栏）的 seal 通道／印章标记格：
      (a) 与邻列（或同列非 seal 正文）形成 ≥2 字连续重复片段（如 104:106:8:19..22「宜其窒惕」）→ 退回待审；
      (b) 缺乏独立高置信非印章证据（见 `_seal_has_high_conf_evidence`）→ 退回待审。
    统一记 doubt `seg_defect`＋`seal_channel_guard`，`evidence.seal_channel_guard` 写原因详情。→ 降级格数。"""
    dup_hits = seal_dup_run_ids(out)
    n = 0
    hits: list[str] = []
    for col in out or []:
        for rec in getattr(col, "chars", None) or []:
            if not _is_seal_flagged_text_rec(rec) or is_user_pin(rec):
                continue
            detail = dup_hits.get(rec.id)
            if detail is None and not _seal_has_high_conf_evidence(rec, mmap=mmap, amap=amap, cmap=cmap):
                detail = {"why": "low_evidence", "channel": rec.channel}
            if detail is None:
                continue
            rec.evidence = {**(rec.evidence or {}), "seal_channel_guard": detail, "seg_kind": "seal_channel_guard"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "seal_channel_guard"]))
            _demote(rec, "seal_channel_guard")
            hits.append(f"{rec.id}「{rec.char}」{detail['why']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: seal 通道护栏 {len(hits)} 格退回待审（doubt seg_defect／seal_channel_guard）：{'；'.join(hits)}")
    return n


# ── U7: u 跳号幽灵格检测（ghost_u_jump）──────────────────────────────────────────────────────────────
#: 同列同车道连续三格 (prev, cur, next) 均有数字 u：|next.u - prev.u| <= 2 且 |cur.u - prev.u| > 100，
#: 且 cur 非锚定/人裁、缺参校对位或可疑 → 降为待审 seg_defect / ghost_u_jump。
#: **按车道 `(sub or "")` 分组**：双行夹注的 a/b 子格在身份账中常分批顺排，绝不跨车道混排，避免误报正常 a/b 子格。
GHOST_U_ADJ_MAX = 2
GHOST_U_JUMP_MIN = 100
GHOST_WEAK_COV = 0.85
GHOST_SUSPICIOUS_CHARS = frozenset("一二三丨丶丿乚□〓")
GHOST_SUSPICIOUS_CHANNELS = frozenset({None, "seal", "context", "coord_fallback", "lone_yi", "match_solo"})
GHOST_SUSPICIOUS_DOUBTS = frozenset({"seg_defect", "flat_bar", "small_box", "no_ref_bar", "occluded"})


def _parse_numeric_u(val) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val if val > 0 else None
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("u") and s[1:].isdigit():
            v = int(s[1:])
            return v if v > 0 else None
        if s.isdigit():
            v = int(s)
            return v if v > 0 else None
    return None


def _cell_u(rec, umap: dict | None) -> int | None:
    if umap and rec.id in umap:
        v = _parse_numeric_u(umap[rec.id])
        if v is not None:
            return v
    ev = getattr(rec, "evidence", None) or {}
    if isinstance(ev, dict) and "u" in ev:
        return _parse_numeric_u(ev.get("u"))
    return None


def _is_ghost_suspicious(rec, mmap: dict | None = None) -> bool:
    ev = getattr(rec, "evidence", None) or {}
    ch = getattr(rec, "char", None)
    if ch is None or ch in GHOST_SUSPICIOUS_CHARS:
        return True
    if getattr(rec, "channel", None) in GHOST_SUSPICIOUS_CHANNELS:
        return True
    doubts = set(getattr(rec, "doubts", None) or ())
    if doubts & GHOST_SUSPICIOUS_DOUBTS:
        return True
    cov = ev.get("cov")
    if cov is not None and float(cov) < GHOST_WEAK_COV:
        return True
    m = (mmap or {}).get(rec.id)
    if m is not None and getattr(m, "verdict", None) != "same" and float(getattr(m, "cov", 0.0) or 0.0) < GHOST_WEAK_COV:
        return True
    return False


def ghost_u_jump_ids(out: list, umap: dict | None = None,
                     amap: dict | None = None, coord: dict | None = None,
                     mmap: dict | None = None, *,
                     adj_max: int = GHOST_U_ADJ_MAX,
                     jump_min: int = GHOST_U_JUMP_MIN) -> dict[str, dict]:
    """检测同列同车道连续三格 `(prev, cur, next)` 中的 u 跳号幽灵格 → `{cur.id: detail}`。
    实锤例：QTW 087:112:5:7 日(21917)→112:5:8 剖(37545)→112:5:9 問(21918)；
    107:1:1:9 十(9)→1:1:10 一(29099)→1:1:11 五(10)。纯函数。"""
    hits: dict[str, dict] = {}
    for col in out or []:
        lanes: dict[str, list[tuple[int, object, int]]] = {}
        for rec in getattr(col, "chars", None) or []:
            u = _cell_u(rec, umap)
            sl = _rec_slot(rec)
            if u is None or sl is None:
                continue
            lanes.setdefault(getattr(rec, "sub", None) or "", []).append((sl, rec, u))
        for lane in lanes.values():
            if len(lane) < 3:
                continue
            lane.sort(key=lambda t: t[0])
            for i in range(1, len(lane) - 1):
                prev_sl, prev_rec, prev_u = lane[i - 1]
                cur_sl, cur_rec, cur_u = lane[i]
                next_sl, next_rec, next_u = lane[i + 1]
                if not (cur_sl == prev_sl + 1 and next_sl == cur_sl + 1):
                    continue
                gap = abs(next_u - prev_u)
                jump = abs(cur_u - prev_u)
                if not (gap <= adj_max and jump > jump_min):
                    continue
                if is_user_pin(cur_rec) or "excluded" in (getattr(cur_rec, "doubts", None) or ()):
                    continue
                ev = getattr(cur_rec, "evidence", None) or {}
                if isinstance(ev, dict) and ev.get("anchored"):
                    continue
                al = (amap or {}).get(cur_rec.id)
                has_ref_eq = bool(al and len(al) >= 2 and al[0] and al[1] == "equal" and (cur_rec.char is None or al[0] == cur_rec.char))
                co = (coord or {}).get(cur_rec.id)
                has_coord = bool(co and cur_rec.char and co == cur_rec.char)
                has_ref = has_ref_eq or has_coord
                if has_ref and not _is_ghost_suspicious(cur_rec, mmap=mmap):
                    continue
                hits[cur_rec.id] = {
                    "u": cur_u,
                    "prev_id": prev_rec.id,
                    "prev_u": prev_u,
                    "next_id": next_rec.id,
                    "next_u": next_u,
                    "gap": gap,
                    "jump": jump,
                    "has_ref": has_ref,
                }
    return hits


def _ghost_u_jump_pass(ctx: RunContext, page: int, out: list,
                       umap: dict | None = None, amap: dict | None = None,
                       coord: dict | None = None, mmap: dict | None = None) -> int:
    """u 跳号幽灵格闸（U7，只降级，恒开）：将 `ghost_u_jump_ids` 命中的格（人裁钉除外）退回待审，
    记 doubt `seg_defect`＋`ghost_u_jump`、`evidence.ghost_u_jump` 详情。→ 降级格数。"""
    flagged = ghost_u_jump_ids(out, umap=umap, amap=amap, coord=coord, mmap=mmap)
    if not flagged:
        return 0
    n = 0
    hits: list[str] = []
    for col in out or []:
        for rec in getattr(col, "chars", None) or []:
            info = flagged.get(rec.id)
            if info is None:
                continue
            rec.evidence = {**(rec.evidence or {}), "ghost_u_jump": info, "seg_kind": "ghost_u_jump"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "ghost_u_jump"]))
            if rec.admit:
                _demote(rec, "ghost_u_jump")
                hits.append(f"{rec.id}「{rec.char}」(u={info['u']}, {info['prev_u']}→{info['next_u']})")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: u 跳号幽灵格闸 {len(hits)} 格退回待审（doubt seg_defect／ghost_u_jump）：{'；'.join(hits)}")
    return n


def _group_members(gid: str) -> frozenset:
    from ..groups.registry import FLOW_GROUPS
    g = FLOW_GROUPS.get(gid)
    return frozenset(g.members) if g is not None else frozenset()


def near_agree_pass(ctx: RunContext, page: int, out: list, p: SeedAdmitParams) -> int:
    """3b 近字组量形结论冲突闸（只降级，`SeedAdmitParams.near_agree_veto`，缺省开）。→ 降级格数。已放行、非人裁的格，放行字 c 在 3b `glyph_near`
    某近字组（`near_agree_groups`，缺省 ts＝土士）的候选里（`sims`），而该组**量形解法**（`near_agree_solvers`，缺省 bars＝上下横长比，
    只认 `agree`）的结论是另一个字 X（语义不同，异体不算）→ 退回待审：doubt `near_agree_conflict`（待审原因落 near_form_guard），
    `evidence.near_agree={group, char, solver, score, method}`。成因：库首位在近字组里只差零点零几（饱和后是噪声）、再叠上参校字，两路「互证」放了，
    3b 的量形结论却没人理（001:166:1:7 图是士、放成土）。不认 `ids`（结构码）解法：全册 13 个包里它与放行字冲突 400 余格，抽看的 ts／ss 都是 3b 错
    （土／十 放对）；ss_bars 对 十 也常说士。只认主切法列（3b 只算主切法）；读不到 3b 当没有；人裁不动。只收紧，不增加放行。"""
    cand = {rec.id: rec for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and not _pinned_char(rec) and rec.channel}
    if not cand:
        return 0
    pn = _opt(ctx, "glyph_near", page)
    if pn is None:
        return 0
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    skip = {rec.id for col in out if col.col in alt for rec in (col.chars or [])}
    from ..clustering.variants import VariantMap
    sem = VariantMap.load(p.variants or None).semantic
    groups, solvers = set(p.near_agree_groups), set(p.near_agree_solvers)
    n = 0
    hits: list[str] = []
    for cn in getattr(pn, "columns", None) or []:
        for nr in cn.chars or []:
            rec = cand.get(nr.id)
            if rec is None or rec.id in skip or not rec.admit or nr.group not in groups:
                continue
            for mo in nr.methods or []:
                ev = mo.evidence or {}
                # 3b 组外弃权（`why: out_of_group`）时 sims 空、解法留痕还在：本闸照旧按组员看，不因弃权少拦
                among = mo.sims or (_group_members(nr.group) if ev.get("why") == "out_of_group" else {})
                if "error" in ev or rec.char not in among:          # 放行字不在这个组的候选里：不是同组另一个字
                    continue
                hit = next((s for s in (ev.get("solvers") or []) if len(s) >= 4 and s[3] == "agree" and s[0] in solvers and s[1]
                            and s[1] != rec.char and sem(s[1]) != sem(rec.char)), None)
                if hit is None:
                    continue
                _demote(rec, "near_agree")
                rec.evidence = {**(rec.evidence or {}), "near_agree": {"group": nr.group, "char": hit[1], "solver": hit[0], "score": hit[2], "method": mo.method}}
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["near_agree_conflict"]))
                hits.append(f"{rec.id}「{rec.char}」≠3b {nr.group}.{hit[0]}:{hit[1]}")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
                break
    if hits:
        ctx.log(f"seed_admit p{page}: 3b 近字组量形冲突闸 {len(hits)} 格退回待审（doubt near_agree_conflict）：{'；'.join(hits)}")
    return n




def alt_hold_pass(ctx: RunContext, page: int, res, amap: dict, detail: bool) -> int:
    """选定备选列后（`amap`＝{列: alt_id}）按出口闸 `alt_quality` 把这些列上被拦的格降回待审；→ 降级格数。人裁不动。"""
    if not amap or not ctx.has_product("row_segment_gate_manifest", page):
        return 0
    try:
        man = ctx.product("row_segment_gate_manifest", page)
    except Exception:  # noqa: BLE001
        return 0
    from ..products.alt_id import alt_id_of, want_alt_id
    recs = [r for r in (getattr(man, "alt_quality", None) or []) if r.col in amap and alt_id_of(r) == want_alt_id(amap, r.col)]
    holds = {f.char_id: _hold_rec(f)
             for r in recs for f in r.cells_foreign if getattr(f, "hold", False) and f.char_id}
    if not holds:
        return 0
    heads = ("foreign", "trunc", "merge", "split")
    qh = {q.char_id: max(heads, key=lambda h: float(getattr(q, h, 0.0) or 0.0))
          for r in recs for q in r.cells_quality if getattr(q, "hold", False) and q.char_id} if detail else None
    return _foreign_hold_pass(ctx, page, res.columns, holds, qh)


#: 备选列无对位字格的非 ref 通道（CV4 2026-12-22，脉经备选列 20 格看图：明确错 4、存疑 4、对 12；其余通道本就靠对位字或字形背书）。
ALT_NOREF_CHANNELS = frozenset({"iron", "match_solo", "coord_fallback", "group_flow", "context"})


def table_hold_pass(ctx: RunContext, page: int, res) -> int:
    """表格页格（列号 ≥1000000，`core.table_cols`）一律不自动放行：表格格没有整理本行可对（`align_ref` 不对位它们），
    不看整理本的通道（iron／match_solo／group_flow／context…）在表格里没有「读序连续」这个前提，宁可送审。
    已放行、非人裁的退回待审（`evidence.table_hold`＝放行时的通道，不加疑问码；待审原因由 `char_decide_reasons` 按
    无整理本页（`ref_by_design`）落）。人裁不动。→ 降级格数。正文列没有这个列号，逐字节不变。"""
    n = 0
    for col in res.columns:
        if not is_table_col(col.col):
            continue
        for rec in col.chars or []:
            if not rec.admit or is_user_pin(rec):
                continue
            _demote(rec, "table_hold")
            rec.evidence = {**(rec.evidence or {}), "table_hold": rec.channel}
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if n:
        ctx.log(f"seed_admit p{page}: 表格格不放行，{n} 格退回待审（evidence.table_hold）")
    return n


def alt_noref_pass(ctx: RunContext, page: int, res, ref, channels=ALT_NOREF_CHANNELS) -> int:
    """备选列无对位字闸（`SeedAdmitParams.alt_noref_hold`，缺省开）。→ 降级格数。选定的备选列（`res.alt_cols`）里已放行、非人裁、
    走 `channels`（不看整理本的通道：iron／match_solo／coord_fallback／group_flow／context）放的格，若备选那份对位（`ref`＝备选视图的
    align_ref）在这一格没有对位字（文字对位与坐标对位都没有），退回待审：doubt `seg_defect`，`evidence.alt_noref`＝放行时的通道，
    `evidence.seg_kind`＝`alt_noref`。依据：备选劈字后 difflib 局部错位，邻格没对位，只剩这些不看整理本的通道在放
    （脉经 4:40:3:5a 土＝吐的半个、4:40:3:6 卜＝下、5:46:3:1a 一、6:39:4:4 會＝两字并格）。
    本页没有参照（`ref_kind` 为 none／没有对位记录）不判；人裁不动。"""
    amap = set(_alt_col_ids(res))
    if not amap or ref is None or getattr(ref, "ref_kind", "") == "none":
        return 0
    have = {r.id for r in (getattr(ref, "chars", None) or []) if getattr(r, "align_char", None)}
    have |= {r.id for r in (getattr(ref, "coord", None) or []) if getattr(r, "ref_char", None)}
    if not have:
        return 0
    n = 0
    hits: list[str] = []
    for col in res.columns:
        if col.col not in amap:
            continue
        for rec in col.chars or []:
            ch_ok = rec.channel in channels or (
                rec.channel == "human" and not is_user_pin(rec)
            )
            if (not rec.admit or rec.id in have or not ch_ok
                    or is_user_pin(rec) or "excluded" in (rec.evidence or {})):
                continue
            _demote(rec, "alt_noref")
            rec.evidence = {**(rec.evidence or {}), "alt_noref": rec.channel, "seg_kind": "alt_noref"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            hits.append(f"{rec.id}「{rec.char}」{rec.channel}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 备选列无对位字闸 {len(hits)} 格退回待审（doubt seg_defect／alt_noref）：{'；'.join(hits)}")
    return n


def _alt_col_ids(res):
    from ..products.alt_id import alt_cols_map
    return alt_cols_map(getattr(res, "alt_cols", None)).keys()




def _foreign_hold_pass(ctx: RunContext, page: int, out: list, holds: dict[str, dict],
                       q_heads: dict[str, str] | None = None, keep: frozenset = frozenset()) -> int:
    """字框外来墨高置信闸（只降级；CV0 2026-11-30，Sheldon 定「高置信时拦下」）。→ 降级格数。
    出口闸标了 `hold` 的格（字框里带进上下邻字一大截）送审：doubt 码 `seg_defect`（待审原因归 seg_defect），
    `evidence.seg_kind`＝bleed（`q_heads` 给了且该格是质量分拦截的，写 `cut_quality:<头>`，CV4 12-08 SGW 要按原因统计），`evidence.foreign_ink` 记分。人裁不动。开关在 cut_gate（`foreign_hold_nb`，书层写 0 关）。"""
    if not holds:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            f = holds.get(rec.id)
            if f is None or is_user_pin(rec):
                continue
            if rec.id in keep and rec.admit:   # `hold_keep_ref_agree`：机器＝参校且库首位高分，不降（记 evidence，不加 doubt）；keep 是前面算的，中途已被别的闸降掉的格照旧走下面（留 seg_defect 记号）
                rec.evidence = {**(rec.evidence or {}), "foreign_ink": f, "hold_kept": "foreign_hold"}
                continue
            kind = (f"cut_quality:{q_heads[rec.id]}" if q_heads and rec.id in q_heads
                    else "frame_residue" if f.get("end_hold") else "merged" if f.get("wide_hold") else "bleed")
            rec.evidence = {**(rec.evidence or {}), "foreign_ink": f, "seg_kind": kind}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            if rec.admit:
                _demote(rec, "foreign_hold")
                hits.append(f"{rec.id}「{rec.char}」" + (f"列端框线 {f['end_rows']} 行" if f.get("end_hold") else "宽扁并格" if f.get("wide_hold") else f"nb {f['nb']:.2f}"))
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 字框外来墨高置信 {len(hits)} 格退回待审（doubt seg_defect）：{'；'.join(hits)}")
    return n



def _ink_mark_pass(ctx: RunContext, page: int, out: list, amap: dict,
                   facts: tuple[dict[str, set[str]], set[str]] | None) -> int:
    """`SeedAdmitParams.ink_marks`：读 Step4 格旗 `ink_seal`／`ink_speck`（`cell_shrink.ink_marks`）。→ 放行格数净增（可负）。

    「对位无字」＝逐字对位（`amap`，align_ref）里这格没有参校本字。印（旗 `ink_seal` 或已判 `occluded`）：对位无字 → 非字放行
    （通道 seal，同 `_review_lanes_pass` coord_blank 那支的写法）；有字 → 送审 occluded。墨点（旗 `ink_speck`）：对位无字 → 非字放行
    （通道 blank_ink，同 `_blank_ink_pass`）；有字 → 送审 seg_defect。人裁、排除名单上的格不动。
    `facts`：4c `cell_state` 产物里存的格旗（`ink_mark_facts` 的结果）；必给（None＝本页没有格旗），不再现算。"""
    if facts is None:
        return 0
    flags, half = facts
    n = 0
    for col in out:
        for rec in col.chars or []:
            fl = flags.get(rec.id, set())
            doubts = set(rec.doubts or [])
            if is_user_pin(rec) or "excluded" in doubts:
                continue
            seal = "ink_seal" in fl or "occluded" in doubts
            speck = "ink_speck" in fl and not seal
            if not (seal or speck):
                continue
            ref = (amap.get(rec.id) or (None,))[0]
            ev = rec.evidence or {}
            if speck and rec.id in half:
                ev = {**ev, "speck_half": True}       # 贴着同列别的字：多是切坏的半字，不判非字
            non_user_human = _is_human_marked(rec) and not is_user_pin(rec)
            if not ref and not (speck and rec.id in half) and not non_user_human:
                if rec.admit and rec.char is None and rec.channel in ("seal", "blank_ink"):
                    continue
                was = rec.admit
                lane, via = ("seal", "ink_seal") if seal else ("blank_ink", "ink_speck")
                rec.admit, rec.channel, rec.provenance, rec.char = True, lane, lane, None
                rec.evidence = {**ev, "lane": {"lane": lane, "via": via, "nonchar": True, "ref_blank": True,
                                               "prev_doubts": sorted(doubts)}, "no_glyph_lib": True}
                rec.doubts = ["lane_seal" if seal else "blank_ink"]
                n += 0 if was else 1
                continue
            if seal:
                if "occluded" in doubts and not rec.admit:
                    continue
                rec.evidence = {**ev, "occluded": ev.get("occluded") or {"via": "ink_seal"}}
                rec.doubts = sorted(doubts | {"occluded"})
                if rec.admit:
                    _demote(rec, "ink_marks")
                    n -= 1
                rec.admit, rec.channel, rec.provenance = False, None, ""
                if not non_user_human:
                    rec.char = ref
            else:
                rec.evidence = {**ev, "seg_box": sorted(set(ev.get("seg_box") or []) | {"ink_speck"})}
                rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "seg_defect"]))
                if rec.admit:
                    _demote(rec, "ink_marks")
                    rec.admit, rec.channel, rec.provenance = False, None, ""
                    n -= 1
    if n:
        ctx.log(f"seed_admit p{page}: 墨迹记号 放行净增 {n} 格")
    return n


# 证据计分（CV0 12-23）：alt_hold_pass 在本模块里直接调本遍，包上后外来墨这一步记在 foreign_hold 名下（不并进 alt_hold），
# 二期放开 alt_hold 不会连外来墨一起放（CV4 12-23 复核提醒）。
from . import admit_score as _score  # noqa: E402

_foreign_hold_pass = _score.traced("foreign_hold", _foreign_hold_pass)
