# -*- coding: utf-8 -*-
"""折线切分：在直线切点附近的横向走廊里找"最小墨量缝"（seam carving 的横向版）。

用户 2026-09-05 标到 400 条粘连切点后的观察：「对相当多的情况，寻找一条折线的无墨点的
路线是最优解。」实验（`doc/step3_touching_and_jiazhu.md` §1.4）：人标为"重叠·折中"的
205 条里 183 条（89%）在 ±12px 走廊内存在一条完全无墨的折线，缝偏离直线中位 3px。

文献：Saabni & El-Sana 2011、Arvanitopoulos & Süsstrunk 2014 用同一思路切历史手稿文本行。

**它是直线切点之上的一步精修，不替代弹性 DP**：走廊由 DP 给的格线定，缝只在走廊里走。
DP 决定"哪两个字之间"，缝决定"这两个字之间怎么绕"。
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

SEAM_BAND = 20      # 走廊半宽（px）。2026-09-05 折线金标 19 条：人的折线离直线最远 21px，
                    # 12 时 16/19 缝无墨，20 时 18/19；墨的代价挡住了绕进邻字身，20 仍安全
SEAM_STEP = 2       # 每前进一列纵向最多移动的像素
SEAM_TURN = 0.02    # 每 1px 纵向移动的代价（一个墨像素 = 1）
SEAM_MAX_INK = 3    # 缝上墨像素超过这个数就不用缝（保持直线切点）。60 页验收：缝上墨 0 / 1–3 px 的
                    # 相邻字位人审率 1.99% / 1.92%，4–10 px 的 4.40%——绕不开的缝多半在切自己的笔画
SEAM_BAND_WIDE = 40 # 分级走廊：±SEAM_BAND 里找不到 ≤SEAM_MAX_INK 的缝时，再到 ±40 里找一次。
                    # 231 条折线金标（2026-09-06）：只放宽"本来要放弃"的那些，≤6px 93.9 → 96.1%，
                    # >12px 6 → 1（vol01:76:9:20 會/公 那条无墨路离直线 25px）；若对已有 1–3px 墨的缝也
                    # 放宽，会有 7 条换到别的空隙里去、偏 22–41px——所以触发条件是 > SEAM_MAX_INK，不是 > 0


def find_seam(ink: np.ndarray, y_c: int, band: int = SEAM_BAND, step: int = SEAM_STEP,
              turn: float = SEAM_TURN) -> np.ndarray:
    """ink: HxW 二值（True/1 = 墨）。返回长度 W 的整型数组：每列 x 上缝所在的行 y。

    走廊 [y_c-band, y_c+band]∩[0,H)。代价 = 路径上的墨像素数 + turn × 纵向总移动量，
    再加一个极小的"离直线远"的惩罚做平局裁决（无墨时贴着直线走，别乱绕）。
    DP 按列推进，纵向候选偏移 -step..+step，numpy 向量化（一列一次）。
    """
    ink = np.asarray(ink)
    h, w = ink.shape
    if w == 0 or h == 0:
        return np.full(w, y_c, dtype=int)
    lo, hi = max(0, y_c - band), min(h - 1, y_c + band)
    rows = np.arange(lo, hi + 1)
    tie = 1e-4 * np.abs(rows - y_c)                      # 平局：靠近直线
    col = ink[lo:hi + 1, :].astype(np.float64)
    cost, back = seam_dp(col, tie, step, turn)
    j = int(np.argmin(cost))
    seam = np.empty(w, dtype=int)
    for x in range(w - 1, -1, -1):
        seam[x] = j + lo
        j -= int(back[x, j])
    return seam


def seam_dp(col: np.ndarray, tie: np.ndarray, step: int, turn: float):
    """走廊 DP 的前向一遍：col 为 (n, w) 每行每列的代价，返回 (末列累计代价, 回溯表 back[x, j])。

    提速（2026-11-03，全唐文册06 一页 1,100 余次）：原先每列 `np.full` 新开 (2·step+1, n) 数组、
    再逐偏移赋值；现在预分配两边垫 inf 的 pad 与 cand，逐偏移只做一次切片加法。加法顺序、
    argmin 的平局次序（偏移 -step..+step）都与原写法相同，结果逐位相同。"""
    n, w = col.shape
    offsets = np.arange(-step, step + 1)
    pens = [turn * d if d >= 0 else turn * (-d) for d in offsets]
    cost = col[:, 0] + tie
    back = np.zeros((w, n), dtype=np.int16)
    pad = np.full(n + 2 * step, np.inf)
    cand = np.empty((len(offsets), n))
    ar = np.arange(n)
    for x in range(1, w):
        pad[step:step + n] = cost
        for i, d in enumerate(offsets):
            # cand[i, j] = cost[j - d] + turn·|d|，越界处 pad 为 inf
            np.add(pad[step - d:step - d + n], pens[i], out=cand[i])
        best_i = np.argmin(cand, axis=0)
        cost = cand[best_i, ar] + col[:, x] + tie
        back[x] = offsets[best_i]
    return cost, back


def seam_ink(ink: np.ndarray, seam: np.ndarray) -> int:
    """缝上有多少墨像素（0 = 完全无墨）。"""
    xs = np.arange(len(seam))
    return int(np.asarray(ink)[seam, xs].sum())


def mask_outside(patch: np.ndarray, seam_top: np.ndarray | None, seam_bottom: np.ndarray | None,
                 y0: int, x0: int, fill: int = 255) -> np.ndarray:
    """把字格裁片里缝另一侧的像素抹成背景。

    patch 是列图 [y0:y1, x0:x1] 的裁片；seam_* 是列图坐标下每个 x 的缝 y（索引从列图
    内容窗口的 x_lo 起）。上缝：行 < seam_top[x] 的像素属上一格 → 抹白；
    下缝：行 ≥ seam_bottom[x] 的像素属下一格 → 抹白。
    """
    out = patch.copy()
    h, w = out.shape[:2]
    if seam_top is not None:
        st = np.asarray(seam_top)[x0:x0 + w] - y0
        for x in range(min(w, len(st))):
            k = int(st[x])
            if k > 0:
                out[:min(k, h), x] = fill
    if seam_bottom is not None:
        sb = np.asarray(seam_bottom)[x0:x0 + w] - y0
        for x in range(min(w, len(sb))):
            k = int(sb[x])
            if k < h:
                out[max(0, k):, x] = fill
    return out


def find_vertical_seam(ink: np.ndarray, x_c: int, band: int = 12, step: int = 1,
                       turn: float = 0.05) -> np.ndarray:
    """`find_seam` 的纵向转置版：在双行小注左右两行之间找最小墨量竖向折缝。

    ink: H×W 二值（True/1 = 墨）。返回长度 H 的整型数组：每行 y 上缝所在的列 x。
    无墨时贴着直线 `x_c` 走（平局惩罚靠近 `x_c`）；两行小字笔锋互探时绕开笔画，
    防止单行投影被对侧伸出的长横／长捺污染。"""
    arr = np.asarray(ink)
    if arr.ndim != 2 or arr.shape[0] == 0 or arr.shape[1] == 0:
        return np.full(arr.shape[0] if arr.ndim >= 1 else 0, x_c, dtype=int)
    return find_seam(arr.T, x_c, band=band, step=step, turn=turn)


# ── 一行字自己的格线（2026-11-03）────────────────────────────────────
# 给定一段的上下端和格数，在这一行的墨投影上挑 n−1 条横切线。用途：史記文淵閣本写本雙行小注左右两行
# 各写各的、字距不同、会错开半格，两行共用一套格线时总有一行被拦腰切（02:12:6「州上洛縣」、08:11:8「邑侯」），
# 两行各在自己的墨投影上挑切线就分开了（impl/keben/row_boundaries `jiazhu_rows`）。殿本刻本两行逐字对齐，用不上。
# 挑法是一次 DP：切线落在墨少的行，格高贴近段均高；`anchor` 给了时再轻轻拉向原来的格线（没墨的地方不乱挪）。
def fit_row_cuts(ink_rows: np.ndarray, top: int, bottom: int, n: int, *,
                 anchor: Sequence[float] | None = None,
                 pitch_w: float = 0.3, anchor_w: float = 0.02,
                 min_h: float = 0.4, max_h: float = 1.8, band: int = 0,
                 cut_cost: np.ndarray | None = None, cut_w: float = 0.0) -> list[float] | None:
    """在 `[top, bottom)` 里挑 n−1 条切线，返回含两端的 n+1 个 y（升序）。

    - `ink_rows`：这一行每个 y 的墨占比（0..1，按行宽归一）；
    - `cut_cost`（可选）：与 `ink_rows` 等长或长 `len+1` 的连通块切割代价（如归一化后的 `cut_cost_profile`），
      `cut_w > 0` 时叠在行墨代价上，避免落进字内断笔而绕过真字缝；
    - 代价 = Σ (切线处墨占比 + cut_w·cut_cost)（`band`>0 时取切线 ±band 行里最小）
      + `pitch_w`·Σ(格高/均高 − 1)² + `anchor_w`·Σ|切线 − anchor|/均高；
    - 格高限在 [`min_h`, `max_h`]×均高；`anchor` 是 n+1 个原格线（只用中间 n−1 条）。
    排不下（段太矮、n<1）返回 None。"""
    top, bottom = int(round(top)), int(round(bottom))
    L = bottom - top
    if n < 1 or L < n * 2:
        return None
    if n == 1:
        return [float(top), float(bottom)]
    if bottom > len(ink_rows):
        return None                       # 段底越出行投影长度（以前在 DP 里 shape 报错）
    P = L / n
    lo, hi = max(1, int(np.floor(min_h * P))), int(np.ceil(max_h * P))
    seg = np.asarray(ink_rows[top:bottom], dtype=np.float64)
    if cut_cost is not None and cut_w > 0 and len(cut_cost) >= bottom:
        seg = seg + cut_w * np.asarray(cut_cost[top:bottom], dtype=np.float64)
    k = 2 * band + 1
    pad = np.pad(seg, band, mode="edge")
    cost = np.lib.stride_tricks.sliding_window_view(pad, k).min(axis=1) if band > 0 else seg.copy()
    INF = np.inf
    # dp[y]：已放到第 j 条切线、它落在 y（相对 top）时的最小代价；y=0 是段顶
    dp = np.full(L + 1, INF)
    dp[0] = 0.0
    back: list[np.ndarray] = []
    for j in range(1, n + 1):
        nd = np.full(L + 1, INF)
        arg = np.zeros(L + 1, dtype=np.int64)
        for h in range(lo, hi + 1):
            prev = dp[:L + 1 - h]
            c = prev + pitch_w * (h / P - 1.0) ** 2
            better = c < nd[h:]
            nd[h:][better] = c[better]
            arg[h:][better] = h
        if j < n:
            ys = np.arange(L + 1)
            nd[:L] += cost[:L]
            nd[L] = INF                       # 中间的切线不能落在段底
            if anchor is not None:
                nd += anchor_w * np.abs(ys + top - float(anchor[j])) / P
        back.append(arg)
        dp = nd
    if not np.isfinite(dp[L]):
        return None
    ys_out = [L]
    y = L
    for j in range(n, 0, -1):
        h = int(back[j - 1][y])
        y -= h
        ys_out.append(y)
    if y != 0:
        return None
    return [float(top + v) for v in reversed(ys_out)]


# ── 墨块切割量（2026-11-13，A22，史記 r54 少见字页劈字）────────────────────────────
# 一条水平直线放在某一行，会把多少连通墨块劈成上下两半。
#
# 行投影（每行多少墨）只说「这一行白不白」，说不出「这一行是不是字缝」：写本字距不匀、字常伸出名义格，
# 两字之间往往没有干净的白行，行墨最少的那一行可能正穿着上字的长捺。切割量换个量法——把列图的墨按连通块分开，
# 一条线落在 y，每个跨过 y 的连通块被劈成上下两截，取**较小那截的墨量**求和：
#
# - 线落在两个不粘连的字之间：没有连通块跨线，切割量 0（哪怕这一行上有墨，那墨也整块在线的一侧）；
# - 线擦过某字的笔尖：被劈下的那截很小，切割量小；
# - 线劈在字中间：两截都大，切割量大。
#
# 史記 SJ 用同一量法查全书：强档（切割量 ≥800、挪后 ≤1/10）1,170 条，抽 12 条看图全是真劈字。
#
# 本原语只量，不挑线；怎么用切割量挑格线见 `impl/keben/row_boundaries.snap_by_cut`。


def cut_cost_profile(ink: np.ndarray, max_h: float | None = None, min_area: int = 1) -> np.ndarray:
    """ink：H×W 布尔（True＝墨）。返回长 H+1 的数组 `c`：`c[y]` 是水平线放在第 y 行**上沿**（第 0..y-1 行在线上、
    第 y..H-1 行在线下）时的切割量＝Σ 跨线连通块 min(线上墨, 线下墨)（像素数）。`c[0]`、`c[H]` 恒为 0。

    - `max_h`：纵向跨度超过它（像素）的连通块不算——贯穿整列的界行残段、版框竖线、大片墨渍不是字，
      算进来会让整列切割量都高、高处还在列中间。None＝都算。
    - `min_area`：面积小于它的连通块不算（墨点噪声）。

    8 连通（同 Step4 归属图）。"""
    ink = np.asarray(ink, dtype=bool)
    h = ink.shape[0]
    out = np.zeros(h + 1, dtype=np.float64)
    if ink.size == 0 or not ink.any():
        return out
    import cv2
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    for k in range(1, n):
        top, hh, area = int(stats[k, cv2.CC_STAT_TOP]), int(stats[k, cv2.CC_STAT_HEIGHT]), int(stats[k, cv2.CC_STAT_AREA])
        if hh < 2 or area < min_area or (max_h is not None and hh > max_h):
            continue
        rows = (lab[top:top + hh] == k).sum(axis=1).astype(np.float64)
        above = np.cumsum(rows)[:-1]                   # 线在 top+1..top+hh-1 时线上的墨
        out[top + 1:top + hh] += np.minimum(above, area - above)
    return out


def cut_cost_sides(ink: np.ndarray, max_h: float | None = None, min_area: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """`cut_cost_profile` 按被劈下的小截在哪一边拆成两份：`(up, down)`，各长 H+1。`up[y]`＝线在 y 时小截在线**上**的那些
    连通块的小截墨量和，`down[y]`＝小截在线**下**的。两截一样大各记一半，`up + down == cut_cost_profile(...)`。

    用处：线劈着字时该往哪边挪——小截在下（`down` 大）说明线切在上字的字脚，往下挪才把字脚还给上字；往上挪
    会把上字的大半截推给下一格（上下结构的字：「實」切在貝腿上，往上挪会落进宀与貫之间的白缝）。"""
    ink = np.asarray(ink, dtype=bool)
    h = ink.shape[0]
    up = np.zeros(h + 1, dtype=np.float64)
    down = np.zeros(h + 1, dtype=np.float64)
    if ink.size == 0 or not ink.any():
        return up, down
    import cv2
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    for k in range(1, n):
        top, hh, area = int(stats[k, cv2.CC_STAT_TOP]), int(stats[k, cv2.CC_STAT_HEIGHT]), int(stats[k, cv2.CC_STAT_AREA])
        if hh < 2 or area < min_area or (max_h is not None and hh > max_h):
            continue
        rows = (lab[top:top + hh] == k).sum(axis=1).astype(np.float64)
        above = np.cumsum(rows)[:-1]
        below = area - above
        up[top + 1:top + hh] += np.where(above < below, above, np.where(above == below, above / 2, 0.0))
        down[top + 1:top + hh] += np.where(below < above, below, np.where(above == below, below / 2, 0.0))
    return up, down


# ── 劈字连通块（2026-11-18 A22 统一优化 U2：从 impl/keben/row_boundaries 的 _split_glyphs、_free_seam_keeps_sides、
#    _white_row_ok 抽来，Step3 切点修整串 cut_free_seam／cut_white_row／cut_glyph_line／cut_gap_keep_glyph 共用；常数原值不变）──

SPLIT_FRAC = 0.2         # 被劈连通块两边各至少占这么多面积
SPLIT_EXT = 0.25         # 两边各伸出至少这么多格高
SPLIT_HMAX = 1.3         # 高过这么多格高的连通块不算单字（版框残段、两字以上粘连）
SPLIT_MIN_AREA = 0.015   # 小于这么多格高² 的墨点不管
SIDE_TOL = 0.05          # 换线后被劈块另一边至多留这么多（面积比）


def split_blobs(lab: np.ndarray, stats: np.ndarray, yv: np.ndarray, period: float) -> set[int]:
    """切线 `yv`（逐列 y，行 < y 属上格）劈开的单字大小连通块的标号：两边各 ≥`SPLIT_FRAC` 面积、各伸出 ≥`SPLIT_EXT` 格高，
    块高 ≤`SPLIT_HMAX` 格高、面积 ≥`SPLIT_MIN_AREA` 格高²。`lab`／`stats` 是 `cv2.connectedComponentsWithStats` 的输出。"""
    h, w = lab.shape
    xs = np.arange(w)
    ids = set(np.unique(lab[np.clip(yv, 0, h - 1), xs]).tolist()) | set(np.unique(lab[np.clip(yv - 1, 0, h - 1), xs]).tolist())
    ids.discard(0)
    out: set[int] = set()
    min_a = SPLIT_MIN_AREA * period * period
    for i in ids:
        x, y, cw, ch, a = (int(v) for v in stats[i])
        if a < min_a or ch > SPLIT_HMAX * period:
            continue
        comp = lab[y:y + ch, x:x + cw] == i
        up = comp & (np.arange(y, y + ch)[:, None] < yv[x:x + cw][None, :])
        dn = comp & ~up
        nu, nd = int(up.sum()), int(dn.sum())
        if min(nu, nd) < SPLIT_FRAC * a:
            continue
        ru, rd = np.nonzero(up.any(1))[0], np.nonzero(dn.any(1))[0]
        if ru[-1] - ru[0] + 1 >= SPLIT_EXT * period and rd[-1] - rd[0] + 1 >= SPLIT_EXT * period:
            out.add(int(i))
    return out


def blobs_keep_sides(lab: np.ndarray, stats: np.ndarray, cur: np.ndarray, new: np.ndarray, split: set[int],
                     period: float, *, split_to: str) -> bool:
    """换线护栏（线从 `cur` 换到 `new`）：被原线劈开的块（`split`）要整块（≥ 1−`SIDE_TOL`）归到 `split_to` 指的那边——
    `"up"`：只修上字笔画伸进下格，块原来墨大半在上格、换线后整块归上格（`cut_free_seam`）；`"major"`：整块归它原来
    墨多的那边（`cut_white_row`）。别的单字大小的块不许换边（墨大半从一边挪到另一边）。"""
    h, w = lab.shape
    lo, hi = int(max(0, min(cur.min(), new.min()) - 1)), int(min(h, max(cur.max(), new.max()) + 1))
    min_a = SPLIT_MIN_AREA * period * period
    ids = set(np.unique(lab[lo:hi]).tolist()) - {0}
    for i in ids:
        x, y, cw, ch, a = (int(v) for v in stats[i])
        comp = lab[y:y + ch, x:x + cw] == i
        rows = np.arange(y, y + ch)[:, None]
        up0 = int((comp & (rows < cur[x:x + cw][None, :])).sum()) / a
        up1 = int((comp & (rows < new[x:x + cw][None, :])).sum()) / a
        if i in split:
            if split_to == "up":
                if up0 < 0.5 or up1 < 1 - SIDE_TOL:
                    return False
            elif (up1 if up0 >= 0.5 else 1 - up1) < 1 - SIDE_TOL:
                return False
        elif a >= min_a and (up0 >= 0.5) != (up1 >= 0.5):
            return False
    return True


# ── 细宽横与字身粘连：切线上提到横上方（2026-12-22，CV2，康熙「正」上横被切到上一格）────────
# 字顶的一道细横（正、王、干、不、而……的上横）与下面的竖笔常隔 1～2 像素（刻本印得断），行投影和连通块都当它是两个东西：
# 横与竖之间有一条白缝，切线落在缝里行墨最低，横就被分给上一格，本格字框的上沿压在横下 2～4px。
# 做法：把竖向 `gap` 像素内的墨粘成一块（形态学闭运算）；若一块的**头部**是一道细宽横（厚 ≤ max_bar×period、横向跨度 ≥ min_span×侧宽），
# 下面还有 ≥ min_body×period 的字身，那么切线落在横与字身之间（或横里面）就挪到这一块的顶（横的上沿）。
# 反例：一二三（横之间的缝 >gap，不粘连，下面没有字身，不动）、列首格（只动格间切线）、横下紧贴的是下一个字（块的头不是细横，不动）。


def bar_glue_tops(ink: np.ndarray, top: int, bot: int, period: float, *, gap: int = 2, max_bar: float = 0.16,
                  min_span: float = 0.4, min_body: float = 0.35, width: int | None = None,
                  clean_rows: float = 0.07, clean_ink: float = 0.2, bar_run: float = 0.3, bar_reach: float = 0.08) -> dict[int, int]:
    """ink：H×W 布尔，只看 `[top, bot)` 行。返回 {y: t}：切线放在第 y 行上沿会把「细宽横」和字身劈开，t＝那块（横）顶的行号。

    护栏（康熙 03 翻转格看图定）：横顶之上 `clean_rows`×period 行（至少 3 行）每行墨不得超过 `clean_ink`×侧宽，
    否则那条「横」是上一字自己的底笔（八角书名框上缘贴着上字），切线上提会劈进上字。
    真横笔（单行连续墨 ≥ `bar_run`×侧宽）须在横顶之下 `bar_reach`×period 行内出现：块顶若只是八角框斜角上端、真横离得更远，
    切线上提会把框线与上字笔画一起带进下格（康熙 04:54:6:24b、27:2:20b）。"""
    import cv2
    H = ink.shape[0]
    top, bot = max(0, int(top)), min(H, int(bot))
    out: dict[int, int] = {}
    if bot - top < 8:
        return out
    sub = np.asarray(ink[top:bot], dtype=np.uint8)
    W = int(width or sub.shape[1])
    closed = cv2.morphologyEx(sub, cv2.MORPH_CLOSE, np.ones((gap + 1, 1), np.uint8)) if gap > 0 else sub
    n, lab, st, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    bar_max = max(2, int(round(max_bar * period)))
    body_min = int(round(min_body * period))
    n_clean = max(3, int(round(clean_rows * period)))
    row_ink = sub.sum(axis=1)
    reach = max(2, int(round(bar_reach * period)))

    def _longest_run(row: np.ndarray) -> int:
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        a, b = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        return int((b - a).max()) if a.size else 0

    for k in range(1, n):
        _x, y0, w, h, _a = st[k]
        if w < min_span * W or h < body_min + 3:
            continue
        if y0 < n_clean or (row_ink[y0 - n_clean:y0] > clean_ink * W).any():
            continue                            # 横顶之上不干净：是上一字的底笔，不动
        if not any(_longest_run(sub[y0 + r]) >= bar_run * W for r in range(0, min(h, reach + 1))):
            continue                            # 块顶到真横笔太远：块顶是框斜角，不动
        m = (lab[y0:y0 + h] == k) & (sub[y0:y0 + h] > 0)
        cols_any = np.zeros(m.shape[1], dtype=bool)
        for r in range(0, min(h - body_min, bar_max + 1)):
            cols_any |= m[r]
            xs = np.flatnonzero(cols_any)
            if xs.size and (xs[-1] - xs[0] + 1) >= min_span * W:
                out[top + y0 + r + 1] = top + y0          # 切线在第 r+1 行上沿：横（行 0..r）在线上、字身在线下
    return out


def snap_bar_cuts(cuts: Sequence[float], tops: dict[int, int], period: float, *, min_h: float = 0.4) -> list[float]:
    """把落在 `bar_glue_tops` 键上的中间切线上提到横顶；上提后上一格不得矮于 `min_h`×period。两端不动。"""
    out = [float(c) for c in cuts]
    for i in range(1, len(out) - 1):
        t = tops.get(int(round(out[i])))
        if t is not None and t - out[i - 1] >= min_h * period:
            out[i] = float(t)
    return out
