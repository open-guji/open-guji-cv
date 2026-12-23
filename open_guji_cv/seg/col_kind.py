# -*- coding: utf-8 -*-
"""列类型的切字侧兜底：第一步没判出类型（`line_index.kind` 全是 `body`）时，第二步自己认两种不是正文的列位。

接口见 `doc/参考/跨板块接口.md` 第六节：`col_kind` 第一步出；没判出时第二步兜底写，并记 `col_kind_src: cut`。

## 只认两种，都要两条独立证据

2026-12-01 汉书册 1 归因（ai-team `domain/CV/A22/Q12-非正文列-2026-12-01/`）：样本全是第一步列线错，
都伴随页图裁偏，都列宽异常。

- **`banxin`（版心）**：贴边的列（本页第一个或最后一个列位）＋列图里有鱼尾（一块实心黑）＋列宽不像正文列。
  01:53:1、01:61:1 是右版框线定在图边，版心并进第 1 列（1.7 倍宽）；26:10:8 是版心整条落进版框成了末列（0.65 倍宽）。
  三条都要：只看鱼尾，正文列里的墨钉、黑块会中；只看贴边列宽，边列带进版框余白的宽列、本来就窄的小字行会中
  （`cut_gate` 的 `column_width`／`column_narrow` 因此一直只是旗）。
- **`split`（假竖线劈开的半列）**：相邻两个列位都窄（各不到中位的 `SPLIT_EACH_MAX`）、合起来正好一列宽。
  01:52:5/6、01:54:1/2 是页图裁掉一列，第一步为凑版式列数在一列中间插了一条假竖线。
  单独一列窄不认（殿本「X卷採進本」这类小字行本来就窄，读得对）。

别的宽度异常（不贴边的两倍宽列＝两列并一列）不在这里判，`cut_gate.double_width_ratio` 已管。

## 不做的

独立的页码列没有样本：汉书、史記、殿本六册 1151 页里，页码都在版心里随版心一起进来，所以没有「页码列按墨团合框」一路。
版心宽度和正文列一样、又没被第一步标类型的，这里认不出（要第一步按位置判）。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: 鱼尾：边长 `FISHTAIL_WIN`×正文列宽的方窗里墨占比 ≥ `FISHTAIL_DENSITY` 就算有一块实心黑。
#: 汉书册 1 第 52–54、61 页 32 列实测（窗 0.2 列宽≈40px）：两条版心列 0.98、1.00，正文列最高 0.83（粗笔交叉处）。
#: 不用「一行里最长连续墨段」：01:53 的鱼尾是网点状的、中间还有一道白缝，逐行最长墨段只有十几像素。
FISHTAIL_WIN = 0.2
FISHTAIL_DENSITY = 0.93
#: 鱼尾不在列两端：离上下版框各留此比例的列高不看（版框条削剩的残段是满宽实心行）。
FISHTAIL_END_MARGIN = 0.04
#: 版心并进正文列：列宽 ≥ 此倍数×中位才算宽得不像正文列（汉书 1.71、1.73；边列带余白的正常宽列 ≤1.35）。
BANXIN_WIDE = 1.5
#: 版心单独成列：列宽 ≤ 此倍数×中位（汉书 26:10:8 0.65）。
BANXIN_NARROW = 0.85
#: 12-16 放宽出来的 0.80–0.85 倍档（旧阈值 0.80）：窄边严路在这档要再比同页正文列中位高 ≥`FISHTAIL_MARGIN_MID`（0.25）才认（全上古文 011:110 列宽 0.846 倍，卷题大字笔画峰 0.99、正文中位 0.80，差 0.19 放过；CV1 12-20）。
BANXIN_NARROW_OLD = 0.80
#: 整宽路（mid）不问宽度≈正文列的列：0.95–1.10 倍中位是正文列的正常宽度（合成页／全上古文密墨本贴边正文列峰也 0.9–1.0，一问鱼尾就误判；CV1 12-21）。三国志03 被格网拉宽的版心 0.90 倍、汉书并进的宽列 ≥1.5 倍不受影响。
MID_BODY_LO, MID_BODY_HI = 0.95, 1.10
#: 假竖线劈列：两个相邻列位各自 ≤ 此倍数，合起来在 `SPLIT_SUM` 以内（汉书 0.48＋0.54、0.36＋0.57）。
SPLIT_EACH_MAX = 0.75
SPLIT_SUM = (0.8, 1.2)


@dataclass
class ColKind:
    col: int
    kind: str          # body | banxin | split
    why: str = ""


#: 鱼尾要**比同页正文列里最浓的一块还浓**这么多（密度差）才算。粗笔画书（朱楓林集册 2：二值粗体，正文列里 0.2 列宽方窗
#: 最浓块就有 0.87–0.99）单看绝对密度会把右缘正文列当版心（p6/28/60 右缘列被兜底判 banxin、整列 0 格，2026-12-09 MBJ 报）；
#: 汉书版心列 0.96/1.00/1.00，同页正文列中位 0.6–0.8（差 ≥0.2），朱楓林集右缘正文列与同页邻列差 ≤0.07。
FISHTAIL_MARGIN = 0.10
#: 鱼尾较淡/较小的**窄**版心（列宽 ≤`BANXIN_NARROW` 倍；新唐书 12:164 列图里峰值 0.79、同页正文列中位 0.55；CV1 12-16）：绝对密度放宽到 ≥0.72，比同页正文列中位高出 ≥0.20（只在有参照、只对窄边列走这路；并进正文的宽列仍走严判据，汉书 12:46 首列 1.5 倍宽、峰 0.87 不是版心）。
#: 新唐书 12 册 185 页新增命中 11 页（贴边窄列 0.33–0.82 倍），汉书 12/13/21/32 共 ~430 页仅新增 13:60（看图确是版心）。
FISHTAIL_DENSITY_LOOSE = 0.72
FISHTAIL_MARGIN_LOOSE = 0.20
#: 版心当末列（列宽 0.85–1.5 倍的贴边「正常宽」列，版心被格网拉成整列；三国志 03:151/197 版心鱼尾峰值 1.0、同页正文列中位 0.6）：
#: 贴边列任何宽度都问一次鱼尾，但正常宽的要 严密度 ≥0.93 **且**比同页正文列中位高 ≥`FISHTAIL_MARGIN_MID`（0.25）才认。
FISHTAIL_MARGIN_MID = 0.25
#: 放宽两路（窄边放宽、整宽）量峰值前先抹掉贯通整列的粗竖条：沿列高墨占比 ≥ 此值的 x（鱼尾块只占列高一小段，粗版框条占满）
FISHTAIL_DEBAR = 0.5


def fishtail_peak(img: np.ndarray, ref_w: float, top: float, bottom: float, ink_threshold: int = 128,
                  debar: float | None = None) -> float:
    """列图里上下版框之间最浓的 `FISHTAIL_WIN`×`FISHTAIL_WIN`（× 正文列宽）方窗的墨占比（0~1）；图太小返回 0。
    `debar`：给了就先把「沿列高墨占比 ≥ debar 的 x 位置」（贯通整列的粗版框竖条）抹白再量，防贴边正文列旁的粗框条被当鱼尾（SGW 007:145:13，CV1 12-20）。"""
    if img is None or img.size == 0 or not ref_w or ref_w <= 0:
        return 0.0
    g = img if img.ndim == 2 else img[..., 0]
    h = g.shape[0]
    y0, y1 = max(0, int(top)), min(h, int(bottom))
    m = int((y1 - y0) * FISHTAIL_END_MARGIN)
    y0, y1 = y0 + m, y1 - m
    if y1 - y0 < 8:
        return 0.0
    win = max(8, int(FISHTAIL_WIN * ref_w))
    ink = (g[y0:y1] < ink_threshold).astype(np.float32)
    if debar is not None and ink.shape[0] > 0:
        ink[:, ink.mean(axis=0) >= debar] = 0.0
    if ink.shape[0] < win or ink.shape[1] < win:
        return 0.0
    ii = np.pad(ink, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    box = ii[win:, win:] - ii[:-win, win:] - ii[win:, :-win] + ii[:-win, :-win]
    return float(box.max() / (win * win))


#: **版心条当列**（CV1 12-23，全上古文 023 p33/35/51/123/125/141/173、001 p175/137，列窗里只有黑口粗条＋版心页码小字，没有正文）：
#: 列图里「贯通整列的粗黑条」占列图宽 ≥ `STRIP_BAR_MIN_W`（列图是窗口裁出的，条常被裁掉一部分，门槛放到 0.1），且抹掉条（及两侧 `STRIP_DILATE` px）后字墨最长连续段（行墨 ≥ `STRIP_MIN_PX` px，
#: 间隙 < 3% 列高并合）< `STRIP_RUN_MAX` 列高。命中的版心条列连续段 0.15–0.51；有条的真正文列（023 p23:1 贴着黑口条）0.99，不中。
#: 条整个落在窗外、窗里只剩页码小字的（023 p167:13、173:13）不认——没有条就分不开「页码小字」与「只有几个字的短正文列」。
STRIP_BAR_FRAC, STRIP_BAR_MIN_W, STRIP_RUN_MAX, STRIP_DILATE, STRIP_MIN_PX = 0.5, 0.1, 0.6, 10, 12


def label_strip(img: np.ndarray, top: float, bottom: float, ink_threshold: int = 128) -> bool:
    """列图是不是「版心条」：有贯通粗黑条、条外只有一小段页码小字（见 `STRIP_*`）。"""
    if img is None or img.size == 0:
        return False
    g = img if img.ndim == 2 else img[..., 0]
    h = g.shape[0]
    y0, y1 = max(0, int(top)), min(h, int(bottom))
    if y1 - y0 < 50:
        return False
    ink = g[y0:y1] < ink_threshold
    colfrac = ink.mean(axis=0)
    bar = colfrac > STRIP_BAR_FRAC
    if bar.mean() < STRIP_BAR_MIN_W:
        return False
    k = np.ones(2 * STRIP_DILATE + 1, dtype=bool)
    bar = np.convolve(bar, k, mode="same")
    rows = ink[:, ~bar].sum(axis=1) >= STRIP_MIN_PX
    gap = max(1, int(0.03 * rows.size))
    # 行墨连续段（间隙 < gap 合并），取最长一段
    best = cur = 0
    miss = 0
    for r in rows:
        if r:
            cur += miss + 1 if cur else 1
            miss = 0
            best = max(best, cur)
        else:
            miss += 1
            if miss >= gap:
                cur, miss = 0, 0
    return best / rows.size < STRIP_RUN_MAX


def has_fishtail_peak(peak: float, others: list[float] | None = None, loose_others: list[float] | None = None) -> bool:
    """`fishtail_peak` 的判定：绝对密度够＋（有参照时）比同页正文列中位高出 `FISHTAIL_MARGIN`；
    另有放宽路（≥`FISHTAIL_DENSITY_LOOSE` 且比同页正文列中位高 ≥`FISHTAIL_MARGIN_LOOSE`，参照只取 `loose_others`，窄边列才传）。"""
    if loose_others and peak >= FISHTAIL_DENSITY_LOOSE and peak - float(np.median(loose_others)) >= FISHTAIL_MARGIN_LOOSE:
        return True
    if peak < FISHTAIL_DENSITY:
        return False
    if others:
        return peak - float(np.median(others)) >= FISHTAIL_MARGIN
    return True


def has_fishtail(img: np.ndarray, ref_w: float, top: float, bottom: float, ink_threshold: int = 128,
                 others: list[float] | None = None) -> bool:
    """列图里有没有鱼尾（上下版框之间的一块实心黑）。`ref_w`＝本页正文列宽中位（px）。
    `others`：同页别的正文列的 `fishtail_peak`；给了，鱼尾还得比它们的中位高出 `FISHTAIL_MARGIN`（相对判据，防粗笔画书误中）。"""
    return has_fishtail_peak(fishtail_peak(img, ref_w, top, bottom, ink_threshold), others)


def _ft(fishtail, col: int, narrow: bool, mid: bool = False, band: bool = False) -> bool:
    if band:
        try:
            return bool(fishtail(col, narrow, mid, True))
        except TypeError:
            pass
    try:
        return bool(fishtail(col, narrow, mid))
    except TypeError:
        try:
            return bool(fishtail(col, narrow))
        except TypeError:                    # 老式只收列号的回调
            return bool(fishtail(col))


def guess_col_kinds(cols: list[int], widths: list[float], fishtail, mid_ok: bool = False, strip=None) -> list[ColKind]:
    """逐列兜底类型。`cols`／`widths`：本页待判的列位（右→左、列号连续的那一串）与其宽度；
    `fishtail(col) -> bool`：这一列的列图里有没有鱼尾（只对贴边且宽度异常的列才会问）。"""
    n = len(cols)
    out = [ColKind(col=c, kind="body") for c in cols]
    if n < 3:
        return out
    med = float(np.median(widths))
    if med <= 0:
        return out
    r = [w / med for w in widths]
    for i in range(n - 1):
        if (r[i] <= SPLIT_EACH_MAX and r[i + 1] <= SPLIT_EACH_MAX and SPLIT_SUM[0] <= r[i] + r[i + 1] <= SPLIT_SUM[1]
                and out[i].kind == "body" and cols[i + 1] == cols[i] + 1):
            why = (f"相邻两个列位宽 {widths[i]:.0f}、{widths[i + 1]:.0f}px（本页中位 {med:.0f}px 的 {r[i]:.2f}、{r[i + 1]:.2f} 倍），"
                   f"合起来正好一列，疑是一列被假竖线劈开")
            out[i] = ColKind(cols[i], "split", why)
            out[i + 1] = ColKind(cols[i + 1], "split", why)
    for i in (0, n - 1):
        if out[i].kind != "body":
            continue
        mid = not (r[i] >= BANXIN_WIDE or r[i] <= BANXIN_NARROW)
        if mid and MID_BODY_LO < r[i] < MID_BODY_HI:
            continue                           # 宽度≈正文列：不问鱼尾（见 MID_BODY_LO）
        if mid and not mid_ok:
            continue
        if (_ft(fishtail, cols[i], r[i] <= BANXIN_NARROW, mid, BANXIN_NARROW_OLD < r[i] <= BANXIN_NARROW)):
            what = "版心并进了这一列" if r[i] >= BANXIN_WIDE else "这一列是版心"
            out[i] = ColKind(cols[i], "banxin",
                             f"贴边、列宽 {widths[i]:.0f}px 是本页中位 {med:.0f}px 的 {r[i]:.2f} 倍、列图里有鱼尾，{what}")
    if strip is not None:        # 版心条当列：最外两个列位（每侧）问一次，列窗里只有黑口条＋页码小字
        for i in sorted({0, 1, n - 2, n - 1}):
            if out[i].kind == "body" and strip(cols[i]):
                out[i] = ColKind(cols[i], "banxin", f"列窗里是贯通粗黑条加一小段页码小字（字墨连续段 <{STRIP_RUN_MAX:.0%} 列高），没有正文，这一列是版心条")
    return out
