"""2a 列窗左右外扩（CV2 2026-12-03，CV0 派；殿本雙行小注右行字被列窗右沿切半，见 `column_warp.edge_expand`）。

列窗是第一步给的左右两条竖线之间的带。雙行小注（夹注）右行的字、列里个别宽字，笔画会越过竖线、落在窗外，
窗内那半个字被 2d 当成整个字——字框右沿贴着窗沿、字的另一半留在框外（殿本 09:37:3:20a 等，出口闸 `cell_side_clip`）。
这里在 2a 之前量一遍：把窗各向外放宽 `ext` 再拉直一次，找「跨着窗沿的墨块」，窗沿外多出来的那截就是该外扩的量。
窗只外扩、不收；每侧至多外扩半页宽的 `max_frac`（缺省 0.03）。
"""
from __future__ import annotations

import dataclasses

import cv2
import numpy as np

from .frame_types import VLine
from .warp import warp_column


def shift_vline(v: VLine, dx: float) -> VLine:
    """竖线整体平移 dx（新坐标系，右上角原点，x 向左增）。折线各段斜率不变。"""
    return dataclasses.replace(v, x_at_top=v.x_at_top + dx)


def edge_overhang(gray: np.ndarray, win, ink_threshold: int = 128, max_px: float = 27.0,
                  min_area_frac: float = 0.0005, det: bool = True, ruled: bool = False,
                  min_in_ratio: float = 0.65, max_h_frac: float = 0.12, max_w_frac: float = 0.6,
                  min_w_frac: float = 0.02, bar_flat: float = 0.0) -> tuple[float, float]:
    """`(左外扩, 右外扩)`（原图 px，≥0）。`win.left`/`win.right` 是 `ColumnWindow` 的两条竖线（左线 x 较大）。

    判据：窗放宽 `max_px` 后拉直，二值，连通块（8 邻接）。块要**越过窗沿**，且**大头在窗内**（窗内面积占块面积 ≥ `min_in_ratio`、
    窗内面积 ≥ `min_area_frac`×窗面积——大头在窗外的是邻列的字探进来，不是本列的字探出去）；窄的（宽 < `min_w_frac`×半页宽，点线界行碎段）、
    太高的（> `max_h_frac`×列高，竖线）、太宽的（≥ `max_w_frac`×窗宽，版框横条）不算；一路连到放宽图边上的不算。
    `bar_flat`>0 时「太宽」还要扁才算横条（高 ≤ `bar_flat`×宽）：字加上越窗的左撇／右捺能宽到窗宽的 0.8（脉经 4:16:1「麻」，CV2 12-21 MJ 报），
    方正的块不是版框横条（框条宽高比 ≥ 9），但碰到放宽图左右边的仍当横条跳过（连着版框／邻列／纸边墨，脉经 2:20:1 右缘污迹）；缺省 0＝只看宽（旧行为）。
    外扩量＝这类块越过窗沿的最远处。
    """
    ext = float(max_px)
    left = shift_vline(win.left, +ext)
    right = shift_vline(win.right, -ext)
    wide = warp_column(gray, left, right, win.top_y, win.bottom_y, det=det, ruled=ruled)
    h, w = wide.shape[:2]
    inner = warp_column(gray, win.left, win.right, win.top_y, win.bottom_y, det=det, ruled=ruled)
    w0 = inner.shape[1]
    pad = (w - w0) / 2.0
    if pad < 1 or w0 < 8:
        return 0.0, 0.0
    ink = (wide < ink_threshold).astype(np.uint8)
    half_w = gray.shape[1] / 2.0
    for a, b in _rule_runs(ink, pad, w - pad, half_w):
        # 贴着窗沿的界行（含点线）先抹掉，免得字笔连着它成了一整条高块；只留「界行两侧同一行都有墨」的行（字笔跨过界行）
        keep = ink[:, a - 1] & ink[:, min(w - 1, b)] if a >= 1 else np.zeros(h, np.uint8)
        saved = ink[:, a:b].copy()
        ink[:, a:b] = 0
        ink[keep.astype(bool), a:b] = saved[keep.astype(bool)]
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    xl, xr = pad, w - pad                     # 窗沿在放宽图里的位置
    out = [0.0, 0.0]
    area_min = min_area_frac * w0 * h
    w_min = min_w_frac * half_w
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if bh > max_h_frac * h or (bw >= max_w_frac * w0 and (bar_flat <= 0 or bh <= bar_flat * bw or x <= 0 or x + bw >= w)) or bw < w_min or area < area_min:
            continue                                  # 竖线／版框横条／界行碎段／碎点
        # 右沿
        if x < xr < x + bw:
            ia = _inside_area(lab, i, y, bh, x, int(xr))
            if ia / area >= min_in_ratio and ia >= area_min:
                if x + bw - xr < ext - 1:               # 一路连到放宽图边上的是邻列／界行，不算
                    out[1] = max(out[1], (x + bw - xr))
        if x < xl < x + bw:
            ia = _inside_area(lab, i, y, bh, int(xl), x + bw)
            if ia / area >= min_in_ratio and ia >= area_min:
                if xl - x < ext - 1:
                    out[0] = max(out[0], (xl - x))
    return float(out[0] * 1.0), float(out[1] * 1.0)


#: 界行判据（都按半页宽的比例）：窗沿两侧这么近的地方，竖向墨占比 ≥ `RULE_INK` 的窄带（宽不超过 `RULE_W`），两侧各隔 `RULE_SIDE` 处墨占比
#: 不到峰值一半——孤立的细长峰是界行（点线界行峰只有 0.25–0.4），字笔堆出来的峰两侧不会这么空。
RULE_NEAR = 0.016
RULE_W = 0.012
RULE_SIDE = 0.004
RULE_INK = 0.2


def _rule_runs(ink: np.ndarray, xl: float, xr: float, half_w: float) -> list[tuple[int, int]]:
    """窗沿（放宽图里 `xl`、`xr`）附近的界行列段 `[a, b)`。"""
    h, w = ink.shape
    prof = ink[int(0.05 * h):int(0.95 * h)].mean(axis=0)
    near, maxw, side = RULE_NEAR * half_w, max(2, RULE_W * half_w), max(2, int(round(RULE_SIDE * half_w)))
    out: list[tuple[int, int]] = []
    for edge in (xl, xr):
        x = int(max(0, edge - near))
        stop = int(min(w, edge + near))
        while x < stop:
            if prof[x] < RULE_INK:
                x += 1
                continue
            y = x
            while y < w and prof[y] >= RULE_INK:
                y += 1
            peak = float(prof[x:y].max())
            lo, hi = max(0, x - side), min(w - 1, y - 1 + side)
            if (y - x) <= maxw and prof[lo] < 0.5 * peak and prof[hi] < 0.5 * peak:
                out.append((max(0, x - 1), min(w, y + 1)))
            x = y
    return out


def _inside_area(lab: np.ndarray, i: int, y: int, bh: int, xa: int, xb: int) -> int:
    return int((lab[y:y + bh, xa:xb] == i).sum())


#: 外扩量太小（半页宽的这个比例以下，约 3px）不动窗：窗沿本来就压着墨边的列太多，不值得改几何。
MIN_GAIN_FRAC = 0.003
#: 外扩时在量到的越界量之外多留的余量（半页宽比例，约 2px）。
MARGIN_FRAC = 0.002


def _hits_rect(win, rect) -> bool:
    """窗（规范空间，右上原点）与矩形 `[x0, y0, x1, y1]` 是否相交（x 取窗上中下三处的范围并集）。"""
    rx0, rx1 = min(rect[0], rect[2]), max(rect[0], rect[2])
    ry0, ry1 = min(rect[1], rect[3]), max(rect[1], rect[3])
    if win.bottom_y < ry0 or win.top_y > ry1:
        return False
    ys = (win.top_y, (win.top_y + win.bottom_y) / 2.0, win.bottom_y)
    lo = min(win.right.x_at(y) for y in ys)
    hi = max(win.left.x_at(y) for y in ys)
    return not (hi < rx0 or lo > rx1)


def expand_windows(gray: np.ndarray, wins, max_frac: float, ink_threshold: int = 128,
                   det: bool = True, ruled: bool = False, avoid=(), min_gain_frac: float | None = None,
                   bar_flat: float = 0.0) -> int:
    """就地外扩一页各列的窗（`ColumnWindow.left/right`），返回动了几列。`max_frac`＝每侧至多外扩半页宽的几分之几。
    `avoid`＝不动的矩形（印章外框，规范空间）：与它相交的列不外扩——印章的墨是一大片，不是字探出来的。"""
    half_w = gray.shape[1] / 2.0
    cap = max_frac * half_w
    if cap < 2:
        return 0
    min_gain = (MIN_GAIN_FRAC if min_gain_frac is None else min_gain_frac) * half_w
    moved = 0
    for win in wins:
        if any(_hits_rect(win, r) for r in avoid):
            continue
        dl, dr = edge_overhang(gray, win, ink_threshold, max_px=cap, det=det, ruled=ruled, bar_flat=bar_flat)
        gl = dl + MARGIN_FRAC * half_w if dl >= min_gain else 0.0
        gr = dr + MARGIN_FRAC * half_w if dr >= min_gain else 0.0
        gl, gr = min(gl, cap), min(gr, cap)
        if gl or gr:
            win.left = shift_vline(win.left, +gl)
            win.right = shift_vline(win.right, -gr)
            moved += 1
    return moved
