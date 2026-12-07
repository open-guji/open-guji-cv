"""字头大字并格：字典类刻本里「占 2 个小字行×整列宽」的大字（字头、圈注的「增」、笔画数圈字）被等距小字格网劈成上下两半，
把相邻两格并回一个格。

起因（2026-12-07，KX 康熙字典，GM1）：殿本康熙字典每大列注文是双行小字各 24 字，字头大字占 2 小字行×整列宽。按小字
`chars_per_line` 24、`period_prior` 92 切后注文每格一字切得准，但字头大字落在连续两个整宽 `char` 格里，各得半个字。

判据只看图（原语，不认识任何一套书）：给一串候选格（整宽 char 格，自上而下），在**连续相邻**的格里挑「两格并起来是一个大字」的配对：
并起来的墨外接框的宽 ≥ `min_w_frac`×窗宽（大字占满整列宽）、高宽比在 `aspect` 内（大字近似方的）、总高 ≤ `max_rows`×period，
且两格都有墨、墨外接框跨过中间那条格线。连续整宽格的一段里用动态规划配对：先让配对数最多，再取高宽比最接近 1 的。

只加不改：纯函数、不读任何全局状态。
"""

from __future__ import annotations

import math

import numpy as np

#: 判据（`pair_ok`、`find_pairs` 的配法）一改就升这个号：开了 `row_segment.big_head` 的书进参数指纹、判过期，没开的书不受影响。
BIG_HEAD_REV = 1


def _bbox(ink: np.ndarray) -> tuple[int, int, int, int] | None:
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())


def pair_ok(ink: np.ndarray, y_top: int, y_mid: int, y_bot: int, x_lo: int, x_hi: int, period: float,
            *, min_w_frac: float = 0.6, aspect: tuple[float, float] = (0.6, 1.5), max_rows: float = 2.5,
            min_ink: int = 60) -> float | None:
    """格 [y_top,y_mid) 与 [y_mid,y_bot) 并起来是不是一个大字。是就返回 |ln 高宽比|（越小越像方字），否则 None。

    `ink`：整列二值墨（True＝墨，列图坐标）；窗 [x_lo,x_hi)。
    """
    if y_bot - y_top > max_rows * period:
        return None
    up = ink[y_top:y_mid, x_lo:x_hi]
    dn = ink[y_mid:y_bot, x_lo:x_hi]
    if int(up.sum()) < min_ink or int(dn.sum()) < min_ink:
        return None
    bb = _bbox(ink[y_top:y_bot, x_lo:x_hi])
    if bb is None:
        return None
    x0, x1, y0, y1 = bb
    w, h = x1 - x0 + 1, y1 - y0 + 1
    if w < min_w_frac * (x_hi - x_lo):
        return None
    ar = h / w
    if not aspect[0] <= ar <= aspect[1]:
        return None
    # 墨外接框要跨过中间的格线（上下半都伸过去至少 0.15 格高）
    if y_top + y0 > y_mid - 0.15 * period or y_top + y1 < y_mid + 0.15 * period:
        return None
    return abs(math.log(ar))


def find_pairs(ink: np.ndarray, spans: list[tuple[float, float]], x_lo: int, x_hi: int, period: float, **kw) -> list[tuple[int, int]]:
    """`spans`＝候选格的 (y0, y1)，自上而下、只含整宽 char 格；返回并格配对（下标 i, i+1），互不重叠。

    不连着的格（上一格的下沿与下一格的上沿差 > 3px）不配对。
    """
    n = len(spans)
    ok: dict[int, float] = {}
    for i in range(n - 1):
        (a0, a1), (b0, b1) = spans[i], spans[i + 1]
        if abs(a1 - b0) > 3:
            continue
        c = pair_ok(ink, int(round(a0)), int(round((a1 + b0) / 2)), int(round(b1)), x_lo, x_hi, period, **kw)
        if c is not None:
            ok[i] = c
    # best[i] = 前 i 个格里（count, -cost）最大的配法
    best: list[tuple[int, float]] = [(0, 0.0)] * (n + 1)
    take: list[bool] = [False] * (n + 1)
    for i in range(1, n + 1):
        best[i] = best[i - 1]
        if i >= 2 and (i - 2) in ok:
            cand = (best[i - 2][0] + 1, best[i - 2][1] - ok[i - 2])
            if cand > best[i]:
                best[i], take[i] = cand, True
    pairs: list[tuple[int, int]] = []
    i = n
    while i > 0:
        if take[i]:
            pairs.append((i - 2, i - 1))
            i -= 2
        else:
            i -= 1
    return pairs[::-1]
