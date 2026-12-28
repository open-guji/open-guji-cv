"""一块版面切成字：给定短行（`Lane`）和字身，切出每行的字框（设计 doc/design/表格处理-CV1到4步.md 第三节，2026-12-27）。

表格单元格先用（`impl/table/lanes.py` 定短行，本模块切字）；自由版式（`steps/cell_cut.py`）登记待接，见设计第八节。
只做一件事：一条短行 → 字。短行在哪、空几行、是正文还是注，由调用方定。

`best_split` 横竖两用：把一条墨量曲线切成大小接近 `em` 的几段。和 `free_cells.cut_line` 的差别：
段长按**收紧到墨**以后算（字间空得再大也不罚），比字身窄的罚得轻（日、子、一），首段可另给字身（大字王名带小注）。
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

WIDE, NARROW = 3.0, 0.8      # 段比字身大、比字身小的罚分系数（乘相对偏差的平方）
TALL = 6.0                   # 行里切字时，高过字身罚得更重（扁字挨着扁字：王／伊），字很少比行宽高出两成
ITEM = 0.15                  # 每多切一段的底价
NO_VALLEY = 0.7              # 切点处墨量不低于 75 分位的这么多，另加 1 分
MAX_LEN = 2.0                # 一段最长几个字身
AT_TOL, AT_MAX = 0.5, 0.4    # 首段中心偏离惯常位置：偏到 0.5 字身罚满 0.4
GAP, GAP_FREE = 3.0, 0.1      # 段里的空档超过 0.1 字身的部分，每个字身罚 3
CUT_STEP = 0.06              # 切点只取这么多个字身范围内墨最少处
THIN_MAX = 0.25              # 行里切字时，扁字（一、二）最多罚这么多
CHAR_SIZES = (0.94, 0.86, 0.78, 0.7)   # 字高试这几倍字身：字多半比行宽略扁
LINE_SIZES = (1.0, 0.88, 0.78, 0.7)   # 一行里的字可能比字身小（注、略小的正文）：各试一遍取罚分最少的
MIN_INK = 0.02               # 墨量不到这么多个字身² 的不是字
CHIP, CHIP_LEN = 0.2, 0.55   # 又薄（< 前者）又短（< 后者）的是线的碎段，不出字
OWN = 0.65                   # 一个连通块有这么大比例的墨落在同一个字里，就整块归它（笔画伸进邻字的位置不截断）


@dataclass
class Lane:
    """块内一条短行。`left`、`right`：窗内逐行的左右界 x（左上原点，含左含右）；`em`：这一行的字身，不给就用整块的。"""
    left: np.ndarray
    right: np.ndarray
    line: int
    em: float | None = None


@dataclass
class BlockChar:
    line: int                          # 第几条短行（`Lane.line`）
    seq: int                           # 行内自上而下第几字，从 1
    box: tuple[int, int, int, int]     # 窗坐标，左上原点，半开
    ink: int


def best_split(prof: np.ndarray, em: float, first: float | None = None, at: float | None = None, wide: float = WIDE,
               narrow_max: float = float("inf"), gap: bool = False) -> tuple[list[tuple[int, int]], float]:
    """墨量曲线 → ([(起, 止)…]（收紧到墨、半开）, 总罚分)。`first`：首段用另一个字身；`at`：首段中心该在哪（同栏各格的惯常位置）；
    `wide`：段比字身大的罚分系数；`gap`：段里夹着空档要罚（切短行用：几个字的行里不会有一条从上到下的空）。"""
    nz = np.flatnonzero(prof)
    if len(nz) == 0:
        return [], 0.0
    a, b = int(nz[0]), int(nz[-1]) + 1
    p = np.asarray(prof[a:b], np.float64)
    n = len(p)
    sm = np.convolve(p, np.ones(3) / 3, "same")
    cost = sm / (float(np.percentile(p[p > 0], 75)) + 1e-6)
    cost = cost + (cost > NO_VALLEY)                       # 墨量没低下去的地方不是缝（二、一从中间切开）
    r = max(2, int(CUT_STEP * em))
    cand = [0] + [x for x in range(1, n) if sm[x] <= sm[max(0, x - r):x + r + 1].min() + 1e-9] + [n]
    has = np.flatnonzero(p > 0)
    kh = [int(k) for k in np.searchsorted(has, cand)]                    # 从切点往后第一处墨在 has 里排第几
    head = [int(has[k]) if k < len(has) else n for k in kh]
    tail = [int(has[k - 1]) + 1 if k > 0 else 0 for k in kh]             # 切点以前最后一处墨（切点处的墨归后段）
    hole = [0] + (np.diff(has) - 1).tolist()                             # 每处墨前面空了多少
    inner = [max(hole[kh[i] + 1:kh[i + 1]], default=0) for i in range(len(cand) - 1)]      # 切点 i、i+1 之间的最大空档
    N = len(cand)
    best, back = [float("inf")] * N, [-1] * N
    best[0] = 0.0
    for j in range(1, N):
        cj = 0.0 if j == N - 1 else float(cost[cand[j]])
        g = 0
        for i in range(j - 1, -1, -1):
            g = max(g, inner[i], hole[kh[i + 1]] if i + 1 < j and kh[i + 1] < len(has) and kh[i + 1] > kh[i] else 0)
            w = tail[j] - head[i]
            c = 0.0
            if w > 0:
                s = first if first and i == 0 else em
                if w > MAX_LEN * s and j - i > 1:
                    if first and i > 0 and w <= MAX_LEN * first:
                        continue                                     # 首段字身更大：再往前还可能合用
                    break
                d = (w - s) / s
                c = ITEM + (wide * d * d if d > 0 else min(NARROW * d * d, narrow_max))
                if gap:
                    c += GAP * max(0.0, g / em - GAP_FREE)
                if at is not None and i == 0:
                    c += min(AT_MAX, ((a + (tail[j] + head[i]) / 2 - at) / (AT_TOL * em)) ** 2 * AT_MAX)
            v = best[i] + c + cj
            if v < best[j]:
                best[j], back[j] = v, i
    out, j = [], N - 1
    while j > 0:
        i = back[j]
        if tail[j] > head[i]:
            out.append((a + head[i], a + tail[j]))
        j = i
    return out[::-1], best[-1]


def split_line(prof: np.ndarray, em: float) -> tuple[list[tuple[int, int]], float]:
    """一条短行自上而下切字：几种字身各试一遍，取罚分最少的。"""
    return min((best_split(prof, k * em, wide=TALL, narrow_max=THIN_MAX) for k in CHAR_SIZES), key=lambda t: t[1])


def is_chip(w: float, h: float, ink: float, em: float) -> bool:
    """这点墨是不是残渣：墨太少，或又薄又短（线的碎段）。「一」虽薄但够长，不算。"""
    return ink < MIN_INK * em * em or (min(w, h) < CHIP * em and max(w, h) < CHIP_LEN * em)


def segment_block(ink: np.ndarray, lanes: list[Lane], *, em: float) -> list[BlockChar]:
    """窗内墨（已去线）＋短行 → 字，按短行、行内次序排。残渣（`is_chip`）不出字。"""
    h, w = ink.shape
    xs = np.arange(w)
    lab = np.zeros((h, w), np.int32)                      # 每个墨点归第几个字（从 1）
    owner: list[tuple[int, float]] = [(0, em)]
    for ln in lanes:
        size = ln.em or em
        m = ink & (xs[None, :] >= ln.left[:, None]) & (xs[None, :] <= ln.right[:, None])
        for a, b in split_line(m.sum(1), size)[0]:
            lab[a:b][m[a:b]] = len(owner)
            owner.append((ln.line, size))
    if len(owner) == 1:
        return []
    # 连通块绝大部分在一个字里：整块归它，伸进邻行、邻字的笔画不截断；一小半一大半的（两字粘连）照切
    n, cc = cv2.connectedComponents(ink.astype(np.uint8), connectivity=8)
    cnt = np.zeros((n, len(owner)), np.int64)
    np.add.at(cnt, (cc[ink], lab[ink]), 1)
    whole = cnt[1:].max(1) >= OWN * np.maximum(cnt[1:].sum(1), 1)
    to = np.concatenate([[0], np.where(whole & (cnt[1:].argmax(1) > 0), cnt[1:].argmax(1), -1)])
    lab = np.where(ink & (to[cc] > 0), to[cc], lab)
    out: list[BlockChar] = []
    seq: dict[int, int] = {}
    for k in range(1, len(owner)):
        yy, xx = np.nonzero(lab == k)
        line, size = owner[k]
        if len(yy) == 0 or is_chip(xx.max() - xx.min() + 1, yy.max() - yy.min() + 1, len(yy), size):
            continue
        seq[line] = seq.get(line, 0) + 1
        out.append(BlockChar(line, seq[line], (int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1), len(yy)))
    return out
