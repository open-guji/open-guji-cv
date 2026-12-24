"""抬头列窗口上界上提：抬头字整字落在窗口之上（column_warp `head_extend`，WYG 汉书02线 P0-B，2026-12-21）。

问题：抬头列的窗口上界＝抬头框线心（`head_raise_inner_y`）再开 `head_pad`（30px）。有的列抬得更高（两级抬头、夹注抬头），
首字整个（甚至两三个字）落在窗口之上，列图里根本没有，row_segment 看不到、切不出格，识字少一个字、全列错位。
后汉书 24:11:2、30:91:2、30:91:5、30:92:6 是实例（后汉书线 12-21 回归：end_ink_absorb 只看列图内，这 4 列「必过」0/4）。

做法：窗口上界之上、两条边线之间（拉直后）逐行量墨占比（取中间 70% 宽），自上界起向上走：
- 紧贴上界 `NEAR` 行内有墨才算「窗口切在字里／字紧挨着」，否则不动（上面是空白或隔开的东西）；
- 一路向上，墨占比 ≥ `BAND_FRAC` 的行是版框横带，停（不含）；空行连续超 `GAP`（60，约半个字距）行停；至多 `max_px`；
- 上界移到最远一行墨再上 `PAD` 行（不越版框带、不越页顶）。
只对抬头列（`win.raised`）动，上提不收。
"""
from __future__ import annotations

import numpy as np

from .warp import warp_column

#: 上提判据一改就加一：只让开了 `head_extend` 的书判过期（模块不进 code_deps，同 end_absorb 的 END_ABSORB_REV）。
HEAD_EXTEND_REV = 1
NEAR = 12
GAP = 60
BAND_FRAC = 0.6
PAD = 8
X_MARGIN = 0.15


def head_extension(gray: np.ndarray, win, max_px: float, ink_threshold: int = 128, det: bool = True,
                   ruled: bool = False) -> float:
    """抬头列窗口上界该再上提多少（页图 px，≥0）。"""
    ext = int(min(max_px, win.top_y))
    if ext <= NEAR:
        return 0.0
    strip = warp_column(gray, win.left, win.right, win.top_y - ext, win.top_y + 1, det=det, ruled=ruled)
    h, w = strip.shape[:2]
    if h < 10 or w < 20:
        return 0.0
    xa, xb = int(X_MARGIN * w), int((1 - X_MARGIN) * w)
    cov = (strip[:, xa:xb] < ink_threshold).mean(axis=1)          # 每行墨占比，行 0＝最上
    base = h - 1                                                   # 紧贴原上界的那一行
    if not (cov[max(0, base - NEAR):base + 1] > 0.01).any():
        return 0.0
    far, gap = None, 0
    for r in range(base, -1, -1):
        if cov[r] >= BAND_FRAC:
            break
        if cov[r] > 0.01:
            far, gap = r, 0
        else:
            gap += 1
            if gap > GAP:
                break
    if far is None or far >= base - 1:
        return 0.0
    far = max(0, far - PAD)
    # 走到最顶还有墨：上面还有东西（版框、页边），不确定就不全上提到顶，留在 ext 内
    return float(max(0, base - far))
