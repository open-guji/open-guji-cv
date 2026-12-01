"""列端有没有整字的墨落在格网之外（2026-12-01，CV2 Q9，全唐文 031–060 均分格首末字漏切）。

`row_segment.grid_end_regrow`（漏字就补一格）和 `cut_gate.end_ink_rows`（漏字就报旗 `cell_end_missing`）共用同一把尺子：
列图 [lo, hi) 行里、列宽中间 70% 的墨占比 ≥ 5% 的行数。离框线 `END_FRAME_MARGIN` 行以内的墨不算（框线、框线边的污渍）。
全唐文 64 页 bench 544 列：好列这一段最多约 30 行，漏字列 120–151 行，阈值取 60。"""
from __future__ import annotations

END_FRAME_MARGIN = 25
"""离框线这么多行以内的墨不算。"""


def end_ink_rows(img, content_x, lo: float, hi: float, ink_threshold: int, frac: float = 0.05) -> int:
    """列图 [lo, hi) 行里、列宽中间 70% 的墨占比 ≥ frac 的行数。"""
    h, w = img.shape[:2]
    cx = content_x or (0, w)
    a, b = int(cx[0] + (cx[1] - cx[0]) * 0.15), int(cx[1] - (cx[1] - cx[0]) * 0.15)
    lo, hi = max(0, int(lo)), min(h, int(hi))
    if hi <= lo or b <= a:
        return 0
    g = img if img.ndim == 2 else img.mean(axis=2)
    return int(((g[lo:hi, a:b] < ink_threshold).mean(axis=1) > frac).sum())
