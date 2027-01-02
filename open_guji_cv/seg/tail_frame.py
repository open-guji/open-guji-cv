"""末格框住的只是下版框线、整列其余格全满、整理本却说末格有字：这列一定少分了一格（`row_segment` 主切法之后用）。

三史 103 册现行结果里这样的列 66 条，逐列看图全错（2026-12-29，SCADA 字块格高离群／对位串错的共因之一）：
约 23 列整列格网下滑一格，列首字落在第 1 格上沿之外，正文直接缺一个字（後漢書 23:135:7「風俗皆選…」少「風」）；
其余是两个字并在一格（三國志 05:42:6「夔聞」）。格数对、末格又会记空，坏格／劈字／格高这几项打分都看不出来。

做法：格数不变，不要末尾那条框线，正文首墨到末字墨底之间重排 N 格（变距 DP，同 `seg.varpitch`）。
不进 `row_segment.code_deps`：改判据升 `seg.arbiter.ARBITER_REV`，各书从 `row_segment` 起过期。
"""
from __future__ import annotations

import numpy as np

from . import end_absorb as ea
from . import varpitch as vp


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

#: `bar_only`：连着这么多行墨宽占到这个数算粗条；粗条上方这么多格高以内是那道细虚线；再往上墨宽低过这个数当霉点
BAR_ROWS, BAR_FULL, BAR_LINE_GAP, BAR_SPECK = 3, 0.9, 0.28, 0.03


def bar_only(gray: np.ndarray, span, content_x, period: float, ink_threshold: int = 128) -> bool:
    """末格 `span` 里只有「细虚线＋粗条」两道版框：往下找到第一条满宽的粗条，条上沿 `BAR_LINE_GAP` 格高以内容得下那道虚线，
    再往上到格顶一点墨都没有。细线断成虚线时每行墨宽只有三五成，`seg/profile.frame_only_edge_cells` 当它是字
    （三國志 05:196:5、11:69:7，三史 6 万列里约 10 列，看图全是少分一格）。末字是「一」的不会中：它离粗条远。"""
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, gray.shape[1])
    pad = max(2, int(0.07 * period))
    y0 = max(0, int(span[0]) + 3)
    row = (gray[y0:int(span[1] + 0.5 * period), max(0, x0 + pad):x1 - pad] < ink_threshold)
    if row.shape[0] < BAR_ROWS or row.shape[1] < 10:
        return False
    row = row.mean(axis=1)
    full = np.convolve(row >= BAR_FULL, np.ones(BAR_ROWS, int), "valid") == BAR_ROWS
    if not full.any():
        return False
    up = int(np.argmax(full) - BAR_LINE_GAP * period)
    return not (row[:max(up, 0)] > BAR_SPECK).any()


def eligible(cells, tail_idx: int, occ, n_body: int) -> bool:
    """末格（按 y 排的最后一格）是框线格、其余格都有字、正文格号 1…N 齐全，且格位表说恰是 1…N 都有字（没有抬头）。
    不看 `raised`：上版框认低了的页，首格只因高过框就带这个记号（後漢書 23:135）；表说没抬头却切出抬头格（格号 < 1）的也算，
    那是同一毛病的另一面（三國志 01:57:3：字数齐而格号整列差一）。"""
    cs = sorted(cells, key=lambda c: float(c.y0))
    if n_body < vp.MIN_CELLS or tail_idx != len(cs) - 1 or not occ:
        return False
    want = set(range(1, n_body + 1))
    slots = {int(c.slot) for c in cs}
    return (all(c.kind != "blank" for c in cs[:-1]) and int(cs[-1].slot) == n_body
            and {s for s in slots if s >= 1} == want and len(slots) <= n_body + 2 and set(occ) == want)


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


def propose(img: np.ndarray, cells, period: float, content_x=None, bottom: float | None = None) -> list[float] | None:
    """`bottom`：末字墨不会低过这一行。首排的末格仍只框住版框线（末字格原来就连着上一条框线，三國志 18:119:1）时，拿那一格的上沿再排一次。
    重排后的 N+1 条格界（N＝正文格数，末格格号）；重排不出、或平均格高离谱返回 None。"""
    cs = sorted(cells, key=lambda c: float(c.y0))
    n = int(cs[-1].slot)
    ink = ea.ink_mask(img if img.ndim == 2 else img.mean(axis=2))
    xa, xb = vp._content_window(ink.shape[1], content_x)
    body = ink[:, xa:xb]
    prof, cost = vp.boundary_cost_profile(body, period)
    top = _glyph_top(prof, cs[0].y0, period)
    last = [c for c in cs if int(c.slot) != n][-1]          # 按格号去掉末格：框线两小段会被当成夹注左右两半，同格号有两条
    a, b = int(last.y0), int(round(last.y1 if bottom is None else min(last.y1, bottom)))
    if b <= a:
        return None
    ys = np.flatnonzero((prof[a:b] > vp.HEAD_TAIL_INK_LO) & (prof[a:b] < RULE_FRAC)) + a
    if not len(ys):
        return None
    y_top, y_bot = max(0, top - ea.PAD), min(len(prof), int(ys[-1]) + ea.PAD + 1)
    hm = (y_bot - y_top) / n
    if not PITCH_RANGE[0] * period <= hm <= PITCH_RANGE[1] * period:
        return None
    return vp.solve_varpitch_dp(prof, cost, y_top, y_bot, n, hm)
