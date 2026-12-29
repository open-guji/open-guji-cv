"""末格框住的只是下版框线、整列其余格全满、整理本却说末格有字：这列一定少分了一格（`row_segment` 主切法之后用）。

三史 103 册现行结果里这样的列 66 条，逐列看图全错（2026-12-29，SCADA 字块格高离群／对位串错的共因之一）：
约 23 列整列格网下滑一格，列首字落在第 1 格上沿之外，正文直接缺一个字（後漢書 23:135:7「風俗皆選…」少「風」）；
其余是两个字并在一格（三國志 05:42:6「夔聞」）。格数对、末格又会记空，坏格／劈字／格高这几项打分都看不出来。

做法：格数不变，不要末尾那条框线，正文首墨到末字墨底之间重排 N 格（变距 DP，同 `seg.varpitch`）。
不进 `row_segment.code_deps`：改这里只该让 `TAIL_FRAME_REV` 走参数判过期。
"""
from __future__ import annotations

import numpy as np

from . import end_absorb as ea
from . import varpitch as vp

TAIL_FRAME_REV = 1

#: 列旗：重排过；认出少一格但没排出更好的（列闸据此报）
FLAG = "tail_frame_regrid"
FLAG_LEFT = "tail_frame_left"

#: 首字丢在第 1 格上沿之外：那段墨至少这么多格高（低于它是污点、版框残线）
HEAD_MIN = 0.3
#: 往上最多看这么多格高
HEAD_REACH = 1.35
#: 一行墨宽占内容窗到这个数是版框横线（字的长横可到 0.9）
RULE_FRAC = 0.95
#: 重排后平均格高与页格高之比的合理范围
PITCH_RANGE = (0.82, 1.15)


def eligible(cells, tail_idx: int, occ, n_body: int) -> bool:
    """末格（按 y 排的最后一格）是框线格、其余格都有字、没有抬头格，且格位表说末格该有字。"""
    cs = sorted(cells, key=lambda c: float(c.y0))
    if len(cs) < vp.MIN_CELLS or tail_idx != len(cs) - 1 or not occ or n_body not in occ:
        return False
    if any(c.kind == "blank" or c.raised for c in cs[:-1]) or cs[-1].raised:
        return False
    return len({c.slot for c in cs}) == n_body and set(range(1, n_body + 1)) <= set(occ)


def _glyph_top(prof: np.ndarray, y0: float, period: float) -> int:
    """第 1 格上沿之外还有没有一个字：有就返回它的墨顶，没有返回第 1 格里的墨顶。"""
    ink = (prof > vp.HEAD_TAIL_INK_LO)
    lo = max(0, int(round(y0 - HEAD_REACH * period)))
    y0i = max(0, int(round(y0)))
    ys = np.flatnonzero(ink[lo:y0i]) + lo
    # 版框横线（连同它贴着的几行）以下才是字
    bars = np.flatnonzero(prof[lo:y0i] >= RULE_FRAC) + lo
    if len(bars):
        ys = ys[ys > bars[-1] + ea.PAD]
    if len(ys):
        runs = np.split(ys, np.flatnonzero(np.diff(ys) > ea.GAP) + 1)
        # 上缘零星细墨（内框虚线残段）剥掉：从上往下，矮于 0.08 格高且与下一段隔开的不算
        while len(runs) > 1 and len(runs[0]) < 0.08 * period and runs[1][0] - runs[0][-1] > 0.08 * period:
            runs = runs[1:]
        top, bot = int(runs[0][0]), int(runs[-1][-1])
        if bot - top + 1 >= HEAD_MIN * period:
            return top
    inside = np.flatnonzero(ink[y0i:y0i + int(0.6 * period)])
    return y0i + int(inside[0]) if len(inside) else y0i


def propose(img: np.ndarray, cells, period: float, content_x=None) -> list[float] | None:
    """重排后的 N+1 条格界；重排不出、或平均格高离谱返回 None。"""
    cs = sorted(cells, key=lambda c: float(c.y0))
    n = len({c.slot for c in cs})
    ink = ea.ink_mask(img if img.ndim == 2 else img.mean(axis=2))
    xa, xb = vp._content_window(ink.shape[1], content_x)
    body = ink[:, xa:xb]
    prof, cost = vp.boundary_cost_profile(body, period)
    top = _glyph_top(prof, cs[0].y0, period)
    last = [c for c in cs if c.kind != "blank" and c is not cs[-1]][-1]
    a, b = int(last.y0), int(round(last.y1))
    ys = np.flatnonzero((prof[a:b] > vp.HEAD_TAIL_INK_LO) & (prof[a:b] < RULE_FRAC)) + a
    if not len(ys):
        return None
    y_top, y_bot = max(0, top - ea.PAD), min(len(prof), int(ys[-1]) + ea.PAD + 1)
    hm = (y_bot - y_top) / n
    if not PITCH_RANGE[0] * period <= hm <= PITCH_RANGE[1] * period:
        return None
    return vp.solve_varpitch_dp(prof, cost, y_top, y_bot, n, hm)
