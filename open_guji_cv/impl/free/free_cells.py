"""自由版式 Step3：一列 → 字框。列内先分区，再在每区里按字线切字。

列里可能交替出现三种区：

| 区 | 样子 | 怎么切 |
|---|---|---|
| big  大字 | 一个字占满列宽 | 一条字线，字高按本区墨宽估（字近方） |
| note 双行小注 | 左右两条小字线并排，中间有竖缝 | 先走最省墨竖缝分右/左两线，各自切；读序右线先 |
| solo 单行小注 | 只有一条小字线（注文收尾落单） | 一条字线，字高按本区墨宽估 |

分区用逐行两个特征＋Viterbi（换区有罚），不靠一堆阈值后处理：
- gap：以本行为中心、高 em_small 的窗里，列中段最空竖缝的墨量；
- ext：以本行为中心、高 2·em_small 的窗里，墨的横向跨度（占列宽）。

字线切字（`cut_line`）是一个小 DP：在行墨量上选切点，代价 = 切点墨量 + 字高偏离 em 的平方罚
＋每字一个小常数（防止碎切）。不假定每列字数。

**混排栏**（大字夹双行小注，yxat 鳌头上栏、正文中栏）按字形认大字，不靠逐行特征（`segment_mixed`）：
大字居列中、宽约半列到七成列宽；小注字偏左或偏右、只占一线。墨连成的块（`glyph_units`，笔画间 ≤ 2px 的算一块）
单块居中够宽的是大字；左右挨着、各自够高、拼起来居中的两块（端＝立＋耑）也是大字；比列宽八成还宽的是框
（带框的标题，框里的字都按大字切）。大字占的行切大字，其余的行按双行小注（或单行小注）切。
哪些栏是混排由调用方按栏定（`big_share`）：全大字的栏里窄字（小、下、日）不居中也不够宽，照混排认会当成小注。
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ...core.anchor import x_tr_to_tl
from .free_columns import min_ink_seam
from .free_span import column_span, seam_rows   # noqa: F401  （拆出的模块；这里再导出，旧 import 照用）

ZONE_KINDS = ("big", "note", "solo")
CELL_KINDS = ("char", "jiazhu_a", "jiazhu_b", "jiazhu_solo")   # 与刻本链 cells 的 kind 同名


def straighten(ink: np.ndarray, left: np.ndarray, right: np.ndarray, pad: int = 2
               ) -> tuple[np.ndarray, np.ndarray]:
    """左右缝之间的像素逐行平移到左对齐 → (列图 h×wc, 每行左缝 x)。缝外清白。"""
    h, w = ink.shape
    L = np.clip(left - pad, 0, w - 1)
    R = np.clip(right + pad, 0, w - 1)
    wc = int(np.max(R - L)) + 1
    out = np.zeros((h, wc), bool)
    for y in range(h):
        seg = ink[y, L[y]:R[y] + 1]
        out[y, :len(seg)] = seg
    return out, L


def zone_costs(cimg: np.ndarray, em_small: float, span: tuple[float, float] = (0.25, 0.75),
               solo_hi: float = 0.66, big_lo: float = 0.76) -> np.ndarray:
    """逐行三种区的代价（h×3，列序同 ZONE_KINDS；越小越像）。无墨行全 0，交给前后文。"""
    h, wc = cimg.shape
    cs = np.vstack([np.zeros((1, wc)), np.cumsum(cimg, 0)])
    a0 = int(span[0] * wc)
    a1 = max(a0 + 1, int(span[1] * wc))
    w1, w2 = max(2, int(em_small / 2)), max(3, int(em_small))
    C = np.zeros((h, 3))
    has = cimg.any(1)
    for y in range(h):
        if not has[y]:
            continue
        ya, yb = max(0, y - w1), min(h, y + w1 + 1)
        col = cs[yb] - cs[ya]
        sm = np.convolve(col, np.ones(3) / 3, "same")
        x = a0 + int(np.argmin(sm[a0:a1]))
        tot = col.sum() + 1e-6
        gap = sm[x] / (yb - ya)
        both = min(col[:x].sum(), col[x + 1:].sum()) / tot
        ya, yb = max(0, y - w2), min(h, y + w2 + 1)
        col2 = cs[yb] - cs[ya]
        nz = np.where(col2 > 0.03 * (yb - ya))[0]
        ext = (nz[-1] - nz[0] + 1) / wc if len(nz) else 0.0
        C[y, 0] = min(3.0, max(0.0, (big_lo - ext) / 0.06)) + (1.0 if gap < 0.01 and both > 0.25 else 0.0)
        C[y, 1] = min(3.0, gap / 0.02) + (2.0 if both < 0.2 else 0.0)
        C[y, 2] = min(3.0, max(0.0, (ext - solo_hi) / 0.06))
    return C


def viterbi(C: np.ndarray, switch: float) -> np.ndarray:
    h, k = C.shape
    D = C[0].copy()
    P = np.zeros((h, k), int)
    for y in range(1, h):
        move = D.min() + switch
        P[y] = np.where(D <= move, np.arange(k), int(D.argmin()))
        D = np.minimum(D, move) + C[y]
    lab = np.zeros(h, int)
    lab[-1] = int(D.argmin())
    for y in range(h - 1, 0, -1):
        lab[y - 1] = P[y, lab[y]]
    return lab


def zones(cimg: np.ndarray, em_small: float, switch_frac: float = 0.8) -> list[tuple[str, int, int]]:
    """列图 → [(区类, y0, y1)]，段界收紧到墨。"""
    lab = viterbi(zone_costs(cimg, em_small), switch_frac * em_small)
    has = cimg.any(1)
    out = []
    s = 0
    for i in range(1, len(lab) + 1):
        if i == len(lab) or lab[i] != lab[s]:
            ys = np.where(has[s:i])[0]
            if len(ys):
                out.append((ZONE_KINDS[lab[s]], s + int(ys[0]), s + int(ys[-1]) + 1))
            s = i
    return out


def cut_line(prof: np.ndarray, em: float, lo: float = 0.55, hi: float = 1.45,
             lam: float = 1.5, item_cost: float = 0.15) -> list[tuple[int, int]]:
    """一条字线按行墨量切字 → [(y0, y1)]（收紧到墨）。"""
    ys = np.where(prof > 0)[0]
    if len(ys) == 0:
        return []
    a, b = int(ys[0]), int(ys[-1]) + 1
    p = prof[a:b].astype(np.float64)
    n = len(p)
    cost = p / (float(np.percentile(p[p > 0], 75)) + 1e-6)
    hmin, hmax = max(3, int(lo * em)), int(hi * em) + 1
    INF = 1e18
    D = np.full(n + 1, INF)
    P = np.zeros(n + 1, int)
    D[0] = 0.0
    for x in range(1, n + 1):
        j0 = max(0, x - hmax)
        j1 = x - 2 if x == n else x - hmin              # 末字允许偏短（列尾残字）
        best, arg = INF, -1
        for j in range(j0, max(j0, j1) + 1):
            if D[j] >= INF:
                continue
            c = D[j] + lam * ((x - j - em) / em) ** 2 + item_cost + (cost[x] if x < n else 0.0)
            if c < best:
                best, arg = c, j
        D[x], P[x] = best, arg
    if D[n] >= INF:
        return [(a, b)]
    cuts = [n]
    x = n
    while x > 0:
        x = int(P[x])
        cuts.append(x)
    cuts = cuts[::-1]
    out = []
    for i in range(len(cuts) - 1):
        y0, y1 = cuts[i] + a, cuts[i + 1] + a
        nz = np.where(prof[y0:y1] > 0)[0]
        if len(nz):
            out.append((y0 + int(nz[0]), y0 + int(nz[-1]) + 1))
    return out


def split_note(sub: np.ndarray) -> np.ndarray:
    """双行小注区 → 逐行右/左分界 x（列中段最空处起，走最省墨竖缝）。"""
    h, wc = sub.shape
    a0, a1 = int(0.25 * wc), max(int(0.25 * wc) + 1, int(0.75 * wc))
    sm = np.convolve(sub.sum(0).astype(float), np.ones(3) / 3, "same")
    x0 = a0 + int(np.argmin(sm[a0:a1]))
    return np.clip(min_ink_seam(sub, np.full(h, float(x0)), max(2, int(0.12 * wc))), 0, wc - 1)


@dataclass
class Cell:
    """列图坐标（straighten 之后）。"""
    y0: int
    y1: int
    x0: int
    x1: int
    kind: str
    zone: int          # 第几区（从 0 起）
    ink: int
    flat: bool = False  # MixedParams.flat_fix：书名框顶边线，留着给下游配好格位后再丢


def _ink_width(sub: np.ndarray) -> float | None:
    cs = np.cumsum(sub.sum(0))
    if cs[-1] <= 0:
        return None
    xa, xb = np.searchsorted(cs, 0.03 * cs[-1]), np.searchsorted(cs, 0.97 * cs[-1])
    return float(xb - xa + 1)


def segment_column(cimg: np.ndarray, *, small_em: float | None = None, big_ratio: float = 1.45,
                   min_ink_frac: float = 0.03) -> list[Cell]:
    """列图 → 读序的字框。

    `small_em`：本页小字的字身（页上双行小注字线墨宽的中位，由调用方先算一遍给出）。
    单行区的墨宽 > big_ratio × small_em 算大字，否则单行小注；不给就按列宽 0.36 估。
    墨量 < min_ink_frac × em² 的项（零星墨点凑成的）不出字框。"""
    h, wc = cimg.shape
    em_small = 0.5 * wc
    ref_small = small_em or 0.36 * wc
    cells: list[Cell] = []

    def emit(img: np.ndarray, y0: int, a: int, b: int, kind: str, zi: int, em: float) -> None:
        part = img[a:b]
        xs = np.where(part.any(0))[0]
        if len(xs) == 0:
            return
        ink = int(part.sum())
        if ink < min_ink_frac * em * em:
            return
        cells.append(Cell(y0 + a, y0 + b, int(xs[0]), int(xs[-1]) + 1, kind, zi, ink))

    for zi, (kind, y0, y1) in enumerate(zones(cimg, em_small)):
        sub = cimg[y0:y1]
        if kind == "note":
            sx = split_note(sub)
            right, left = sub.copy(), sub.copy()
            for y in range(len(sx)):
                right[y, :sx[y]] = False
                left[y, sx[y]:] = False
            for img, k in ((right, "jiazhu_a"), (left, "jiazhu_b")):
                em = _ink_width(img) or em_small
                em = float(np.clip(1.08 * em, 0.3 * wc, 0.7 * wc))
                for a, b in cut_line(img.sum(1), em):
                    emit(img, y0, a, b, k, zi, em)
        else:
            # 字身按本区墨宽估（字近方）：大字/单行小注判混了，字高也不至于离谱
            iw = _ink_width(sub)
            em = float(np.clip(1.08 * iw, 0.35 * wc, wc)) if iw else 0.92 * wc
            k = "char" if em > big_ratio * ref_small else "jiazhu_solo"
            for a, b in cut_line(sub.sum(1), em):
                emit(sub, y0, a, b, k, zi, em)
    return cells


@dataclass
class MixedParams:
    link: int = 3            # 笔画间这么近（px）的算一块
    mid: float = 0.12        # 居中：块中心离列中线 < mid × 列宽
    wmin: float = 0.5        # 大字宽下限（× 列宽；字貫实测大字头宽约 0.85 列宽，0.36 会把单行小注字当大字）
    wmax: float = 0.7        # 大字宽上限（再宽就是两行小注并排）
    hmin: float = 0.25       # 单块大字高下限（× 列宽；一、二这类扁字够宽就行）
    frame: float = 0.8       # 比这还宽的块是框
    frame_h: float = 0.6     # 框的高度下限（× 列宽）：左右两线各一字的小注对粘在一起也有这么宽，但只有一字高
    grp: bool = True         # 按字把部件拼成候选（左右结构拆成两块、灬点、上下两截）再判大字
    grp_gap_x: float = 0.12  # 左右部件：横向间隙上限（× 列宽），上下重叠 ≥ 一半（矮的那块）
    grp_gap_y: float = 0.06  # 上下部件：纵向间隙上限，左右重叠 ≥ 一半
    grp_part: float = 0.55   # 种子块的最大边下限（× 列宽）
    grp_wmax: float = 1.05   # 拼出的一字最大宽、高（× 列宽）
    grp_hmax: float = 1.3
    grp_wmin: float = 0.6    # 大字头宽下限；高下限 grp_hmin
    grp_hmin: float = 0.5
    grp_aspect: tuple = (0.6, 1.4)   # 高/宽
    grp_mid: float = 0.15
    grp_hole: float = 0.06   # 组内行投影有这么宽（× 列宽）的空档 → 上下两个字（2×2 小注块），不是一字
    grp_done: float | None = None  # 缺省关。已成整字的种子（宽、高都 ≥ 此 × 列宽，近方）不再吞小注字大小的邻块（外框只许长出 grp_done_grow × 列宽）：大字头紧挨上下小注字时被拼成一格（字貫册10 9:5:12「衷」带善、惟）
    grp_done_grow: float = 0.08
    grp_gap_c: float = 0.03  # 组的中央（宽 30%–70%）有这么宽（× 列宽）的纵向空带 → 左右两线的 2×2 小注块，不是一字
    text_frac: float = 0.2   # 整列有这么多比例的行「墨宽 < text_ext」→ 单行正文列（字与字头一般大），列里不认大字头
    text_ext: float = 0.66
    text_big_h: float = 0.9  # 正文列里仍认作大字头的高度下限（× 列宽）
    flat_fix: bool = False   # 小注线上的扁条：贴在下一格正上方的细横条是书名框/分段的顶边线（标 flat，free_to_cells 配好格位后丢）；下一格也是扁的就是「三」「二」被切开的笔画（并）
    flat_h: float = 0.3      # 细横条高 < 这么多 × 字身
    flat_gap: float = 0.15   # 与下一格间距 ≤ 这么多 × 字身
    end_line_w: float | None = None  # 缺省关。小注线首／尾格：高 ≤ end_line_h × 字身、墨宽 ≥ 这么多 × 列宽（≈整条线宽以上）＝版框顶／底线（标 flat，不是字）。真「一」宽都在 0.42 列宽以内
    end_line_h: float = 0.55
    seam_vr: float | None = None  # 缺省关。认出的「大字区」若中缝（列宽 38–62%）的竖向墨量 < 这么多 × 两侧较弱一侧的峰，且区高 ≥ seam_hw × 列宽 → 是左右两线的 2×2／2×3 小注块（粘在一起被连成一块），不是大字头，改按小注切
    seam_hw: float = 1.1
    em_ac: bool = False      # 缺省关。小注字距（字身）用线内行墨量自相关的峰估，不用「墨宽×1.08」：字宽不一的线墨宽偏大、字距估偏，cut_line 逐字累积相位漂移，上下两字被并成/劈成错位格（字貫册10 盲标并格 50→23）
    em_ac_lo: float = 0.7    # 自相关找峰的字距范围（× 墨宽估计）
    em_ac_hi: float = 1.35
    em_ac_min: float = 0.15  # 峰值（归一化自相关）低于此不信，退回墨宽估计
    flat_next: float = 0.6   # 下一格高 ≥ 这么多 × 字身 才算正常字（线在字上方）；比这矮就并成一个字
    pair_gap: float = 0.1    # 左右两块拼大字：间隙上限（× 列宽）
    pair_h: float = 0.4      # 两块各自高过这么多（× 列宽）才拼：小注字矮
    pair_ov: float = 0.6     # 两块上下重叠占矮的那块的比例


def glyph_units(cimg: np.ndarray, link: int = 3, min_area: int = 20) -> list[tuple[int, int, int, int]]:
    """列图里墨连成的块 (x, y, w, h)，笔画间 ≤ link−1 px 的算一块。按 y 排。"""
    dil = cv2.dilate(cimg.astype(np.uint8), np.ones((link, link), np.uint8))
    _, _, st, _ = cv2.connectedComponentsWithStats(dil, connectivity=8)
    return sorted(((int(x), int(y), int(w), int(h)) for x, y, w, h, a in st[1:] if a >= min_area),
                  key=lambda u: u[1])


def _group_heads(cimg: np.ndarray, units: list, prm: "MixedParams") -> list[tuple[int, int, int]]:
    """把墨块按字拼成候选（并查集，拼出的外框不超 grp_wmax×grp_hmax），近方、够大、居中、组内没有上下两字的空档的算大字头。"""
    h, wc = cimg.shape
    n = len(units)
    box = [[x, y, x + w, y + hh] for x, y, w, hh in units]
    par = list(range(n))
    dims = [max(w, hh) for _, _, w, hh in units]
    # 种子：比小注字明显大、又不是细线的块（大字头的主体部件）；只有含种子的组才往外拼
    has_big = [d >= prm.grp_part * wc and min(w, hh) >= 0.15 * wc for d, (_, _, w, hh) in zip(dims, units)]

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    changed = True
    while changed:
        changed = False
        roots = sorted({find(i) for i in range(n)})
        for ai, a in enumerate(roots):
            for b in roots[ai + 1:]:
                if find(a) == find(b):
                    continue
                A, B = box[find(a)], box[find(b)]
                gx = max(A[0], B[0]) - min(A[2], B[2])          # <0 表示横向重叠
                gy = max(A[1], B[1]) - min(A[3], B[3])
                ox = -gx
                oy = -gy
                side = gx <= prm.grp_gap_x * wc and oy >= 0.5 * min(A[3] - A[1], B[3] - B[1])
                stack = gy <= prm.grp_gap_y * wc and ox >= 0.5 * min(A[2] - A[0], B[2] - B[0])
                if not (side or stack):
                    continue
                M = [min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3])]
                if M[2] - M[0] > prm.grp_wmax * wc or M[3] - M[1] > prm.grp_hmax * wc:
                    continue
                ra, rb = find(a), find(b)
                if not (has_big[ra] or has_big[rb]):                    # 全是小注字大小的块：不拼（左右两线的字并排、上下叠）
                    continue
                if prm.grp_done:
                    # 一边已是整字、另一边只是小注字大小的块：只在不把外框撑大（笔画落在字框内／边上）时才并
                    for big, small in ((ra, rb), (rb, ra)):
                        Bx = box[big]
                        bw, bh = Bx[2] - Bx[0], Bx[3] - Bx[1]
                        if (has_big[big] and not has_big[small] and bw >= prm.grp_done * wc and bh >= prm.grp_done * wc
                                and 0.8 <= bh / max(bw, 1) <= 1.25
                                and (M[2] - M[0] - bw > prm.grp_done_grow * wc or M[3] - M[1] - bh > prm.grp_done_grow * wc)):
                            break
                    else:
                        big = None
                    if big is not None:
                        continue
                par[rb] = ra
                has_big[ra] = True
                box[ra] = M
                changed = True
    out = []
    for r in {find(i) for i in range(n)}:
        x0, y0, x1, y1 = box[r]
        w, hh = x1 - x0, y1 - y0
        if w < prm.grp_wmin * wc or hh < prm.grp_hmin * wc:
            continue
        if not (prm.grp_aspect[0] <= hh / w <= prm.grp_aspect[1]) or abs((x0 + x1) / 2 / wc - 0.5) > prm.grp_mid:
            continue
        cp = cimg[y0:y1, x0:x1].sum(0)
        a, b = int(0.3 * w), max(int(0.3 * w) + 1, int(0.7 * w))
        run = best = 0
        for v in cp[a:b] <= 0.04 * hh:
            run = run + 1 if v else 0
            best = max(best, run)
        if best >= prm.grp_gap_c * wc:
            continue
        prof = cimg[y0:y1, x0:x1].any(1)
        ys = np.flatnonzero(prof)
        if len(ys):
            run = best = 0
            for v in prof[ys[0]:ys[-1] + 1]:
                run = 0 if v else run + 1
                best = max(best, run)
            if best >= prm.grp_hole * wc:
                continue
        out.append((y0, y1, hh))
    return out


def big_spans(cimg: np.ndarray, prm: MixedParams = MixedParams()) -> list[tuple[int, int, int]]:
    """混排列里大字占的行段 [(y0, y1, 字高)]（相邻、重叠的并起来；字高取段里大字块的高）。"""
    h, wc = cimg.shape
    units = glyph_units(cimg, prm.link)

    def is_big(x0: int, x1: int) -> bool:
        return abs((x0 + x1) / 2 / wc - 0.5) < prm.mid and prm.wmin * wc <= x1 - x0 <= prm.wmax * wc

    found: list[tuple[int, int, int]] = []
    for x, y, w, hh in units:
        frame = w > prm.frame * wc and hh > prm.frame_h * wc
        if frame or (is_big(x, x + w) and hh > prm.hmin * wc):
            found.append((y, y + hh, 0 if frame else hh))
    for i, (xi, yi, wi, hi) in enumerate(units):          # 左右两块拼成一个居中的大字
        for xj, yj, wj, hj in units[i + 1:]:
            if yj >= yi + hi:
                break
            (xa, ya, wa, ha), (xb, yb, wb, hb) = sorted([(xi, yi, wi, hi), (xj, yj, wj, hj)])
            gap = xb - (xa + wa)
            ov = min(ya + ha, yb + hb) - max(ya, yb)
            if (-2 <= gap <= prm.pair_gap * wc and min(ha, hb) > prm.pair_h * wc
                    and ov >= prm.pair_ov * min(ha, hb) and is_big(xa, max(xa + wa, xb + wb))):
                found.append((min(ya, yb), max(ya + ha, yb + hb), max(ha, hb)))
    if prm.grp:
        found += _group_heads(cimg, units, prm)
    spans: list[list[int]] = []
    for a, b, eh in sorted(found):
        if spans and a < spans[-1][1] - 2:
            spans[-1][1] = max(spans[-1][1], b)
            spans[-1][2] = max(spans[-1][2], eh)
        else:
            spans.append([a, b, eh])
    return [(a, b, eh) for a, b, eh in spans]


def _seam_note_block(sub: np.ndarray, prm: "MixedParams") -> bool:
    """大字区 sub 是两线小注块：中缝竖向墨量远低于两侧，且高于 seam_hw × 列宽（一个大字不会那么高、中缝又那么空）。"""
    h, wc = sub.shape
    if h < prm.seam_hw * wc:
        return False
    sm = np.convolve(sub.sum(0).astype(float), np.ones(9) / 9, "same")
    c0, c1 = int(0.38 * wc), int(0.62 * wc)
    pl, pr = sm[int(0.08 * wc):c0].max(), sm[c1:int(0.92 * wc)].max()
    return bool(sm[c0:c1].min() < prm.seam_vr * (min(pl, pr) + 1e-9))


def text_column(cimg: np.ndarray, prm: MixedParams = MixedParams()) -> bool:
    """整列是单行正文（字与字头一般大、一条线）：有 text_frac 以上的行，邻近一字高范围内的墨宽 < text_ext × 列宽。"""
    h, wc = cimg.shape
    cs = np.vstack([np.zeros((1, wc)), np.cumsum(cimg, 0)])
    w = int(0.25 * wc)
    ext = []
    for y in range(0, h, 4):
        if not cimg[y].any():
            continue
        ya, yb = max(0, y - w), min(h, y + w + 1)
        nz = np.flatnonzero(cs[yb] - cs[ya] > 0.03 * (yb - ya))
        ext.append((nz[-1] - nz[0] + 1) / wc if len(nz) else 0.0)
    return bool(ext) and float(np.mean(np.array(ext) < prm.text_ext)) >= prm.text_frac


def big_share(cimg: np.ndarray, prm: MixedParams = MixedParams()) -> tuple[int, int]:
    """(按字形认出的大字行数, 有墨行数)：调用方按栏加总，定这栏是全大字还是混排。"""
    return sum(b - a for a, b, _ in big_spans(cimg, prm)), int(cimg.any(1).sum())


def _lanes(sub: np.ndarray, solo_frac: float = 0.05) -> list[tuple[np.ndarray, str]]:
    """小注区 → 各线 (图, kind)：先右线后左线；一边几乎没墨就是单行小注。"""
    sx = split_note(sub)
    right, left = sub.copy(), sub.copy()
    for y in range(len(sx)):
        right[y, :sx[y]] = False
        left[y, sx[y]:] = False
    tot = sub.sum()
    if left.sum() < solo_frac * tot or right.sum() < solo_frac * tot:
        return [(sub, "jiazhu_solo")]
    return [(right, "jiazhu_a"), (left, "jiazhu_b")]


def _flat_fix(segs: list[tuple[int, int]], em: float, prm: "MixedParams") -> list[tuple[int, int, bool]]:
    """一条小注线的格 → 处理「细横条紧贴下一格正上方」：下一格是正常字高＝书名框／分段的顶边线，标 flat（格留着，
    由 free_to_cells 配好 a/b 格位后丢；这里直接丢会让同列 a/b 序号错位）；
    下一格也是扁的、合起来不超过一个字身＝「三」「二」被切成几笔，并成一格。"""
    out: list[tuple[int, int, bool]] = []
    i = 0
    while i < len(segs):
        y0, y1 = segs[i]
        if i + 1 < len(segs) and y1 - y0 < prm.flat_h * em and segs[i + 1][0] - y1 <= prm.flat_gap * em:
            n0, n1 = segs[i + 1]
            if n1 - n0 >= prm.flat_next * em:
                out.append((y0, y1, True))                # 线
                i += 1
                continue
            if n1 - y0 <= 1.0 * em:
                out.append((y0, n1, False))               # 并笔画
                i += 2
                continue
        out.append((y0, y1, False))
        i += 1
    return out


def _pitch_ac(prof: np.ndarray, em0: float, prm: "MixedParams") -> float:
    """行墨量自相关的峰＝字距；线太短（< 3 字）或峰不明显时返回 em0。"""
    ys = np.flatnonzero(prof > 0)
    if len(ys) < 3 * em0:
        return em0
    p = prof[ys[0]:ys[-1] + 1].astype(float)
    p -= p.mean()
    n = len(p)
    f = np.fft.rfft(p, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = np.convolve(ac / (ac[0] + 1e-9), np.ones(5) / 5, "same")
    l0, l1 = int(prm.em_ac_lo * em0), min(n - 1, int(prm.em_ac_hi * em0))
    if l1 <= l0 + 3:
        return em0
    lag = l0 + int(np.argmax(ac[l0:l1]))
    return float(lag) if ac[lag] > prm.em_ac_min else em0


def _end_lines(segs: list[tuple[int, int, bool]], img: np.ndarray, em: float, wc: int,
               prm: "MixedParams") -> list[tuple[int, int, bool]]:
    """小注线首格／尾格若是又宽又扁的横条（版框顶／底线贴着第一／最后一个字），标 flat。"""
    out = list(segs)
    for i in {0, len(out) - 1}:
        y0, y1, fl = out[i]
        xs = np.flatnonzero(img[y0:y1].any(0))
        if len(xs) and not fl and y1 - y0 <= prm.end_line_h * em and xs[-1] + 1 - xs[0] >= prm.end_line_w * wc:
            out[i] = (y0, y1, True)
    return out


def segment_mixed(cimg: np.ndarray, prm: MixedParams = MixedParams(), min_ink_frac: float = 0.03) -> list[Cell]:
    """混排列图 → 读序的字框：大字段切大字，其余段按小注切。"""
    h, wc = cimg.shape
    spans = big_spans(cimg, prm)
    if spans and text_column(cimg, prm):                  # 单行正文列：只留明显比正文大的（高 ≥ text_big_h × 列宽）
        spans = [sp for sp in spans if sp[1] - sp[0] >= prm.text_big_h * wc]
    if spans and prm.seam_vr:
        spans = [sp for sp in spans if not _seam_note_block(cimg[sp[0]:sp[1]], prm)]
    hs = [eh for _, _, eh in spans if eh]
    em_big = float(np.median(hs)) if hs else 0.55 * wc
    zs: list[tuple[str, int, int]] = []
    y = 0
    for a, b, _ in spans:
        if a > y:
            zs.append(("note", y, a))
        zs.append(("big", a, b))
        y = b
    if y < h:
        zs.append(("note", y, h))
    cells: list[Cell] = []
    for zi, (kind, a, b) in enumerate(zs):
        sub = cimg[a:b]
        if not sub.any():
            continue
        if kind == "big":
            xs_b = np.flatnonzero(sub.any(0))
            # 大字近方：字高≈墨宽。不用整列大字块高的中位（块高只是半个字时，一个大字会被劈成两格）
            em = float(np.clip(xs_b[-1] + 1 - xs_b[0], 0.3 * wc, 1.0 * wc)) if len(xs_b) else em_big
            lanes = [(sub, "char")]
        else:
            lanes = _lanes(sub)
        for img, k in lanes:
            if kind != "big":
                em = float(np.clip(1.08 * (_ink_width(img) or 0.5 * wc), 0.3 * wc, 0.7 * wc))
            if prm.em_ac and kind != "big":
                em = _pitch_ac(img.sum(1), em, prm)
            segs = [(y0, y1, False) for y0, y1 in cut_line(img.sum(1), em)]
            if prm.flat_fix and kind != "big":
                segs = _flat_fix([(y0, y1) for y0, y1, _ in segs], em, prm)
            if prm.end_line_w and kind != "big" and segs:
                segs = _end_lines(segs, img, em, wc, prm)
            for y0, y1, flat in segs:
                part = img[y0:y1]
                xs = np.flatnonzero(part.any(0))
                if len(xs) and part.sum() >= min_ink_frac * em * em:
                    cells.append(Cell(a + y0, a + y1, int(xs[0]), int(xs[-1]) + 1, k, zi, int(part.sum()), flat))
    return cells


@dataclass
class OcrParams:
    min_score: float = 0.5   # 低于这个的识别行不用
    sure: float = 0.85       # 高于这个才按它读出的字数硬切；否则字数只当字高的先验
    big_w: float = 0.62      # 行框宽过列宽这么多、旁边又没有并排的行 → 大字行
    horiz: float = 1.2       # 读出两字以上、框高不到框宽这么多倍 → 一对小注被横着读成了一行
    snap: float = 0.15       # 区界在识别框边上下这么多（× 字高）内找最省墨的行
    gap: float = 0.5         # 两行之间空出这么多（× 字高）还有墨 → 识别漏了，这段交给规则
    pair: bool = False       # 缺省关。大字区里按字块自己的墨认出「一对横排小注」（左右两个小字、中缝全空；检字表「X部」）→ 拆成右 a／左 b 两格，不并成一个扁格
    pair_gap: float = 0.04   # 中缝：整段高度几乎没墨的竖条，至少这么宽（× 列宽）
    pair_ink: float = 0.08   # >0：中缝整条全空找不到时，放宽到竖条上墨 ≤ 这么多 × 行高（容飞白点、笔画擦边），但要左字像「部」
    pair_left: tuple[float, float, float] = (0.32, 0.55, 0.7)   # 放宽时左字的墨宽下限、上限、高上限（× 列宽）
    pair_w: tuple[float, float] = (0.04, 0.52)   # 每个小字的墨宽范围（× 列宽）
    pair_h: tuple[float, float] = (0.2, 0.8)    # 一对小注的行高范围（× 列宽）；大字头至少这么高就不是小注对
    pair_big: float = 0.3        # 两个小字里较宽的一个至少这么宽（× 列宽）：真小注字约半列宽；两边都只有零碎笔画（「八」「冫」之类自带缝的字头）不算
    pair_span: float = 0.7       # 两个小字连中缝的总墨宽至少这么宽（× 列宽）：「八」「卜」等自带缝的单字头只有半列宽
    pair_row_gap: float = 0.03   # 断成行段：整行没墨的横条，至少这么高（× 列宽）


@dataclass
class _Zone:
    kind: str                                    # big | note | rule
    a: int
    b: int
    lines: list[tuple[float, float, str, bool]]  # 区里的识别行：(x0, x1, 文字, 字数可信)


def _ocr_zones(prof: np.ndarray, wc: int, lines: list[tuple], prm: OcrParams) -> tuple[list[_Zone], float]:
    """识别行 → 列里自上而下的区（大字 / 小注 / 规则兜底）和大字字高。"""
    h = len(prof)
    L = [(x0, max(0, y0), x1, min(h, y1), t, s >= prm.sure) for x0, y0, x1, y1, t, s in lines
         if s >= prm.min_score and t and y1 > y0]

    def beside(i: int) -> bool:          # 有并排的行（上下大半重叠、分在列中线两边）
        x0, y0, x1, y1 = L[i][:4]
        return any(j != i and min(y1, v1) - max(y0, v0) > 0.5 * min(y1 - y0, v1 - v0)
                   and ((x0 + x1) / 2 - wc / 2) * ((u0 + u1) / 2 - wc / 2) < 0
                   for j, (u0, v0, u1, v1, *_) in enumerate(L))

    zs: list[_Zone] = []
    for i, (x0, a, x1, b, t, ok) in enumerate(L):
        if len(t) >= 2 and b - a < prm.horiz * (x1 - x0):      # 横读的一对小注：右字在前
            xm = (x0 + x1) / 2
            zs.append(_Zone("note", a, b, [(xm, x1, t[0], ok), (x0, xm, t[1], ok)]))
        else:
            big = x1 - x0 > prm.big_w * wc and not beside(i)
            zs.append(_Zone("big" if big else "note", a, b, [(x0, x1, t, ok)]))
    zs.sort(key=lambda z: z.a)
    merged: list[_Zone] = []
    for z in zs:                                      # 上下重叠的小注行并成一个小注区
        if merged and z.kind == merged[-1].kind == "note" and z.a < merged[-1].b - 0.1 * wc:
            merged[-1].b = max(merged[-1].b, z.b)
            merged[-1].lines += z.lines
        else:
            merged.append(z)
    hs = [(z.b - z.a) / len(z.lines[0][2]) for z in merged if z.kind == "big"]
    em = float(np.median(hs)) if hs else 0.55 * wc
    m = max(1, int(prm.snap * em))

    def low(lo: int, hi: int) -> int:                 # [lo, hi] 里最省墨的行
        lo, hi = max(0, lo), min(h, hi + 1)
        return lo + int(np.argmin(prof[lo:hi])) if hi > lo else min(max(lo, 0), h)

    out: list[_Zone] = []
    for z in merged:
        prev = out[-1].b if out else 0
        if z.a - prev > prm.gap * em and prof[prev:z.a].any():   # 前面空出一段还有墨：识别漏了
            e, s = (low(prev - m, prev + m) if out else 0), low(z.a - m, z.a + m)
            if out:
                out[-1].b = e
            out.append(_Zone("rule", e, s, []))
            z.a = s
        elif out:
            y = low(min(z.a, prev) - m, max(z.a, prev) + m)
            out[-1].b = z.a = y
        else:
            z.a = 0
        out.append(z)
    if not out:
        return [_Zone("rule", 0, h, [])], em
    tail = out[-1].b
    if h - tail > prm.gap * em and prof[tail:].any():
        out[-1].b = low(tail - m, tail + m)
        out.append(_Zone("rule", out[-1].b, h, []))
    else:
        out[-1].b = h
    return [z for z in out if z.b > z.a], em


def _cut_count(prof: np.ndarray, n: int, sure: bool) -> list[tuple[int, int]]:
    """按识别读出的字数切一条字线：字高先验 = 墨长 ÷ 字数；字数可信时收紧上下限，尽量切出 n 个。"""
    ys = np.flatnonzero(prof > 0)
    if not len(ys):
        return []
    em = (ys[-1] + 1 - ys[0]) / n
    if not sure:
        return cut_line(prof, em)
    best: list[tuple[int, int]] = []
    for lo, hi, lam in ((0.6, 1.4, 3.0), (0.45, 1.6, 1.5), (0.3, 2.0, 0.8)):
        r = cut_line(prof, em, lo, hi, lam=lam)
        if len(r) == n:
            return r
        if not best or abs(len(r) - n) < abs(len(best) - n):
            best = r
    return best


def _pair_band(band: np.ndarray, wc: int, prm: OcrParams) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
    """一段行（只有这一对字）是否「左右两个小字、中缝全空」：是 → (右字框, 左字框)，框为 (x0, x1, y0, y1)（相对 band）。"""
    h, w = band.shape
    if not prm.pair_h[0] * wc <= h <= prm.pair_h[1] * wc:
        return None
    cols = np.flatnonzero(band.any(0))
    if len(cols) < 2:
        return None
    xl, xr = int(cols[0]), int(cols[-1]) + 1
    if xr - xl < prm.pair_span * wc:
        return None
    cnt = band[:, xl:xr].sum(0)

    def gap(limit: float):
        inside, best, k = cnt <= limit, None, 0
        while k < len(inside):
            if inside[k]:
                j = k
                while j < len(inside) and inside[j]:
                    j += 1
                if j - k >= prm.pair_gap * wc and 0.25 <= (k + j) / 2 / (xr - xl) <= 0.8 and (best is None or j - k > best[1] - best[0]):
                    best = (k, j)
                k = j
            else:
                k += 1
        return best
    best = gap(0)
    loose = False
    if best is None and prm.pair_ink > 0:       # 中缝有飞白点／笔画擦边：只在左字像「部」（宽、有右侧竖）时认
        best, loose = gap(prm.pair_ink * h), True
    if best is None:
        return None
    halves = []
    for a, b in ((xl + best[1], xr), (xl, xl + best[0])):         # 右字、左字
        sub = band[:, a:b]
        xs, ys = np.flatnonzero(sub.any(0)), np.flatnonzero(sub.any(1))
        if not len(xs):
            return None
        wd = int(xs[-1]) + 1 - int(xs[0])
        if not prm.pair_w[0] * wc <= wd <= prm.pair_w[1] * wc or int(ys[-1]) + 1 - int(ys[0]) < prm.pair_h[0] * wc * 0.5:
            return None
        halves.append((a + int(xs[0]), a + int(xs[-1]) + 1, int(ys[0]), int(ys[-1]) + 1))
    if max(h[1] - h[0] for h in halves) < prm.pair_big * wc:
        return None
    if loose:
        lx0, lx1, ly0, ly1 = halves[1]
        lw, lh = lx1 - lx0, ly1 - ly0
        stem = band[ly0:ly1, lx0 + int(0.6 * lw):lx1].sum(0)            # 左字右侧 40% 里最长的竖墨
        if not prm.pair_left[0] * wc <= lw <= prm.pair_left[1] * wc or lh > prm.pair_left[2] * wc or stem.max() < 0.7 * lh:
            return None
    return halves[0], halves[1]


def _split_pairs(part: np.ndarray, wc: int, zone: int, prm: OcrParams) -> list[Cell] | None:
    """大字区里一格的墨 → 按整行没墨处断成行段，认出「横排小注对」的行段单拆成右 a／左 b 两格，别的相邻行段并回大字格。
    一对都没认出来返回 None（照旧一格）。`zone`：这一格自己的区号，小注对各占一个新区号（zone+1 起，调用方给足空位）。"""
    rows = part.any(1)
    gap = max(2, int(prm.pair_row_gap * wc))
    bands: list[list[int]] = []
    y = 0
    n = len(rows)
    while y < n:
        if rows[y]:
            e = y
            while e < n and (rows[e] or (e + gap <= n and rows[e:e + gap].any())):
                e += 1
            while e > y and not rows[e - 1]:
                e -= 1
            bands.append([y, e])
            y = e
        else:
            y += 1
    if len(bands) < 1:
        return None
    pairs = [_pair_band(part[a:b], wc, prm) for a, b in bands]
    if not any(pairs):
        return None
    out: list[Cell] = []
    head: list[int] | None = None
    nz = zone

    def flush():
        nonlocal head
        if head is not None:
            sub = part[head[0]:head[1]]
            xs = np.flatnonzero(sub.any(0))
            out.append(Cell(head[0], head[1], int(xs[0]), int(xs[-1]) + 1, "char", zone, int(sub.sum())))
            head = None
    for (a, b), pr in zip(bands, pairs):
        if pr is None:
            head = [a, b] if head is None else [head[0], b]
            continue
        flush()
        nz += 1
        for kind, (x0, x1, y0, y1) in zip(("jiazhu_a", "jiazhu_b"), pr):
            out.append(Cell(a + y0, a + y1, x0, x1, kind, nz, int(part[a + y0:a + y1, x0:x1].sum())))
    flush()
    return out


def segment_ocr(cimg: np.ndarray, lines: list[tuple], prm: OcrParams = OcrParams(),
                min_ink_frac: float = 0.01) -> list[Cell]:
    """有识别行的列 → 读序的字框。识别行定区（大字行、并排的小注行）和每行字数，切点照旧按墨；
    识别漏掉的段落交给 `segment_mixed`。`lines` 是列图坐标 (x0, y0, x1, y1, 文字, 置信度)。"""
    h, wc = cimg.shape
    zs, em = _ocr_zones(cimg.sum(1), wc, lines, prm)
    cells: list[Cell] = []
    npair = 0
    for zi, z in enumerate(zs):
        sub = cimg[z.a:z.b]
        if not sub.any():
            continue
        if z.kind == "rule":
            cells += [Cell(c.y0 + z.a, c.y1 + z.a, c.x0, c.x1, c.kind, zi, c.ink) for c in segment_mixed(sub)]
            continue
        if z.kind == "big":
            t, ok = z.lines[0][2], z.lines[0][3]
            lanes = [(sub, "char", (len(t), ok))]
        else:
            got = _lanes(sub)
            right = [ln for ln in z.lines if (ln[0] + ln[1]) / 2 > wc / 2]
            left = [ln for ln in z.lines if (ln[0] + ln[1]) / 2 <= wc / 2]
            if len(got) == 1:
                one = z.lines if len(z.lines) == 1 else []
                lanes = [(got[0][0], got[0][1], (len(one[0][2]), one[0][3]) if one else None)]
            else:
                lanes = [(img, k, (len(g[0][2]), g[0][3]) if len(g) == 1 else None)
                         for (img, k), g in zip(got, (right, left))]
        for img, k, cnt in lanes:
            prof = img.sum(1)
            if cnt:
                segs = _cut_count(prof, *cnt)
            elif k == "char":
                segs = cut_line(prof, em)
            else:
                segs = cut_line(prof, float(np.clip(1.08 * (_ink_width(img) or 0.5 * wc), 0.3 * wc, 0.7 * wc)))
            for y0, y1 in segs:
                part = img[y0:y1]
                xs = np.flatnonzero(part.any(0))
                if len(xs) and part.sum() >= min_ink_frac * em * em:
                    sp = _split_pairs(part, wc, len(zs) + npair, prm) if prm.pair and k == "char" and z.kind == "big" else None
                    if sp:
                        npair += sum(1 for c in sp if c.kind == "jiazhu_a")
                        cells += [Cell(z.a + y0 + c.y0, z.a + y0 + c.y1, c.x0, c.x1, c.kind, c.zone, c.ink) if c.kind != "char"
                                  else Cell(z.a + y0 + c.y0, z.a + y0 + c.y1, c.x0, c.x1, "char", zi, c.ink) for c in sp]
                    else:
                        cells.append(Cell(z.a + y0, z.a + y1, int(xs[0]), int(xs[-1]) + 1, k, zi, int(part.sum())))
    return cells


def line_char_heights(lines: list[tuple], prm: OcrParams = OcrParams()) -> list[float]:
    """可信识别行的平均字高（行高 ÷ 字数），给同一块的列当字高先验。"""
    return [(ln[3] - ln[1]) / len(ln[4]) for ln in lines if ln[5] >= prm.sure and ln[4] and ln[3] > ln[1]]


def segment_plain(cimg: np.ndarray, lines: list[tuple] | None = None, prm: OcrParams = OcrParams(),
                  col_w: float | None = None, em_hint: float | None = None, char_ratio: float = 0.9,
                  min_ink_frac: float = 0.03, min_w: float = 0.25) -> list[Cell]:
    """每列一行字的块（人标 `fmt: plain`：正文或标题，字宽约等于列宽）→ 读序的字框。

    不分大字、小注，整列一条字线按墨切。字高先验 = 列宽 `col_w`（左右缝间距的中位数；列图本身比它宽，
    缝会弯、两边还各让了几 px）× `char_ratio`，块里别的列识别出的字高 `em_hint` 优先（标题字常比列宽小）；有识别行时：都可信且盖住了
    这列的墨，就按读出的总字数切，否则拿可信行的平均字高当先验。`lines` 同 `segment_ocr`。"""
    h, wc = cimg.shape
    prof = cimg.sum(1)
    ys = np.flatnonzero(prof > 0)
    if not len(ys):
        return []
    wc = col_w or wc
    em = em_hint or char_ratio * wc
    good = [ln for ln in lines or [] if ln[5] >= prm.min_score and ln[4] and ln[3] > ln[1]]
    sure = [ln for ln in good if ln[5] >= prm.sure]
    span = ys[-1] + 1 - ys[0]
    covered = sum(min(ln[3], ys[-1] + 1) - max(ln[1], ys[0]) for ln in good)
    if good and len(sure) == len(good) and covered >= 0.8 * span:
        segs = _cut_count(prof, sum(len(ln[4]) for ln in good), True)
    else:
        if sure:
            em = float(np.median(line_char_heights(sure, prm)))
        segs = cut_line(prof, float(np.clip(em, 0.5 * wc, 1.4 * wc)))
    cells: list[Cell] = []
    for y0, y1 in segs:
        part = cimg[y0:y1]
        xs = np.flatnonzero(part.any(0))
        # 太少的墨、太窄的条（邻列的字伸过列界的边角）不算字
        if len(xs) and part.sum() >= min_ink_frac * em * em and xs[-1] + 1 - xs[0] >= min_w * em:
            cells.append(Cell(y0, y1, int(xs[0]), int(xs[-1]) + 1, "char", 0, int(part.sum())))
    return cells


def note_line_width(cimg: np.ndarray) -> list[float]:
    """本列各双行小注区里每条字线的墨宽（给调用方算页级小字字身用）。"""
    wc = cimg.shape[1]
    out = []
    for kind, y0, y1 in zones(cimg, 0.5 * wc):
        if kind != "note":
            continue
        sub = cimg[y0:y1]
        sx = split_note(sub)
        right, left = sub.copy(), sub.copy()
        for y in range(len(sx)):
            right[y, :sx[y]] = False
            left[y, sx[y]:] = False
        for img in (right, left):
            w = _ink_width(img)
            if w:
                out.append(w)
    return out
