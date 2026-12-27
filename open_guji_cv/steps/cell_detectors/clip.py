# -*- coding: utf-8 -*-
"""首尾行裁边断画探针（W12，纯几何+可选图像助手）。

- 模块顶层零 numpy/cv2/PIL/`admit`/`seed_admit` 依赖；图像处理仅在函数内部懒加载。
- 严格供 PROBE_ONLY 遥测与离线审计使用，不改动任何放行/切分决策。
"""
from __future__ import annotations

from math import ceil, floor
from typing import Any, Iterable, Mapping

EDGE_CLIP_MIN_DROP_PX = 10.0
EDGE_CLIP_F1_W_FRAC = 0.40
EDGE_CLIP_F1_MAX_CC_W_RATIO = 1.5
EDGE_CLIP_F1_MAX_DIST = 5.0
EDGE_CLIP_F1_MIN_ASPECT = 2.0
EDGE_CLIP_F2_MIN_INK = 0.35

__all__ = [
    "EDGE_CLIP_MIN_DROP_PX",
    "EDGE_CLIP_F1_W_FRAC",
    "EDGE_CLIP_F1_MAX_CC_W_RATIO",
    "EDGE_CLIP_F1_MAX_DIST",
    "EDGE_CLIP_F1_MIN_ASPECT",
    "EDGE_CLIP_F2_MIN_INK",
    "detect_edge_clip_cell",
    "page_edge_clip_candidates",
    "probe_edge_clip_disagrees",
]


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _to_ink_mask(gray_or_bin: Any, ink_thr: int):
    """把灰度/二值 ndarray 或 PIL Image 转为二维 bool 墨迹掩码（True=墨）。"""
    import numpy as np

    if not isinstance(gray_or_bin, np.ndarray):
        # 兼容 PIL.Image 或类数组对象
        arr = np.asarray(gray_or_bin)
    else:
        arr = gray_or_bin

    if arr.ndim == 3:
        arr = arr[..., :3].mean(axis=2)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D/3D image, got shape {arr.shape!r}")
    if arr.dtype == np.bool_:
        return arr
    return arr < ink_thr


def _connected_components_8(ink):
    """8 连通域标记，返回 `(num_labels, labels, widths)`。优先用 cv2，回退 scipy.ndimage。"""
    import numpy as np

    try:
        import cv2

        n, labels, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
        widths = stats[:, cv2.CC_STAT_WIDTH]
        return int(n), labels, widths
    except ImportError:
        from scipy import ndimage

        struct = np.ones((3, 3), dtype=np.uint8)
        labels, n = ndimage.label(ink, structure=struct)
        widths = np.zeros(int(n) + 1, dtype=np.int32)
        for lbl, sl in enumerate(ndimage.find_objects(labels), start=1):
            if sl is not None:
                widths[lbl] = int(sl[1].stop - sl[1].start)
        return int(n) + 1, labels, widths


def _clamp_box(bbox: Iterable[float], w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (float(v) for v in bbox)
    return (
        max(0, min(w, int(floor(x0)))),
        max(0, min(h, int(floor(y0)))),
        max(0, min(w, int(ceil(x1)))),
        max(0, min(h, int(ceil(y1)))),
    )


def _eval_side(
    ink,
    labels,
    full_widths,
    *,
    side: str,
    cs_bbox_tl: tuple[float, float, float, float],
    rs_bbox_tl: tuple[float, float, float, float],
    neighbor_bboxes_tl: Iterable[Iterable[float]],
    scale: float,
) -> dict[str, Any] | None:
    import numpy as np

    img_h, img_w = ink.shape
    cs_x0, cs_y0, cs_x1, cs_y1 = cs_bbox_tl
    rs_x0, rs_y0, rs_x1, rs_y1 = rs_bbox_tl

    if side == "top":
        drop = cs_y0 - rs_y0
        if drop < EDGE_CLIP_MIN_DROP_PX * scale:
            return None
        by0 = max(0, int(floor(rs_y0)))
        by1 = min(img_h, int(ceil(cs_y0)))
    elif side == "bottom":
        drop = rs_y1 - cs_y1
        if drop < EDGE_CLIP_MIN_DROP_PX * scale:
            return None
        by0 = max(0, int(floor(cs_y1)))
        by1 = min(img_h, int(ceil(rs_y1)))
    else:
        return None

    bx0 = max(0, int(floor(min(cs_x0, rs_x0))))
    bx1 = min(img_w, int(ceil(max(cs_x1, rs_x1))))
    if by1 <= by0 or bx1 <= bx0:
        return None

    band_h = by1 - by0
    bw = float(bx1 - bx0)
    if bw <= 0:
        return None

    ink_band = ink[by0:by1, bx0:bx1]
    nonbr = np.ones((band_h, bx1 - bx0), dtype=bool)
    for nb in neighbor_bboxes_tl or ():
        nx0, ny0, nx1, ny1 = _clamp_box(nb, img_w, img_h)
        ix0, iy0 = max(bx0, nx0), max(by0, ny0)
        ix1, iy1 = min(bx1, nx1), min(by1, ny1)
        if ix1 > ix0 and iy1 > iy0:
            nonbr[iy0 - by0 : iy1 - by0, ix0 - bx0 : ix1 - bx0] = False

    nonbr_area = int(nonbr.sum())
    if nonbr_area <= 0:
        return None

    ink_nonbr = ink_band & nonbr
    f2_nonbr = float(ink_nonbr.sum()) / float(nonbr_area)
    if f2_nonbr < EDGE_CLIP_F2_MIN_INK:
        return None

    lab_band = labels[by0:by1, bx0:bx1]
    cand_labels = np.unique(lab_band[ink_nonbr])
    best: tuple[float, float, dict[str, Any]] | None = None
    max_cc_w = EDGE_CLIP_F1_MAX_CC_W_RATIO * bw
    max_dist = EDGE_CLIP_F1_MAX_DIST * scale

    for lbl in cand_labels:
        if lbl <= 0:
            continue
        full_cc_w = float(full_widths[int(lbl)])
        if full_cc_w >= max_cc_w:
            continue
        ys, xs = np.nonzero((lab_band == lbl) & nonbr)
        if xs.size == 0:
            continue
        cx0, cx1 = int(xs.min()), int(xs.max()) + 1
        cy0, cy1 = int(ys.min()), int(ys.max()) + 1
        cc_w = float(cx1 - cx0)
        cc_h = float(cy1 - cy0)
        w_frac = cc_w / bw
        aspect = cc_w / max(1.0, cc_h)
        dist = float(cy0) if side == "bottom" else float(band_h - cy1)
        if (
            w_frac < EDGE_CLIP_F1_W_FRAC
            or dist > max_dist
            or aspect < EDGE_CLIP_F1_MIN_ASPECT
        ):
            continue
        info = {
            "side": side,
            "drop_px": round(float(drop), 2),
            "w_frac": round(float(w_frac), 4),
            "dist": round(float(dist), 2),
            "aspect": round(float(aspect), 3),
            "f2_nonbr": round(float(f2_nonbr), 4),
        }
        rank = (w_frac, -dist)
        if best is None or rank > (best[0], best[1]):
            best = (w_frac, -dist, info)

    return best[2] if best is not None else None


def detect_edge_clip_cell(
    gray_or_bin: Any,
    *,
    cs_bbox_tl: Iterable[float],
    rs_bbox_tl: Iterable[float],
    neighbor_bboxes_tl: Iterable[Iterable[float]] = (),
    is_first: bool = False,
    is_last: bool = False,
    scale: float = 1.0,
    ink_thr: int = 128,
) -> dict[str, Any] | None:
    """检测单个列端格是否存在裁边断画（F1_strict AND F2_nonbr）。"""
    if gray_or_bin is None or (not is_first and not is_last):
        return None
    if scale <= 0:
        return None

    cs_t = tuple(float(v) for v in cs_bbox_tl)
    rs_t = tuple(float(v) for v in rs_bbox_tl)
    sides: list[str] = []
    if is_first and (cs_t[1] - rs_t[1]) >= EDGE_CLIP_MIN_DROP_PX * scale:
        sides.append("top")
    if is_last and (rs_t[3] - cs_t[3]) >= EDGE_CLIP_MIN_DROP_PX * scale:
        sides.append("bottom")
    if not sides:
        return None

    ink = _to_ink_mask(gray_or_bin, ink_thr)
    _n, labels, full_widths = _connected_components_8(ink)
    nbs = list(neighbor_bboxes_tl or ())

    best_hit: dict[str, Any] | None = None
    for side in sides:
        hit = _eval_side(
            ink,
            labels,
            full_widths,
            side=side,
            cs_bbox_tl=cs_t,  # type: ignore[arg-type]
            rs_bbox_tl=rs_t,  # type: ignore[arg-type]
            neighbor_bboxes_tl=nbs,
            scale=scale,
        )
        if hit is not None and (best_hit is None or hit["f2_nonbr"] > best_hit["f2_nonbr"]):
            best_hit = hit
    return best_hit


def _quad_to_bbox(quad: Any) -> tuple[float, float, float, float] | None:
    if not quad:
        return None
    pts = list(quad)
    if not pts:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for p in pts:
        if isinstance(p, Mapping):
            xs.append(float(p["x"]))
            ys.append(float(p["y"]))
        else:
            xs.append(float(p[0]))
            ys.append(float(p[1]))
    return (min(xs), min(ys), max(xs), max(ys))


def _page_bbox_to_tl(bbox: Iterable[float], width: int) -> tuple[float, float, float, float]:
    try:
        from ...feedback.cell_image import to_tl_box

        return tuple(float(v) for v in to_tl_box(bbox, width))  # type: ignore[return-value]
    except Exception:  # noqa: BLE001
        x0, y0, x1, y1 = (float(v) for v in bbox)
        a, b = width - 1 - x1, width - 1 - x0
        return (float(floor(a)), float(floor(y0)), float(ceil(b)) + 1.0, float(ceil(y1)) + 1.0)


def page_edge_clip_candidates(
    gray_or_bin: Any,
    char_cols: Iterable[Any] | None,
    rs_cols: Iterable[Any] | None,
    *,
    scale: float = 1.0,
    ink_thr: int = 128,
) -> dict[str, dict[str, Any]]:
    """对整页列端非 sub 的 `cell_type == "char"` 格运行裁边断画探针。缺图或 `row_segment` 返回 `{}`。"""
    if gray_or_bin is None or not char_cols or not rs_cols:
        return {}

    ink = _to_ink_mask(gray_or_bin, ink_thr)
    _img_h, img_w = ink.shape

    rs_index: dict[tuple[int, str | None], dict[tuple[int, str | None], tuple[float, float, float, float]]] = {}
    for rcol in rs_cols:
        col_no = _get(rcol, "col")
        if col_no is None:
            continue
        alt_id = _get(rcol, "alt_id")
        cell_map: dict[tuple[int, str | None], tuple[float, float, float, float]] = {}
        for cell in _get(rcol, "cells") or ():
            slot = _get(cell, "slot")
            if slot is None:
                continue
            sub = _get(cell, "sub") or None
            qbox = _quad_to_bbox(_get(cell, "quad_page"))
            if qbox is not None:
                cell_map[(int(slot), sub)] = _page_bbox_to_tl(qbox, img_w)
        rs_index[(int(col_no), alt_id)] = cell_map

    # 预收集整页字框，作为邻格屏蔽掩码
    all_cs_tl: dict[str, tuple[float, float, float, float]] = {}
    col_entries: list[tuple[int, str | None, list[Any]]] = []
    for ccol in char_cols:
        col_no = _get(ccol, "col")
        if col_no is None:
            continue
        alt_id = _get(ccol, "alt_id")
        chars = list(_get(ccol, "chars") or ())
        col_entries.append((int(col_no), alt_id, chars))
        for ch in chars:
            cid = str(_get(ch, "id") or "")
            bp = _get(ch, "bbox_page")
            if cid and bp is not None:
                all_cs_tl[cid] = _page_bbox_to_tl(bp, img_w)

    hits: dict[str, dict[str, Any]] = {}
    labels_cache: tuple[int, Any, Any] | None = None

    for col_no, alt_id, chars in col_entries:
        rs_cells = rs_index.get((col_no, alt_id)) or rs_index.get((col_no, None))
        if not rs_cells:
            continue
        main_chars = [ch for ch in chars if not _get(ch, "sub")]
        if not main_chars:
            continue
        last_i = len(main_chars) - 1
        for i, ch in enumerate(main_chars):
            is_first = i == 0
            is_last = i == last_i
            if not is_first and not is_last:
                continue
            if _get(ch, "cell_type") != "char":
                continue
            cid = str(_get(ch, "id") or "")
            slot = _get(ch, "slot")
            if not cid or slot is None:
                continue
            cs_tl = all_cs_tl.get(cid)
            rs_tl = rs_cells.get((int(slot), None))
            if cs_tl is None or rs_tl is None:
                continue

            sides: list[str] = []
            if is_first and (cs_tl[1] - rs_tl[1]) >= EDGE_CLIP_MIN_DROP_PX * scale:
                sides.append("top")
            if is_last and (rs_tl[3] - cs_tl[3]) >= EDGE_CLIP_MIN_DROP_PX * scale:
                sides.append("bottom")
            if not sides:
                continue

            if labels_cache is None:
                labels_cache = _connected_components_8(ink)
            _n, labels, full_widths = labels_cache
            nbs = [b for k, b in all_cs_tl.items() if k != cid]

            best_hit: dict[str, Any] | None = None
            for side in sides:
                hit = _eval_side(
                    ink,
                    labels,
                    full_widths,
                    side=side,
                    cs_bbox_tl=cs_tl,
                    rs_bbox_tl=rs_tl,
                    neighbor_bboxes_tl=nbs,
                    scale=scale,
                )
                if hit is not None and (best_hit is None or hit["f2_nonbr"] > best_hit["f2_nonbr"]):
                    best_hit = hit
            if best_hit is not None:
                hits[cid] = best_hit

    return hits


def _extract_ref_char(entry: Any) -> str | None:
    if entry is None:
        return None
    if isinstance(entry, str):
        return entry or None
    val = _get(entry, "align_char") or _get(entry, "ref_char") or _get(entry, "char")
    return str(val) if val else None


def _extract_coord_char(entry: Any) -> str | None:
    if entry is None:
        return None
    if isinstance(entry, str):
        return entry or None
    val = _get(entry, "coord_char") or _get(entry, "char")
    return str(val) if val else None


def _extract_lib_top1(entry: Any) -> str | None:
    if entry is None:
        return None
    if isinstance(entry, str):
        return entry or None
    cands = _get(entry, "candidates")
    if isinstance(cands, (list, tuple)) and cands:
        first = cands[0]
        if isinstance(first, (list, tuple)) and first:
            return str(first[0]) if first[0] else None
        if isinstance(first, Mapping):
            ch = first.get("char")
            return str(ch) if ch else None
        if isinstance(first, str):
            return first or None
    val = _get(entry, "lib_top1") or _get(entry, "lib_top") or _get(entry, "top1") or _get(entry, "char")
    return str(val) if val else None


def probe_edge_clip_disagrees(
    clip_hits: Mapping[str, Any] | Iterable[str] | None,
    recs: Iterable[Any],
    *,
    align_map: Mapping[str, Any] | None = None,
    coord_map: Mapping[str, Any] | None = None,
    gm_map: Mapping[str, Any] | None = None,
) -> list[str]:
    """返回命中裁边断画且与 coord / ref / lib_top1 至少一路存在分歧的格号列表。"""
    if not clip_hits:
        return []
    hit_ids = set(clip_hits.keys()) if isinstance(clip_hits, Mapping) else set(clip_hits)
    out: list[str] = []
    seen: set[str] = set()
    for rec in recs:
        cid = str(_get(rec, "id") or "")
        if not cid or cid in seen or cid not in hit_ids:
            continue
        char = _get(rec, "char")
        ch = str(char) if char else None
        ref = _extract_ref_char(align_map.get(cid)) if align_map else None
        coord = _extract_coord_char(coord_map.get(cid)) if coord_map else None
        lib_top1 = _extract_lib_top1(gm_map.get(cid)) if gm_map else None
        if any(val is not None and val != ch for val in (coord, ref, lib_top1)):
            out.append(cid)
            seen.add(cid)
    return out
