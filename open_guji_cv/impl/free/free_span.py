"""自由版式：列（`ColumnRec`）在页上的横向范围。

从 free_cells 拆出来：line_ocr 只用 column_span，free_cells 常改（切字算法），拆开后改切字不让 line_ocr（OCR）连带过期。
"""

from __future__ import annotations

import numpy as np

from ...core.anchor import x_tr_to_tl


def seam_rows(col, W: int) -> tuple[np.ndarray, np.ndarray]:
    """列（`ColumnRec`）采样的缝 → 逐行左右缝 x（左上原点，相对列的 y0）。"""
    h = int(col.y1 - col.y0)
    ys = np.r_[np.arange(0, h, col.step), h - 1][:len(col.right)]
    rows = np.arange(h)
    right = np.interp(rows, ys, [x_tr_to_tl(x, W) for x in col.right])
    left = np.interp(rows, ys, [x_tr_to_tl(x, W) for x in col.left])
    return np.round(left).astype(int), np.round(right).astype(int)


def column_span(col, W: int) -> tuple[int, int]:
    """列图在页上横向裁的范围 [xa, xb)（左上原点）：左右缝外接再各让几 px。Step2-b、Step3 共用。"""
    left, right = seam_rows(col, W)
    return max(0, int(left.min()) - 4), min(W, int(right.max()) + 5)
