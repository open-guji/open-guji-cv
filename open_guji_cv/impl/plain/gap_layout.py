# -*- coding: utf-8 -*-
"""无框无界行抄本的版面探测（版式 `plain`，Step `gap_detect`）：一页图 → 正文框、页码框、列缝。

刻本链找**墨线**（版框、界行），现代排印找**墨柱**（投影墨段＝列）；抄本两样都靠不住：没有框线界行，
列与列之间常有插入、涂改、旁改的小字压在缝上，墨柱会被连起来。这里找的是**空白**，并用「一页列数、
列距大致固定」的版式先验（2026-12-14 用户定的做法，HLM 己卯本复原本 78 页逐页确认过）：

1. **去噪**：连通域墨点少于 `speck_px`（× 缩放²）的扔掉。
2. **页码**：竖向并字（膨胀核 高 0.45u × 宽 0.16u，u＝估计列距）后，宽 ≤ `pageno_max_w`·u、高 ≤
   `pageno_max_h`·u、中心在页面下部（y > `pageno_min_y`·H）的一团；多个时取离左右页边最近的。
   页码记成 `line_index` 的 `margin` 行，不进正文。
3. **正文框**：同一膨胀图里高 > `tall_frac`·u 的团（一列列正文）的外框；零星墨点、页码不算。
   一团也没有＝空白页（只有页码），不出列。
4. **列缝（等距初拟）**：正文框内列投影，扫列距 p（`pitch_lo`–`pitch_hi` × u 或按 `expected_cols` 推）
   与相位，从框右边往左排缝，使缝位墨均值最小。
5. **列缝（三段细调）**：每条缝把正文框高三等分，每段在 ±`refine_frac`·u 内挪到该段投影最低处
   （并列最低时取离原位最近的）→ 一条三段折线（`VLine` 三段格式，`vline_segments=3`）。
6. 两缝之间墨量 < `min_col_ink`·p² 的列位记 `empty`（回末短页左侧空列），有墨的记 `body`。

只看图，不认识任何一本书；分辨率靠 u（页宽 × `unit_frac`）缩放，A 版 827px 宽时 u＝55，各缺省值在这个分辨率上与书仓第一、二步脚本逐像素一致。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ...seg.frame_types import BorderDetectionResult, HLine, VLine


@dataclass
class GapParams:
    ink_threshold: int = 128
    unit_frac: float = 55 / 827        # 估计列距 u ＝ 页宽 × unit_frac（只用来缩放各阈值；己卯本 A 版 827 宽 → u＝55）
    speck_px: int = 12                 # 去噪：连通域墨点数下限（按 (u/55)² 缩放）
    edge_px: float = 0.27              # 扫描边缘各裁去 × u（黑边、裁切线）
    pageno_max_w: float = 0.58
    pageno_max_h: float = 1.45
    pageno_min_y: float = 0.73
    pageno_min_ink: float = 0.02       # 页码一团墨点数下限 × u²
    tall_frac: float = 1.45
    pitch_lo: float = 48 / 55            # 列距扫描范围 × u（给了 expected_cols 时改按正文框宽推 ±12%）
    pitch_hi: float = 64 / 55
    pitch_step: float = 0.25
    edge_slack: float = 30 / 55          # 正文框左右各放宽 × u 再排缝
    refine_frac: float = 13 / 55       # 分段细调半宽 × u
    segments: int = 3                  # 细调分段数（3＝VLine 三段折线）
    min_col_ink: float = 0.1           # 列位墨点数 < × p² 记 empty
    pad_frac: float = 0.3              # 上下框在正文框外的余量 × 列距


@dataclass
class GapLayout:
    width: int
    height: int
    unit: float
    blank: bool
    body: tuple[int, int, int, int] | None          # 正文框 (x0, y0, x1, y1)，左上原点
    pageno: tuple[int, int, int, int] | None        # 页码框 (x0, y0, x1, y1)
    others: list[tuple[int, int, int, int]] = field(default_factory=list)   # 框外其余候选团
    pitch: float | None = None
    gap_ink: float | None = None                    # 等距初拟时缝位墨均值（越小越干净）
    band_y: list[float] = field(default_factory=list)
    gaps: list[list[float]] = field(default_factory=list)   # 右→左每条缝在各段中线 y 的 x（左上原点）
    col_kinds: list[str] = field(default_factory=list)      # 两缝之间的列位：body | empty，右→左
    col_ink: list[int] = field(default_factory=list)


def _clean(a: np.ndarray, speck: int, edge: int) -> np.ndarray:
    n, lab, st, _ = cv2.connectedComponentsWithStats(a.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, 4] >= speck
    a = keep[lab]
    if edge > 0:
        a[:edge] = 0; a[-edge:] = 0; a[:, :edge] = 0; a[:, -edge:] = 0
    return a


def detect_gaps(gray: np.ndarray, *, expected_cols: int | None = None, p: GapParams | None = None) -> GapLayout:
    p = p or GapParams()
    H, W = gray.shape[:2]
    u = W * p.unit_frac
    s = u / 55.0
    a0 = gray < p.ink_threshold
    if a0.mean() > 0.5:                                  # 整页墨（反色、黑填充）：当空白页
        return GapLayout(W, H, u, True, None, None)
    a = _clean(a0, max(2, int(round(p.speck_px * s * s))), int(round(p.edge_px * u)))
    kh, kw = max(3, int(round(0.45 * u))) | 1, max(3, int(round(0.16 * u))) | 1
    m = cv2.dilate(a.astype(np.uint8), np.ones((kh, kw), np.uint8))
    n2, l2, s2, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    ph, pw = kh // 2, kw // 2
    cands = []
    for k in range(1, n2):
        x, y, w, h, _ = (int(v) for v in s2[k])
        if w <= p.pageno_max_w * u and h <= p.pageno_max_h * u and y + h / 2 > p.pageno_min_y * H:
            ink = int(a[y:y + h, x:x + w][l2[y:y + h, x:x + w] == k].sum())
            if ink >= p.pageno_min_ink * u * u:
                cands.append((min(x, W - x - w), k, (x + pw, y + ph, x + w - pw, y + h - ph)))
    cands.sort()
    pageno = cands[0][2] if cands else None
    pk = cands[0][1] if cands else -1
    others = [c[2] for c in cands[1:]]
    tall = [k for k in range(1, n2) if s2[k][3] > p.tall_frac * u and k != pk]
    if not tall:
        return GapLayout(W, H, u, True, None, pageno, others)
    x0 = min(int(s2[k][0]) for k in tall) + pw; y0 = min(int(s2[k][1]) for k in tall) + ph
    x1 = max(int(s2[k][0] + s2[k][2]) for k in tall) - pw; y1 = max(int(s2[k][1] + s2[k][3]) for k in tall) - ph
    lay = GapLayout(W, H, u, False, (x0, y0, x1, y1), pageno, others)

    # 4. 等距初拟。列投影用**未去噪**的墨：小于 speck 的墨点可能是字的点画，缝不该从它上面过
    a = a0
    prof = a[y0:y1].sum(0).astype(float)
    sm = np.convolve(prof, np.ones(3) / 3, "same")
    lo, hi = x0 - p.edge_slack * u, x1 + p.edge_slack * u
    if expected_cols:
        base = (x1 - x0) / expected_cols
        prange = np.arange(base * 0.88, base * 1.12 + 1e-9, p.pitch_step * s)
    else:
        prange = np.arange(round(p.pitch_lo * u, 6), p.pitch_hi * u + 1e-6, p.pitch_step * s)
    best = None
    for pit in prange:
        for ph0 in np.arange(0, pit, 0.5 * s):
            g = np.arange(hi + ph0, lo - pit, -pit)
            g = g[(g >= lo - 2) & (g <= hi + 2)]
            if len(g) < 3:
                continue
            gi = np.clip(np.round(g).astype(int), 0, W - 1)
            sc = float(sm[gi].mean())
            if best is None or sc < best[0] - 1e-9:
                best = (sc, float(pit), g)
    sc, pit, g0 = best
    lay.pitch, lay.gap_ink = pit, sc

    # 5. 分段细调
    nb = max(1, p.segments)
    bands = [(y0 + (y1 - y0) * k // nb, y0 + (y1 - y0) * (k + 1) // nb) for k in range(nb)]
    bprof = [np.convolve(a[b0:b1].sum(0).astype(float), np.ones(5) / 5, "same") for b0, b1 in bands]
    R = p.refine_frac * u
    gaps = []
    for gx in g0:
        pts = []
        for pr in bprof:
            l_, h_ = int(max(0, gx - R)), int(min(W - 1, gx + R))
            seg = pr[l_:h_ + 1]
            cand = np.where(seg <= seg.min() + 0.5)[0]
            pts.append(float(l_ + cand[np.argmin(np.abs(l_ + cand - gx))]))
        gaps.append(pts)
    lay.band_y = [(b0 + b1) / 2.0 for b0, b1 in bands]
    lay.gaps = gaps

    # 6. 列位
    for r, l in zip(gaps[:-1], gaps[1:]):
        ink = 0
        for yy in range(y0, y1, max(1, int(round(4 * s)))):
            xl, xr = int(np.interp(yy, lay.band_y, l)), int(np.interp(yy, lay.band_y, r))
            ink += int(a[yy, xl:xr].sum())
        ink *= max(1, int(round(4 * s)))
        lay.col_ink.append(ink)
        lay.col_kinds.append("body" if ink >= p.min_col_ink * pit * pit else "empty")
    # 去掉两头的空列位（缝排到了正文框外）
    while lay.col_kinds and lay.col_kinds[0] == "empty":
        lay.col_kinds.pop(0); lay.col_ink.pop(0); lay.gaps.pop(0)
    while lay.col_kinds and lay.col_kinds[-1] == "empty":
        lay.col_kinds.pop(); lay.col_ink.pop(); lay.gaps.pop()
    return lay


def _vline(pts: list[float], ys: list[float], W: int) -> VLine:
    """左上原点的折线点 (ys[i], pts[i]) → 右上原点的 VLine。一段＝直线；两点以上＝三段格式
    （折点取第 2、末个中线；首末段按相邻两点外推）。"""
    xt = [float((W - 1) - x) for x in pts]
    if len(ys) < 2:
        return VLine(x_at_top=xt[0], slope=0.0)
    if len(ys) == 2:
        k = (xt[1] - xt[0]) / (ys[1] - ys[0])
        return VLine(x_at_top=xt[0] - k * ys[0], slope=k)
    k1 = (xt[1] - xt[0]) / (ys[1] - ys[0])
    k2 = (xt[-1] - xt[1]) / (ys[-1] - ys[1]) if len(ys) == 3 else (xt[2] - xt[1]) / (ys[2] - ys[1])
    k3 = (xt[-1] - xt[-2]) / (ys[-1] - ys[-2])
    if len(ys) == 3:
        return VLine(x_at_top=xt[0] - k1 * ys[0], slope=k1, k2=k2, k3=k2, y1=float(ys[1]), y2=float(ys[2]))
    return VLine(x_at_top=xt[0] - k1 * ys[0], slope=k1, k2=k2, k3=k3, y1=float(ys[1]), y2=float(ys[-2]))


def layout_to_borders(lay: GapLayout, *, pad_frac: float = 0.3) -> BorderDetectionResult | None:
    """列缝 → 刻本链同款 `BorderDetectionResult`（右上原点）。空白页返回 None。"""
    if lay.blank or not lay.gaps:
        return None
    W, H = lay.width, lay.height
    vs = [_vline(g, lay.band_y, W) for g in lay.gaps]
    straight = [VLine(x_at_top=float((W - 1) - float(np.mean(g))), slope=0.0) for g in lay.gaps]
    x0, y0, x1, y1 = lay.body
    pad = pad_frac * (lay.pitch or lay.unit)
    return BorderDetectionResult(
        width=W, height=H,
        top=HLine(y_at_right=float(max(0.0, y0 - pad)), slope=0.0, kind="top"),
        bottom=HLine(y_at_right=float(min(H - 1.0, y1 + pad)), slope=0.0, kind="bottom"),
        verticals=vs, head_raise=[], vline_segments=3 if len(lay.band_y) >= 3 else 1,
        verticals_straight=straight)
