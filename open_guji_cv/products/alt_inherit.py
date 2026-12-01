"""备选切法的列继承主切法的 5-b 生僻字候选（`alt_inherit_rare`，CV4 2026-11-29，脉经 2:25:4）。

背景：备选列的 5-b 候选与上下文裁决的生僻字映射是丢掉的（`alt_view.DROP_KINDS`），备选那遍准入里凡靠 5-b 放行的格
（库 unsure、5-b 首位对的生僻字：厭、聶、葉……）都变成待审，整列比较里备选吃亏，明明切对的列选不上。
备选格与主切法同号格的框几乎重合（同一个字，只是 cell_shrink 内缩略有不同）时，5-b 候选是同一张图的候选，可以直接继承。

只认同 (列, 格号, a/b) 的格，且沿列方向的一维 IoU ≥ `iou_min`；框对不上的格仍然没有 5-b。
"""
from __future__ import annotations

from .alt_id import alt_by_col

ALT_INHERIT_IOU = 0.85


def _iou1d(a: tuple[float, float], b: tuple[float, float]) -> float:
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union > 0 else 0.0


def _spans(columns) -> dict[tuple[int, int, str], tuple[float, float]]:
    out: dict[tuple[int, int, str], tuple[float, float]] = {}
    for c in columns or ():
        for x in getattr(c, "cells", None) or ():
            y0, y1 = getattr(x, "y0", None), getattr(x, "y1", None)
            if y0 is None or y1 is None:
                continue
            out[(c.col, x.slot, getattr(x, "sub", None) or "")] = (float(y0), float(y1))
    return out


def inherited_ids(cells, match, iou_min: float = ALT_INHERIT_IOU) -> set[str]:
    """备选列里框与主切法同号格重合（一维 IoU ≥ `iou_min`）的格 id（与主切法同号）。
    `cells`＝`PageCells`，`match`＝`PageMatch`（只用它的 `alt_columns` 里的格号）；缺任一就空。"""
    if cells is None or match is None or not getattr(match, "alt_columns", None):
        return set()
    main = _spans(getattr(cells, "columns", None))
    alt = _spans(alt_by_col(getattr(cells, "alt_columns", None)).values())
    out: set[str] = set()
    for cc in match.alt_columns:
        for r in cc.chars:
            k = (cc.col, r.slot, r.sub or "")
            if k in main and k in alt and _iou1d(main[k], alt[k]) >= iou_min:
                out.add(r.id)
    return out


def rare_with_inherited(rare, ids: set[str], cols):
    """`PageRare` 里 `cols` 这几列换成「只留可继承格」的列（主切法的 5-b 记录，id 同号）；别的列原样。"""
    if rare is None or not cols or not ids:
        return rare
    from .kinds.recog import ColumnRare
    keep = []
    for c in rare.columns:
        if c.col in cols:
            sub = [r for r in c.chars if r.id in ids]
            if sub:
                keep.append(ColumnRare(col=c.col, ok=c.ok, error=c.error, chars=sub))
        else:
            keep.append(c)
    return rare.model_copy(update={"columns": keep})
