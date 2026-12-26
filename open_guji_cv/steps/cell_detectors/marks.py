# -*- coding: utf-8 -*-
"""格级墨迹记号与印章／遮挡探测器（4c `cell_state`）：零 `r.admit`／`seed_admit`／`admit_score` 依赖。"""
from __future__ import annotations

from ...core.step import RunContext
from ...products.kinds.recog import PageAlignRef, PageMatch
from ...utils.gap import is_gap
from ..decide import _opt
from .geom import _g

#: 墨点格与同列（横向有重叠的）非墨点字框纵向相距不到这么多×本页字宽中位数，就当切坏的半字（朱楓林集 53:5:8「夫」上一竖贴着下半，-10px；
#: 孤立墨点 ≥44px，两个相邻墨点 25:9:8/9 互不算）
SPECK_HALF_GAP = 0.2


def _speck_halves(char_cols) -> set[str]:
    """`ink_speck` 格里贴着同列别的字的（`SPECK_HALF_GAP`）：切坏的半字。→ 格 id 集合。"""
    ws = sorted(float(_g(x, "width") or 0) for c in char_cols for x in (_g(c, "chars") or [])
                if _g(x, "cell_type") == "char" and not _g(x, "sub"))
    if not ws:
        return set()
    lim = SPECK_HALF_GAP * ws[len(ws) // 2]
    out: set[str] = set()
    for c in char_cols:
        xs = [x for x in (_g(c, "chars") or []) if _g(x, "cell_type") == "char" and not _g(x, "sub") and _g(x, "bbox_page")]
        for x in xs:
            if "ink_speck" not in (_g(x, "flags") or []):
                continue
            b = _g(x, "bbox_page")
            for y in xs:
                if y is x or "ink_speck" in (_g(y, "flags") or []):
                    continue
                yb = _g(y, "bbox_page")
                if min(b[2], yb[2]) - max(b[0], yb[0]) > 0 and max(yb[1] - b[3], b[1] - yb[3]) < lim:
                    out.add(str(_g(x, "id")))
                    break
    return out


# ── 格级墨迹记号 `ink_marks`（CV2，2026-11-28，朱楓林集 MBJ 报）────────────────────────────────────
def ink_mark_facts(ctx: RunContext, page: int) -> tuple[dict[str, set[str]], set[str]] | None:
    """格旗 → ({格 id: 旗集}, 贴着同列别字的墨点格集合 `speck_half`)；读不到 `char_index` 返回 None。不看放行状态；4c `cell_state` 的证据。"""
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return None
    flags = {str(_g(x, "id")): set(_g(x, "flags") or []) for c in (_g(ci, "columns") or []) for x in (_g(c, "chars") or [])}
    return flags, _speck_halves(_g(ci, "columns") or [])


#: 「坐标位置上整理本没字」只说明没参照，不证明格里没字：字形库首选达到这个覆盖度就当格里有字（史記 39:2:7:10「八」0.92）。
_KEEP_INK_COV = 0.85


def _lib_reads_char(r, keep_cov: float) -> bool:
    """库认得出这一格（判 same，或判 unsure 且首位相似度 ≥ `keep_cov`）：印压真字，不按印纹判空。"""
    if r.verdict == "same":
        return True
    top = max((float(c[1]) for c in (r.candidates or [])), default=float(r.cov or 0.0))
    return r.verdict == "unsure" and top >= keep_cov


def _manual_seal_cells(ctx: RunContext, page: int) -> set[tuple[int, int, str]]:
    """人定印框（`seals` 产物里 `source="manual"` 的印）压着的格 {(col, slot, sub)}；重叠门槛同遮挡判据
    （大印 `OCC_SEAL_OVERLAP`、小印 `OCC_CRISP_OVERLAP`）。没有 `seals` 产物或 Step3 字格就是空集。"""
    from ..occlusion import OCC_CRISP_OVERLAP, OCC_SEAL_OVERLAP, seal_overlap_cells
    has = getattr(ctx, "has_product", None)
    if has is None or not has("seals", page):
        return set()
    seals = [s for s in ctx.product("seals", page).seals if s.source == "manual"]
    cells = _opt(ctx, "cells", page) if seals else None
    if cells is None:
        return set()
    return (set(seal_overlap_cells(cells, seals, "stain", OCC_SEAL_OVERLAP))
            | set(seal_overlap_cells(cells, seals, "crisp", OCC_CRISP_OVERLAP)))


def _ink_kept(ctx: RunContext, page: int, match: PageMatch | None = None) -> set[str]:
    """不许按 `coord_blank` 判非字的格 id：人钉列（`manual_cells`）里有候选字的格，或字形库认得出的格
    （判 same，或首位覆盖度 ≥ `_KEEP_INK_COV`）。这些格最多挂待审。
    小印（`crisp`，御覽之寶一类）压着的格不算认得出：篆文笔画库里常配出 0.9 以上的假字（殿本 21:225 空叶）。"""
    if match is None:
        match = _opt(ctx, "glyph_match", page)
        if match is None:
            return set()
    cells = _opt(ctx, "cells", page)
    pinned = {c.col for c in cells.columns if "manual_cells" in (c.flags or [])} if cells is not None else set()
    seal: set = set()
    has = getattr(ctx, "has_product", None)
    if cells is not None and has is not None and has("seals", page):
        from ..occlusion import OCC_CRISP_OVERLAP, seal_overlap_cells
        seal = set(seal_overlap_cells(cells, ctx.product("seals", page).seals, "crisp", OCC_CRISP_OVERLAP))
    return {r.id for cc in match.columns for r in cc.chars
            if (cc.col in pinned and r.candidates)
            or ((cc.col, r.slot, r.sub or "") not in seal and _lib_reads_char(r, _KEEP_INK_COV))}


def _occluded(ctx: RunContext, page: int, match: PageMatch, p,
              amap: dict, kept: set[str] | None = None) -> dict[str, tuple[float, str | None, str]]:
    """本页被印章／大片污损遮住的格 → {字位 id: (密度, 默认字, 默认字来源)}。

    来源：`coord`（坐标对位的整理本字）/ `coord_blank`（坐标对位说是空格位，默认字 None）/
    `align`（现役对位字）/ `none`。读不到 Step3 字格或原图就当没有遮挡（返回空表）。"""
    from ..occlusion import page_occluded
    hit = page_occluded(ctx, page, p)
    if not hit:
        return {}
    ref: PageAlignRef | None = _opt(ctx, "align_ref", page)
    coord = {c.id: c.ref_char for c in (ref.coord if ref else [])}
    past = set()
    if ref is not None:
        from ..align_ref_coord import COORD_PAST_LEAF
        past = {int(k) for k, v in ref.coord_fallback.items() if v == COORD_PAST_LEAF}
    if p.occluded_ref_empty_blank and ref is not None:
        past |= {int(k) for k, v in ref.coord_fallback.items() if v == "整理本行为空"}
    manual = _manual_seal_cells(ctx, page) if p.occluded_manual_seal_blank else set()
    if kept is None:
        kept = _ink_kept(ctx, page, match)
    out: dict[str, tuple[float, str | None, str]] = {}
    for cc in match.columns:
        blank_col = cc.col in past and not any(
            r.id in amap and not (p.occluded_seal_align_yield and (cc.col, r.slot, r.sub or "") in hit)
            for r in cc.chars)
        for r in cc.chars:
            dens = hit.get((cc.col, r.slot, r.sub or ""))
            if dens is None:
                continue
            seal_blank = (r.id not in coord
                          and ((blank_col and p.occluded_seal_align_yield)
                               or (cc.col, r.slot, r.sub or "") in manual)
                          and not _lib_reads_char(r, p.occluded_seal_keep_cov))
            if seal_blank:
                out[r.id] = (dens, None, "coord_blank")
            elif r.id in coord and is_gap(coord[r.id]):
                out[r.id] = (dens, None, "coord_pua")
            elif r.id in coord:
                ch = coord[r.id]
                out[r.id] = (dens, ch or None, "coord" if ch else "coord_blank")
            elif r.id in amap:
                out[r.id] = (dens, amap[r.id][0], "align")
            elif blank_col:
                out[r.id] = (dens, None, "coord_blank")
            else:
                out[r.id] = (dens, None, "none")
            if out[r.id][2] == "coord_blank" and r.id in kept and not seal_blank:
                out[r.id] = (dens, None, "none")
    return out
