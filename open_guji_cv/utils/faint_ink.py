# -*- coding: utf-8 -*-
"""淡墨灰度页：读图时转黑白（A21，CV0 2026-12-24 定；全上古文 023 有 29 页灰度淡印图，字被判空）。

灰度扫描图里的淡墨笔画大半落在灰度 128–200 之间，几何链路按「灰度 < 128 算墨」数就丢了大半，格被判空、框只包半个字。
这里按**像素**判页：灰度 < 200 的点里，落在 [128, 200) 的占四分之一以上才算淡印页（CV2 在八册 1,393 页上量过，
只命中 023 的 29 页）；命中的页按灰度 < `FAINT_INK_THR` 重新二值（墨 0、底 255）。黑白页（已两值）与普通灰度页
判不中，原样返回，逐字节不变。只换读进来的图，不换页图文件（框、裁定、人审看的原图都不动）。
册配置 `faint_binarize: [页号…]` 点名的页才转（缺省空＝关，不进指纹）；`faint_ink_pages()` 是按像素找候选淡印页的扫描工具，不自动用。
"""
from __future__ import annotations

import numpy as np

FAINT_INK_THR = 185
FAINT_LOW = 128
FAINT_HIGH = 200
FAINT_FRAC = 0.25


def faint_fraction(gray: np.ndarray) -> float:
    """灰度 < 200 的点里落在 [128, 200) 的占比；没有墨点返回 0。"""
    if gray.ndim != 2:
        return 0.0
    n = int((gray < FAINT_HIGH).sum())
    if n == 0:
        return 0.0
    k = int(((gray >= FAINT_LOW) & (gray < FAINT_HIGH)).sum())
    return k / n


def is_faint_gray(gray: np.ndarray) -> bool:
    return faint_fraction(gray) > FAINT_FRAC


def binarize_faint(gray: np.ndarray, thr: int = FAINT_INK_THR) -> np.ndarray:
    """淡印页转黑白：灰度 < thr 记 0，其余 255。"""
    return np.where(gray < thr, 0, 255).astype(np.uint8)


def maybe_binarize_faint(gray: np.ndarray) -> np.ndarray:
    """淡印页转黑白，其余页原样（同一个对象）。"""
    return binarize_faint(gray) if is_faint_gray(gray) else gray


def faint_ink_pages(pages_gray: "dict[int, np.ndarray]") -> list[int]:
    """扫描用：给 {页号: 灰度图}，返回按像素判是淡印页的页号（不在读图时自动用，册配置要点名）。"""
    return sorted(p for p, g in pages_gray.items() if is_faint_gray(g))
