"""职名页（roster）单列切分：不定字数，按墨迹二维结构递归切（overview#450，S4）。

为什么不走 `row_boundaries.segment_column`
------------------------------------------
刻本正文每列刻满 `chars_per_line` 格，固定格数的弹性 DP 是对的先验。职名页
（四庫總目卷首 vol01 p89–132「勘閱繕校諸臣職名」）不是：一列 =「官衔段 + 偏右
小字『臣』+ 人名段」，官衔 1～20 字不等——字少时**匀开撑满**（字距 2～4 格，非
整数），字多时**大字密排**甚至压扁到半格高，还有**雙行小字**；人名 1～3 字贴底。
按 21 格硬切要么 DP 无解（L0u「版式未支持」），要么更糟——**切出来、过闸、字数
错**（dataset column-layout 12 页职名样本上 main 只有 21/97 列字数对）。

算法（只看本列墨迹，不假定格数）
--------------------------------
1. 去噪：斑点、界行残段（长细竖条/斜条）、上下框横条残留。
2. 横向投影切成**墨带**（行间空白 > 2px 即断）。
3. **压扁密排段**：相邻带间隙 < 0.35em、≥4 带、带高相近（CV<0.35）且扁
   （高/宽 0.35–0.7）——这些带各是一个压扁的字，**不许再并**；段内过高的带
   （两字粘连）按段字距切。
4. 其余带**并碎块**：上下两块并后高 ≤ 1.2×max(宽, 0.5em) 且间隙 < 0.35em
   （思、吉、文 这类上下分离的字）。
5. 比一字高（> 1.25em）的带找**左右分栏**：中线 30–70% 内墨最少的竖缝墨量
   ≤ 4% 带高，就把**连通体按质心**分到左右（不按像素硬切——双行两行相位不齐，
   笔画会越过中线）。雙行读序右行→左行（`jiazhu_a` / `jiazhu_b`）；
   一侧只有一个字（官衔末字旁的「臣」）→ 按 y 排读序；两侧都 ≥2 字 → 雙行（字号不一定小）。
6. 仍过高（> 1.45×max(宽, 0.85em)）的带 = 粘连密排：投影谷点 DP 切，字数在候选里
   挑（≥3em 的段用投影自相关估字距，短段用「字近方形」先验）。**这一类字数是推
   出来的不是看出来的**，列级标 `dense_guess` 交人核。
7. 最后丢掉 < 0.3em 的碎屑。

写本（史記文淵閣本职名页，2026-10-29）多两处不同，各加一步：
- 「臣」不自占一行，斜贴在官衔末字右下、人名首字右上，和邻字粘成一带：先照上面切一遍，
  从自成一带的「臣」量出全页臣行（`_chen_row`），第二遍在臣行附近把粘着的偏右小字按连通体拆出
  （`_split_side_small`）。只在臣行附近认，雙行小注的右行、「部」的「阝」不会被当成「臣」。
- 版框线粗细不匀、断续，整行横跨认不全：列端扁块当框线残段丢掉（`_drop_edge_bars`）。
密排列字压扁到彼此相粘（几何上没有缝），这一型仍数不准，要字数先验或识别参与切分。

字号 em 取**全页**孤立大字（宽 > 0.45 列宽、高宽比 0.6–1.25）高的中位数——单列估在
雙行列上会偏小。

量与已知局限（2026-10-07，vol01 真原图 p89–132，逐列字数对 12 页 106 列目测小金标）
-----------------------------------------------------------------------------------
- 106 列里 101 列字数全对（main 固定 21 格：非空格计数只对 30/90，而 44 页**全部过闸**）；
- 错的 5 列全在 p90（大字压扁粘连 + 雙行），都带 `roster_dense_guess` / `roster_jiazhu`，
  全卷 44 页 396 列共 24 列（6%）带这两个标，交人核；
- 雙行另有一型「相位对齐」（p89：每条横带左右各一字），靠「连续 ≥3 条带都能分成两侧方字」
  认；个别行（一侧空、或一侧是窄偏旁字）认不出，会当一字——这类列也都带 `roster_jiazhu`；
- 粘连压扁字投影上没有可靠周期（p90 自相关峰仅 0.15），靠几何分不清「两个压扁字」与
  「一个上下结构字」——负结果，下一步要靠识别参与切分。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import json
import re
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

# ── 常量（均以 em = 全页大字字身高 为单位，除非注明）───────────────────
BAND_GAP_PX = 2            # 行间空白 ≤ 此像素不断带
RUN_GAP = 0.35             # 同一密排段内相邻带间隙上限
FRAG_MAX_ASPECT = 1.2      # 碎块并字：并后高 ≤ 此 × max(宽, 0.5em)
LR_MIN_H = 1.25            # 带高 > 此 × em 才试左右分栏
LR_GAP_INK = 0.04          # 分栏缝墨量 ≤ 此 × 带高
LR_SIDE_MIN = 0.15         # 分栏后每侧墨量至少占带墨量的比例
DENSE_H = 1.45             # 带高 > 此 × max(宽, 0.85em) 算粘连密排
PAIR_RUN = 3               # 相位对齐雙行：至少连续这么多条「左右两方字」带
PAIR_MAX_ASPECT = 1.6      # 两侧各自高/宽 ≤ 此（窄偏旁高宽比常 >1.8）
SPECK = 0.3                # 字框长边 < 此 × em 当碎屑丢
ISOLATED_SMALL = 0.45      # 长边 < 此 × em、且上或下离邻字 ≥ ISOLATED_GAP × em 的孤立小块当墨点丢
ISOLATED_GAP = 0.5         # （「臣」也小，但上贴官衔末字、下贴人名，两侧都近）
EDGE_ZONE = 0.05           # 列图上下这个比例内的扁块当框线残段（_drop_edge_bars）
EDGE_BAR_H = 0.15          # 框线残段高上限（× em）
SIDE_MIN_H = 1.1           # 带高 > 此 × em 才试拆偏右小字（写本「臣」斜贴邻字，见 _split_side_small）
SIDE_MAX = 0.8             # 偏右小字并框长边上限（× em）
SIDE_OVERLAP = 0.5         # 偏右小字与邻字 y 重叠上限（× 小字高）
CHEN_TOL = 1.0             # 偏右小字上缘离全页「臣」行的上限（× em）
SIDE_MIN = 0.3             # 偏右小字并框短边下限（× em）：再小是字里的点画（「戈」右上点），不是字


@dataclass
class RosterItem:
    """一个字（列图坐标，左上原点）。kind: char | jiazhu_a | jiazhu_b。"""
    y0: int
    x0: int
    y1: int
    x1: int
    kind: str = "char"
    dense_guess: bool = False
    glyph: str | None = None        # 字形库精修切出的片：库里最像的字（只作诊断，不当识别结果）


@dataclass
class RosterColumn:
    items: list[RosterItem] = field(default_factory=list)
    em: float = 0.0
    flags: list[str] = field(default_factory=list)


# ── 基本量 ───────────────────────────────────────────────────────────────
def _xext(m: np.ndarray, y0: int | None = None, y1: int | None = None) -> tuple[int, int]:
    sub = m if y0 is None else m[y0:y1]
    xs = np.flatnonzero(sub.any(0))
    return (int(xs[0]), int(xs[-1]) + 1) if len(xs) else (0, 0)


def _bands(m: np.ndarray, gap: int = BAND_GAP_PX) -> list[list[int]]:
    p = m.any(1)
    out: list[list[int]] = []
    y, h = 0, len(p)
    while y < h:
        if p[y]:
            y0 = y
            while y < h and p[y]:
                y += 1
            if out and y0 - out[-1][1] <= gap:
                out[-1][1] = y
            else:
                out.append([y0, y])
        else:
            y += 1
    return out


def _tight(m: np.ndarray, y0: int, y1: int) -> list[int] | None:
    ys, xs = np.nonzero(m[y0:y1])
    if len(ys) == 0:
        return None
    return [y0 + int(ys.min()), int(xs.min()), y0 + int(ys.max()) + 1, int(xs.max()) + 1]


# ── 去噪 ────────────────────────────────────────────────────────────────
def _clear_edge_bars(ink: np.ndarray, width: float) -> np.ndarray:
    """列图上下 4% 内、墨横跨 >0.8 列宽的行（版框横条残留）清掉。"""
    h = ink.shape[0]
    e = int(0.04 * h)
    for y in list(range(e)) + list(range(h - e, h)):
        xs = np.flatnonzero(ink[y])
        if len(xs) and xs[-1] - xs[0] > 0.8 * width and ink[y].sum() > 0.6 * width:
            ink[y] = False
    return ink


def _denoise(ink: np.ndarray, width: float) -> np.ndarray:
    h_img = ink.shape[0]
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    if n == 0:
        return ink
    area = ndi.sum(ink, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    for i, o in enumerate(ndi.find_objects(lab), 1):
        h = o[0].stop - o[0].start
        w = o[1].stop - o[1].start
        a = area[i - 1]
        if a < max(12.0, 0.0015 * width * width):
            continue                                       # 斑点
        if h > 0.6 * h_img and w < 0.08 * width:
            continue                                       # 界行残段
        if h > 0.2 * h_img and a / h < 0.06 * width:
            continue                                       # 斜界行残段：长而细
        if w > 0.4 * width and h < 0.15 * width and (o[0].start < 0.05 * h_img
                                                      or o[0].stop > 0.95 * h_img):
            continue                                       # 上下框残段
        keep[i] = True
    return keep[lab]


def prepare(gray: np.ndarray, content_x: tuple[float, float] | None,
            ink_threshold: int = 128) -> tuple[np.ndarray, float]:
    """列图 → (去噪后的墨 mask，内容宽)。content_x 之外的墨不要。"""
    ink = gray < ink_threshold
    if content_x is not None:
        a, b = int(content_x[0]), int(content_x[1])
        m = np.zeros_like(ink)
        m[:, a:b] = ink[:, a:b]
        ink, width = m, float(b - a)
    else:
        width = float(ink.shape[1])
    return _denoise(_clear_edge_bars(ink, width), width), width


#: 污渍碎墨（版首页纸面污渍：满是 <0.01 列宽² 的零散墨点，在 `_denoise` 的斑点门槛之上）：小块（面积 < STAIN_SMALL × 列宽²）
#: 离最近的字主体块（面积 ≥ STAIN_BODY × 列宽²）超过 STAIN_FAR × 列宽就丢；离字近的小块（偏旁点、「氵」）不动。
STAIN_SMALL = 0.012
STAIN_BODY = 0.02
STAIN_FAR = 0.15


def drop_stain_specks(ink: np.ndarray, width: float) -> np.ndarray:
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    if n == 0:
        return ink
    objs = ndi.find_objects(lab)
    area = ndi.sum(ink, lab, range(1, n + 1))
    is_small = area < STAIN_SMALL * width * width
    small = np.flatnonzero(is_small) + 1
    body = np.flatnonzero((area >= STAIN_BODY * width * width) & ~is_small) + 1
    if not len(small) or not len(body):
        return ink
    bm = np.isin(lab, body)
    dist = ndi.distance_transform_edt(~bm)
    keep = np.ones(n + 1, bool)
    for i, o in zip(small, [objs[j - 1] for j in small]):
        m = lab[o] == i
        if float(dist[o][m].min()) > STAIN_FAR * width:
            keep[i] = False
    return keep[lab] & ink


def page_em(cols: list[tuple[np.ndarray, float]]) -> float | None:
    """全页孤立大字字身高的中位数；样本 < 3 返回 None。"""
    hs: list[int] = []
    for ink, width in cols:
        for y0, y1 in _bands(ink):
            x0, x1 = _xext(ink, y0, y1)
            w, h = x1 - x0, y1 - y0
            if w > 0.45 * width and 0.6 * w < h < 1.25 * w:
                hs.append(max(h, w))
    return float(np.median(hs)) if len(hs) >= 3 else None


# ── 带的分组与合并 ───────────────────────────────────────────────────────
def _compressed_runs(m: np.ndarray, bs: list[list[int]], em: float) -> dict[int, float]:
    """压扁密排段里的带 → 段字距。不在段里的带不出现在返回值里。"""
    pitch: dict[int, float] = {}
    i = 0
    while i < len(bs):
        j = i
        while j + 1 < len(bs) and bs[j + 1][0] - bs[j][1] < RUN_GAP * em:
            j += 1
        if j - i + 1 >= 3:
            hs, ok = [], []
            for k in range(i, j + 1):
                x0, x1 = _xext(m, bs[k][0], bs[k][1])
                w = max(1, x1 - x0)
                h = bs[k][1] - bs[k][0]
                hs.append(h)
                ok.append(0.35 <= h / w <= 0.7 and w > 0.5 * em)
            sel = np.array(hs, float)[np.array(ok)]
            if len(sel) >= 4 and sel.std() / sel.mean() < 0.35:
                p = float(np.median(sel))
                for k in range(i, j + 1):
                    if bs[k][1] - bs[k][0] >= 0.75 * p:
                        pitch[k] = p
        i = j + 1
    return pitch


def _is_side(box: tuple[int, int, int, int], em: float, col_x: tuple[int, int]) -> bool:
    """(y0, x0, y1, x1) 是不是偏右小字：整个在列中线右边、大小像个小字。"""
    h, w = box[2] - box[0], box[3] - box[1]
    mid = (col_x[0] + col_x[1]) / 2
    return (SIDE_MIN * em <= min(h, w) and max(h, w) <= SIDE_MAX * em
            and box[1] >= mid - 0.1 * em and (box[1] + box[3]) / 2 > mid)


def _merge_frags(m: np.ndarray, bs: list[list[int]], em: float) -> list[list[int]]:
    """碎块并字，每次并间隙最小的一对，直到没有可并的。"""
    bs = [list(b) for b in bs]
    while len(bs) > 1:
        best = None
        for i in range(len(bs) - 1):
            a, b = bs[i], bs[i + 1]
            gap = b[0] - a[1]
            x0, x1 = _xext(m, a[0], b[1])
            if gap < RUN_GAP * em and b[1] - a[0] <= FRAG_MAX_ASPECT * max(x1 - x0, 0.5 * em):
                if best is None or gap < best[0]:
                    best = (gap, i)
        if best is None:
            break
        i = best[1]
        bs[i] = [bs[i][0], bs[i + 1][1]]
        del bs[i + 1]
    return bs


def _split_lr(band: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """一条带找左右分栏：中线附近墨最少的竖缝够干净，就按连通体质心分两侧。"""
    x0, x1 = _xext(band)
    w, h = x1 - x0, band.shape[0]
    if w <= 0:
        return None
    prof = band.sum(0)
    lo, hi = x0 + int(0.3 * w), x0 + int(0.7 * w)
    if hi <= lo:
        return None
    xs = lo + int(np.argmin(prof[lo:hi]))
    if prof[xs] > LR_GAP_INK * h:
        return None
    lab, n = ndi.label(band, structure=np.ones((3, 3)))
    if n < 2:
        return None
    right, left = np.zeros_like(band), np.zeros_like(band)
    for i, (_, cx) in enumerate(ndi.center_of_mass(band, lab, range(1, n + 1)), 1):
        (right if cx >= xs else left)[lab == i] = True
    tot = band.sum()
    if right.sum() < LR_SIDE_MIN * tot or left.sum() < LR_SIDE_MIN * tot:
        return None
    return right, left


def _split_side_small(band: np.ndarray, em: float, col_x: tuple[int, int],
                      chen: float) -> list[np.ndarray] | None:
    """一条带里有偏右小字粘着上下邻字（写本的「臣」斜贴在官衔末字右下、人名首字右上）。

    连通体按质心 y 排开，取连续的一组当小字：并框是偏右小字（`_is_side`）、上缘在全页「臣」行
    （`chen`，带内坐标）±CHEN_TOL×em 内，且大半露在上下两侧的字外、露出的几行左边没有墨，就按连通体
    把带分成 上｜小字｜下 几段（自上而下返回；上下段可以还有几个字，回 `_seg_mask` 接着切）。刻本的「臣」自占一行，带本来就断开，走不到这里。"""
    lab, n = ndi.label(band, structure=np.ones((3, 3)))
    if n < 2:
        return None
    objs = ndi.find_objects(lab)
    order = sorted(range(n), key=lambda i: (objs[i][0].start + objs[i][0].stop) / 2)

    def box(ids):
        return (min(objs[i][0].start for i in ids), min(objs[i][1].start for i in ids),
                max(objs[i][0].stop for i in ids), max(objs[i][1].stop for i in ids))

    def clear(side, ids):
        # 小字只斜贴着邻字、大半露在它上下；整个落在邻字高度里的是字的右半边（「桐」的「同」）
        if not ids:
            return True
        b = box(ids)
        return min(side[2], b[2]) - max(side[0], b[0]) <= SIDE_OVERLAP * (side[2] - side[0])

    for k1 in range(n):
        for k2 in range(k1 + 1, n + 1):
            if k2 - k1 == n:
                continue
            up, mid, dn = order[:k1], order[k1:k2], order[k2:]
            side = box(mid)
            if not (_is_side(side, em, col_x) and abs(side[0] - chen) <= CHEN_TOL * em
                    and clear(side, up) and clear(side, dn)):
                continue
            # 露出来的那几行，小字左边得是空的：雙行小注的右行、「部」的「阝」左边都有字
            rows = np.ones(side[2] - side[0], bool)
            for ids in (up, dn):
                if ids:
                    b = box(ids)
                    rows[max(0, b[0] - side[0]):max(0, b[2] - side[0])] = False
            if band[side[0]:side[2]][rows, :side[1]].sum() <= 0.02 * rows.sum() * (side[3] - side[1]):
                parts = []
                for ids in (up, mid, dn):
                    if ids:
                        part = np.zeros_like(band)
                        for i in ids:
                            part[lab == i + 1] = True
                        parts.append(part)
                return parts
    return None


def _pair_split(band: np.ndarray, em: float) -> tuple[np.ndarray, np.ndarray] | None:
    """一条带是不是「左右两个方字」：能分栏，且两侧各自近方、宽 ≥ 0.25em。"""
    sp = _split_lr(band)
    if sp is None:
        return None
    for side in sp:
        ys = np.flatnonzero(side.any(1))
        x0, x1 = _xext(side)
        h, w = (ys[-1] - ys[0] + 1) if len(ys) else 0, x1 - x0
        if w < 0.25 * em or h / max(1, w) > PAIR_MAX_ASPECT:
            return None
    return sp


# ── 粘连密排的谷点切分 ────────────────────────────────────────────────────
def _run_pitch(sm: np.ndarray, base: float) -> float | None:
    """≥3 字长段的字距：投影自相关取够强（≥0.75 峰）的最小滞后，防 2 倍字距谐波。"""
    z = sm - sm.mean()
    ac = np.correlate(z, z, "full")[len(z) - 1:]
    lo, hi = int(0.4 * base), min(len(ac) - 1, int(1.4 * base))
    if hi <= lo or ac[0] <= 0:
        return None
    seg = ac[lo:hi]
    top = seg.max()
    peaks = [i for i in range(1, len(seg) - 1)
             if seg[i] >= seg[i - 1] and seg[i] >= seg[i + 1] and seg[i] >= 0.75 * top]
    lag = lo + (peaks[0] if peaks else int(np.argmax(seg)))
    return float(lag) if ac[lag] > 0.15 * ac[0] else None


def _valley_split(m: np.ndarray, y0: int, y1: int, em: float,
                  hint: float | None = None) -> list[tuple[int, int]]:
    """把 [y0,y1) 按投影谷点切成 k 段；k 由 hint / 自相关 / 方字先验定。"""
    x0, x1 = _xext(m, y0, y1)
    w, h = x1 - x0, y1 - y0
    prof = m[y0:y1].sum(1).astype(float)
    sm = np.convolve(prof, np.ones(5) / 5, mode="same")
    base = max(w, 0.5 * em)
    p_est = hint or (_run_pitch(sm, base) if h > 3 * base else None)
    ks = ([max(2, int(round(h / p_est)))] if p_est
          else range(max(2, int(h / (1.35 * base))), int(h / (0.4 * base)) + 2))
    best = None
    for k in ks:
        pitch = h / k
        lo, hi = int(0.6 * pitch), int(1.45 * pitch)
        if lo < 1:
            continue
        cur: dict[int, tuple[float, list[int]]] = {0: (0.0, [])}
        for _ in range(k - 1):
            nxt: dict[int, tuple[float, list[int]]] = {}
            for pos, (c, cuts) in cur.items():
                for q in range(pos + lo, min(h - lo, pos + hi) + 1):
                    cc = c + sm[q] / max(1.0, w) + 0.5 * ((q - pos - pitch) / pitch) ** 2
                    if q not in nxt or cc < nxt[q][0]:
                        nxt[q] = (cc, cuts + [q])
            # 剪枝：每 3px 只留最优，DP 状态数随段高线性而不是平方
            thin: dict[int, tuple[int, tuple[float, list[int]]]] = {}
            for q, v in nxt.items():
                if q // 3 not in thin or v[0] < thin[q // 3][1][0]:
                    thin[q // 3] = (q, v)
            cur = {q: v for q, v in thin.values()}
            if not cur:
                break
        fin = [(c + 0.5 * ((h - pos - pitch) / pitch) ** 2, cuts)
               for pos, (c, cuts) in cur.items() if lo <= h - pos <= hi]
        if not fin:
            continue
        c, cuts = min(fin)
        c = c / k + 0.6 * abs(np.log(pitch / (0.95 * base)))   # 字近方形先验
        if best is None or c < best[0]:
            best = (c, cuts)
    if best is None:
        return [(y0, y1)]
    ys = [0] + best[1] + [h]
    return [(y0 + a, y0 + b) for a, b in zip(ys, ys[1:])]


def _full_square(t: list[int], em: float) -> bool:
    h, w = t[2] - t[0], t[3] - t[1]
    return 0.8 * em <= h <= 1.25 * em and 0.75 <= h / max(1, w) <= 1.3


# ── 递归主体 ─────────────────────────────────────────────────────────────
def _seg_mask(m: np.ndarray, em: float, depth: int = 0, chen: float | None = None) -> list[RosterItem]:
    out: list[RosterItem] = []
    col_x = _xext(m)
    bs = _bands(m)
    pitch = _compressed_runs(m, bs, em)
    # 压扁密排段的带原样保留（带着段字距）；其余带按段落成组各自并碎块
    groups: list[tuple[list[int], float | None]] = []
    buf: list[list[int]] = []
    for i, b in enumerate(bs):
        if i in pitch:
            groups += [(x, None) for x in _merge_frags(m, buf, em)]
            buf = []
            groups.append((b, pitch[i]))
        else:
            buf.append(b)
    groups += [(x, None) for x in _merge_frags(m, buf, em)]

    # 相位对齐的雙行：每条带里左右各一个小字，带本身不比一字高、上面的「高带分栏」不触发。
    # 连续 ≥ PAIR_RUN 条带都能分成两侧方字（不是「林」「鮑」那种窄偏旁）才认，单条不认。
    pair_sides = [(_pair_split(m[g[0][0]:g[0][1]], em) if depth == 0 else None) for g in groups]
    pair_run = [False] * len(groups)
    i = 0
    while i < len(groups):
        j = i
        while (j < len(groups) and pair_sides[j] is not None
               and (j == i or groups[j][0][0] - groups[j - 1][0][1] < RUN_GAP * em)):
            j += 1
        if j - i >= PAIR_RUN:
            for k in range(i, j):
                pair_run[k] = True
        i = max(j, i + 1)
    k = 0
    while k < len(groups):
        if pair_run[k]:
            right_items: list[RosterItem] = []
            left_items: list[RosterItem] = []
            while k < len(groups) and pair_run[k]:
                (y0, y1), _ = groups[k]
                for side, bucket in zip(pair_sides[k], (right_items, left_items)):
                    t = _tight(side, 0, y1 - y0)
                    if t is not None:
                        bucket.append(RosterItem(y0 + t[0], t[1], y0 + t[2], t[3]))
                k += 1
            for it in right_items:
                it.kind = "jiazhu_a"
            for it in left_items:
                it.kind = "jiazhu_b"
            out += right_items + left_items
            continue
        (y0, y1), hint = groups[k]
        k += 1
        h = y1 - y0
        x0, x1 = _xext(m, y0, y1)
        w = x1 - x0
        if depth == 0 and chen is not None and hint is None and h > SIDE_MIN_H * em:
            sp = _split_side_small(m[y0:y1], em, col_x, chen - y0)
            if sp is not None:
                for part in sp:
                    pm = np.zeros_like(m)
                    pm[y0:y1] = part
                    out += _seg_mask(pm, em, depth + 1)
                continue
        if depth == 0 and h > LR_MIN_H * em:
            sp = _split_lr(m[y0:y1])
            if sp is not None:
                rm, lm = np.zeros_like(m), np.zeros_like(m)
                rm[y0:y1], lm[y0:y1] = sp
                rx, lx = _xext(rm), _xext(lm)
                right = _seg_mask(rm, min(em, 0.95 * (rx[1] - rx[0])), depth + 1)
                left = _seg_mask(lm, min(em, 0.95 * (lx[1] - lx[0])), depth + 1)
                # 「臣」贴官衔末字：一侧只有它一个字。两侧都 ≥2 字就是雙行——字号不一定小
                # （vol01 p89 有中号字的雙行），不能拿字宽判
                if min(len(right), len(left)) >= 2:
                    # 两个左右结构大字上下相触（后汉书 01:102:4「許」「楊」）会被竖缝沿偏旁劈开并切碎出细竖条
                    # （午竖 13×63px）及 dense_guess 碎块；仅在分栏结果同时含细竖条与 dense_guess、且整宽谷点切分
                    # 能干净切出 ≥2 个正常方字时退回整宽切分，不碰真雙行小注。
                    has_sliver = any((it.x1 - it.x0) < 0.35 * (it.y1 - it.y0) for it in right + left)
                    if has_sliver and any(it.dense_guess for it in right + left):
                        spans_full = _valley_split(m, y0, y1, em)
                        boxes_full = [t for t in (_tight(m, a, b) for a, b in spans_full) if t is not None]
                        if len(boxes_full) >= 2 and all(_full_square(t, em) for t in boxes_full):
                            for t in boxes_full:
                                out.append(RosterItem(t[0], t[1], t[2], t[3], "char", False))
                            continue
                    for it in right:
                        it.kind = "jiazhu_a"
                    for it in left:
                        it.kind = "jiazhu_b"
                    out += right + left                          # 雙行：右行读完再读左行
                else:
                    out += sorted(right + left, key=lambda it: it.y0)
                continue
        if hint is not None:
            spans = _valley_split(m, y0, y1, em, hint) if h > 1.5 * hint else [(y0, y1)]
            guess = len(spans) > 1
        elif h > DENSE_H * max(w, 0.85 * em):
            spans = _valley_split(m, y0, y1, em)
            guess = True
        else:
            spans, guess = [(y0, y1)], False
        boxes = [t for t in (_tight(m, a, b) for a, b in spans) if t is not None]
        if guess and all(_full_square(t, em) for t in boxes):
            guess = False                 # 切出来的每块都是正常字号的方字（多是两字人名粘连），不算推的
        for t in boxes:
            out.append(RosterItem(t[0], t[1], t[2], t[3], "char", guess))
    return out


def _drop_isolated_specks(items: list[RosterItem], em: float) -> list[RosterItem]:
    """字距拉开的官衔段里，两字之间常有扫描墨点/短划（vol01 p103、p117 实测 38×22、40×12）。"""
    keep: list[RosterItem] = []
    for i, it in enumerate(items):
        if it.kind == "char" and max(it.y1 - it.y0, it.x1 - it.x0) < ISOLATED_SMALL * em:
            gap_up = it.y0 - items[i - 1].y1 if i > 0 else it.y0
            gap_dn = items[i + 1].y0 - it.y1 if i + 1 < len(items) else float("inf")
            if max(gap_up, gap_dn) >= ISOLATED_GAP * em:
                continue
        keep.append(it)
    return keep


def _drop_edge_bars(items: list[RosterItem], em: float, h_img: int) -> list[RosterItem]:
    """列图上下 EDGE_ZONE 内扁平的块是版框横条残段（写本框线粗细不匀、断续，`_clear_edge_bars` 按整行
    横跨认不全），不是字；「一」也扁，但不会贴着列端。"""
    zone = EDGE_ZONE * h_img
    return [it for it in items
            if not (it.y1 - it.y0 < EDGE_BAR_H * em and it.x1 - it.x0 > 2 * (it.y1 - it.y0)
                    and (it.y0 < zone or it.y1 > h_img - zone))]


def _column_flags(items: list[RosterItem]) -> list[str]:
    flags: list[str] = []
    if any(it.dense_guess for it in items):
        flags.append("roster_dense_guess")
    if any(it.kind != "char" for it in items):
        flags.append("roster_jiazhu")         # 雙行列：两行相位不齐、字小，vol01 只有 7 列，一律交人核
    body = [it for it in items if it.kind == "char"]
    if any(b.y0 < a.y1 for a, b in zip(body, body[1:])):
        flags.append("roster_overlap")        # 相邻两字 y 有重叠（多是「臣」贴着官衔末字），Step4 满宽裁会互相带墨
    if any(it.glyph is not None for it in items):
        flags.append("roster_glyph_refined")  # 有密排段按字形库重切过（books/shiji_wyg/roster_glyph）
    return flags


def segment_roster_column(ink: np.ndarray, em: float, chen: float | None = None, single_row: bool = False) -> RosterColumn:
    """一列（已 prepare 过的墨 mask）→ 读序排好的字。给了全页「臣」行 `chen`，再拆贴着邻字的偏右小字。"""
    # single_row：单行题名列（汉书 p2 作者行/职衔行），不认雙行配对、左右分栏、偏右小字（depth>0 时这三支都关）
    items = [it for it in _seg_mask(ink, em, depth=1 if single_row else 0, chen=chen)
             if max(it.y1 - it.y0, it.x1 - it.x0) >= SPECK * em]
    items = _drop_isolated_specks(items, em)
    items = _drop_edge_bars(items, em, ink.shape[0])
    return RosterColumn(items=items, em=em, flags=_column_flags(items))


def _chen_row(cols: list[RosterColumn], prepared: list[tuple[np.ndarray, float]],
              xs: list[float], em: float) -> float | None:
    """全页「臣」行：各列第一个「偏右小字」（宽 < 0.6em、中心在列右 45%、位于列下 60%）y 的中位数。"""
    ys: list[int] = []
    for rc, (ink, width), x0 in zip(cols, prepared, xs):
        h = ink.shape[0]
        for it in rc.items:
            if (it.kind == "char" and it.x1 - it.x0 < 0.6 * em
                    and (it.x0 + it.x1) / 2 > x0 + 0.55 * width and it.y0 > 0.4 * h):
                ys.append(it.y0)
                break
    return float(np.median(ys)) if ys else None


def _glyph_refine(rc: RosterColumn, ink: np.ndarray, chen_row: float, scorer) -> None:
    """官衔区（「臣」行以上）≥ RUN_MIN_EM 的连续密排段按字形库重切，就地改 rc。雙行列不碰。

    只修「疑似两字合一」的段：段内几何切出的片至少 MERGED_MIN 个比一字高（> MERGED_H × em），
    或带 dense_guess。正常字号段几何本来就切对了，交给库反而会把上下结构字劈开
    （正→一止、主→一上、走→一史，vol01 p89/119/95 实测）；单个高块多半是字下挂了墨点（p119「部」）。
    采纳闸：库切法的片平均相似度要比几何切法高 ACCEPT_GAIN。整段切而不是逐片切——逐片切实测更差
    （段内正常字给 DP 当字距参照）。"""
    from .roster_glyph import ACCEPT_GAIN, MERGED_H, MERGED_MIN, RUN_GAP_EM, RUN_MIN_EM, glyph_dp
    em = rc.em
    if any(it.kind != "char" for it in rc.items):
        return
    runs: list[list[int]] = []
    for b in _bands(ink):
        if runs and b[0] - runs[-1][1] < RUN_GAP_EM * em:
            runs[-1][1] = b[1]
        else:
            runs.append(list(b))
    items = list(rc.items)
    for a, b in runs:
        b = min(b, int(chen_row - 0.15 * em))
        if b - a < RUN_MIN_EM * em:
            continue
        inside = [it for it in items if a <= (it.y0 + it.y1) / 2 <= b]
        if not inside:
            continue
        b = max(b, max(it.y1 for it in inside))          # 被截线切到的格整格纳入，免得半格重切
        n_tall = sum(it.y1 - it.y0 > MERGED_H * em for it in inside)
        if n_tall < MERGED_MIN and not any(it.dense_guess for it in inside):
            continue
        x0, x1 = min(it.x0 for it in inside), max(it.x1 for it in inside)
        segs = glyph_dp(ink, a, b, x0, x1, scorer)
        if not segs:
            continue
        geo = scorer.best([ink[it.y0:it.y1, x0:x1] for it in inside])
        if np.mean([s for *_, s in segs]) - np.mean([s for s, _ in geo]) < ACCEPT_GAIN:
            continue
        sub = np.zeros_like(ink)
        sub[:, x0:x1] = ink[:, x0:x1]
        new = []
        for y0, y1, ch, _sim in segs:
            t = _tight(sub, y0, y1)
            if t is not None:
                new.append(RosterItem(t[0], t[1], t[2], t[3], "char", False, ch))
        k = items.index(inside[0])
        items = items[:k] + new + [it for it in items[k:] if it not in inside]
    rc.items = items
    rc.flags = _column_flags(items)


def segment_roster_page(cols: list[tuple[np.ndarray, tuple[float, float] | None]],
                        ink_threshold: int = 128, scorer=None,
                        refs: list[str | None] | None = None,
                        drops: list | None = None,
                        top_dash: bool = False, frag_fix: bool = False, dense_refit: bool = False, title_dp: bool = False,
                        title_dp_guard: bool = False, em_fixed: float | None = None, stain_clean: bool = False) -> list[RosterColumn]:
    """整页：先量全页 em，再逐列切。cols = [(列图灰度, content_x)]。
    `top_dash`：见 `_strip_rules`（缺省关，关时逐字节同旧）。

    给了 `scorer`（`roster_glyph.GlyphScorer`）就再把官衔区的连续密排段按本书字形库重切
    （overview#450：p90 类压扁粘连字，几何数不准字数）。"""
    prepared = [(_strip_rules(ink, top_dash), w) for ink, w in (prepare(g, cx, ink_threshold) for g, cx in cols)]
    if stain_clean:
        prepared = [(drop_stain_specks(ink, w), w) for ink, w in prepared]
    em_page = em_fixed or page_em(prepared)
    ems = [em_page or 0.65 * width for _ink, width in prepared]
    out = [segment_roster_column(ink, em, single_row=bool(em_fixed)) for (ink, _w), em in zip(prepared, ems)]
    if not out:
        return out
    xs = [float(cx[0]) if cx is not None else 0.0 for _, cx in cols]
    chen = _chen_row(out, prepared, xs, em_page or out[0].em)
    if chen is not None:
        # 第二遍：写本的「臣」斜贴邻字、和官衔末字或人名首字粘成一带（史記文淵閣本职名页），
        # 第一遍从自成一带的「臣」量出全页臣行，再按它把贴着的拆出来
        out = [segment_roster_column(ink, em, chen, single_row=bool(em_fixed)) for (ink, _w), em in zip(prepared, ems)]
    if scorer is not None and chen is not None:
        for rc, (ink, _w) in zip(out, prepared):
            _glyph_refine(rc, ink, chen, scorer)
    if refs is not None:
        # 整理本这一列的官衔／人名字数已知：几何切出的字数不符时按它重切（见本模块「按整理本字数重切」一节）。
        # refs 与 cols 逐个对应（None＝不知道）。
        # drops：每列一个判据（落在印里的块），重切前先丢，印文笔画不算字
        for rc, drop in zip(out, drops or []):
            if drop is not None:
                rc.items = [it for it in rc.items if not drop(it)]
        for rc, (ink, _w), ref, em in zip(out, prepared, refs, ems):
            if ref is not None:
                refit_column(rc, ink, ref, chen_row=chen, em=em, frag_fix=frag_fix, dense_refit=dense_refit, title_dp=title_dp,
                           title_dp_guard=title_dp_guard, width=_w)
    return out


# ═══ 按整理本字数重切（史記文淵閣本，2026-10-30）═══════════════════════════════
# 职名页按整理本字数重切（史記文淵閣本，2026-10-30）。
# 
# 为什么要整理本参与
# ------------------
# 写本职名页大量列是官衔密排：字压到半格高、一个挨一个，几何上没有可靠的缝，
# `roster_segment` 只看墨迹会并字（日講官起居注 → 并成几块）或劈字。
# 整理本（殆知阁）这一列的官衔、「臣」、人名各几个字是确定的：
# `官衔(T 字) <臣|> 人名(M 字)`，空格只是版面间距，不占字。
# 
# 做法（只在几何切出的字数与整理本不符时才动，对的列一概不碰）
# ------------------------------------------------------------
# 1. 解析整理本这一行：官衔 T 字、人名 M 字；有「字位過密」占位的行不用（整理本自己没字）。
# 2. 在几何结果里认「臣」：人名前面那个偏右小字。认不出就不动，交人核。
# 3. 人名区、官衔区各自按字数 T/M 等分重切：墨量投影上走 DP，切点落在墨少处，
#    字高偏离均匀字距的罚平方（密排列字距基本一致，写本不匀处由墨缝吸附）。
# 4. 重切后的每块取墨的紧外框；列标 `roster_ref_refit`。

PLACEHOLDER = "字位過密"
SMOOTH = 5            # 投影平滑窗（px）
LEN_LO, LEN_HI = 0.55, 1.6   # 每段长占均匀字距的允许范围
SEAM_W = 1.0          # 切点处墨量的权重（投影归一到 0–1）
LEN_W = 2.0           # 段长偏离均匀字距的罚权重
CHEN_MAX_W = 0.62     # 「臣」宽 ≤ 此 × 列墨宽，且偏右


def parse_ref(line: str) -> list[int] | None:
    """整理本一行 → 各段字数 [官衔, 人名1, 人名2, …]（段与段之间各隔一个小字「臣」）；只有一段＝整列普通字。
    空行 → []（这一列不该有字）。有「字位過密」占位（整理本自己没录）→ None。"""
    if PLACEHOLDER in line:
        return None
    clean = lambda s: re.sub(r"[\s　]", "", s)  # noqa: E731
    parts = [clean(x) for x in re.split(r"<臣\|>", line)]
    if any("<" in x for x in parts):
        return None
    if len(parts) == 1:
        return [len(parts[0])] if parts[0] else []
    if any(not x for x in parts[1:]):
        return None
    return [len(x) for x in parts]


def _profile(ink: np.ndarray, y0: int, y1: int) -> np.ndarray:
    prof = ink[y0:y1].sum(axis=1).astype(np.float64)
    if prof.max() > 0:
        prof /= prof.max()
    k = np.ones(SMOOTH) / SMOOTH
    return np.convolve(prof, k, mode="same")


def equal_cuts(prof: np.ndarray, n: int) -> list[int]:
    """把长 L 的投影分成 n 段：DP 选 n-1 个切点（相对位置），返回 n+1 个边界 [0, …, L]。"""
    L = len(prof)
    if n <= 1:
        return [0, L]
    L0 = L / n
    lo, hi = max(1, int(LEN_LO * L0)), max(2, int(LEN_HI * L0))
    INF = 1e18
    # best[k][y]：前 k 段恰好在 y 处结束的最小代价
    best = np.full((n + 1, L + 1), INF)
    back = np.zeros((n + 1, L + 1), dtype=np.int32)
    best[0, 0] = 0.0
    seam = np.concatenate([prof, [0.0]])
    for k in range(1, n + 1):
        for y in range(k * lo, min(L, k * hi) + 1):
            a, b = max(0, y - hi), y - lo
            if b < a:
                continue
            prev = best[k - 1, a:b + 1]
            lens = y - np.arange(a, b + 1)
            cost = prev + LEN_W * ((lens - L0) / L0) ** 2
            j = int(np.argmin(cost))
            c = cost[j]
            if c >= INF:
                continue
            best[k, y] = c + (SEAM_W * seam[y] if k < n else 0.0)
            back[k, y] = a + j
    if best[n, L] >= INF:
        return [int(round(i * L0)) for i in range(n + 1)]
    cuts = [L]
    y = L
    for k in range(n, 0, -1):
        y = int(back[k, y])
        cuts.append(y)
    return cuts[::-1]


#: 题署列等分切点挪到字间白缝（k24，2026-11-17，SJ r77）：在切点上下 VALLEY_WIN × 均匀字距内找（近乎）白行
#: （墨点 ≤ VALLEY_WHITE），原位墨点比它多 VALLEY_MIN_GAIN 以上才挪，挪到离原位最近那段白行的正中。
#: 只认白行、不认「墨最少的行」：字字相粘的密排题署（01:107:7 列傳第四）墨最少处常在字内，挪过去反而劈字。
VALLEY_WIN = 0.3
VALLEY_MIN_GAIN = 3
VALLEY_WHITE = 2


def valley_snap(row_ink: np.ndarray, cuts: list[int]) -> list[int]:
    """`equal_cuts` 的切点（[0, …, L]）逐条挪到附近字间白缝，首尾不动、次序不乱；附近没有白行就不动。

    题署列（「史記卷N」「宋中郎外兵曹參軍裴駰集解」）字距不匀、中间常有大段空白，
    等分 DP 的段长罚把切点拉在字腰上（01:43:5 偏 42 像素、21:2:4、30:2:7，r76 审计）；
    这里只在切点附近找更白的行，不改段数。"""
    n = len(cuts) - 1
    L = cuts[-1]
    if n <= 1 or L <= 0:
        return cuts
    w = max(1, int(VALLEY_WIN * L / n))
    out = list(cuts)
    for i in range(1, n):
        c = cuts[i]
        lo = max(out[i - 1] + 1, c - w)
        hi = min(cuts[i + 1] - 1, c + w)
        if hi <= lo or not 0 <= c < L:
            continue
        win = row_ink[lo:hi + 1]
        if int(row_ink[min(c, L - 1)]) - VALLEY_WHITE < VALLEY_MIN_GAIN:
            continue
        rows = np.nonzero(win <= VALLEY_WHITE)[0] + lo
        if not len(rows):
            continue
        # 连成段，取离原位最近的一段的正中
        runs, a = [], rows[0]
        for p, q in zip(rows, rows[1:]):
            if q != p + 1:
                runs.append((a, p))
                a = q
        runs.append((a, rows[-1]))
        a, b = min(runs, key=lambda r: 0 if r[0] <= c <= r[1] else min(abs(r[0] - c), abs(r[1] - c)))
        out[i] = int((a + b + 1) // 2)
    return out


def _tight_item(ink: np.ndarray, y0: int, y1: int) -> RosterItem | None:
    sub = ink[y0:y1]
    ys, xs = np.nonzero(sub)
    if not len(ys):
        return None
    return RosterItem(y0=int(y0 + ys.min()), x0=int(xs.min()), y1=int(y0 + ys.max() + 1),
                      x1=int(xs.max() + 1))


def _resplit(ink: np.ndarray, y0: int, y1: int, n: int, valley: bool = False) -> list[RosterItem] | None:
    if y1 - y0 < n * 4:
        return None
    cuts = equal_cuts(_profile(ink, y0, y1), n)
    if valley:
        cuts = valley_snap(ink[y0:y1].sum(axis=1).astype(np.int64), cuts)
    out = [_tight_item(ink, y0 + a, y0 + b) for a, b in zip(cuts, cuts[1:])]
    return None if any(it is None for it in out) else out  # type: ignore[return-value]


def _small_right(it: RosterItem, cx: float, width: float) -> bool:
    return it.kind == "char" and it.x1 - it.x0 <= CHEN_MAX_W * width and (it.x0 + it.x1) / 2 > cx


def _find_chens(items: list[RosterItem], k: int, n_last: int, chen_row: float | None,
                em: float | None, ink: np.ndarray) -> list[RosterItem] | None:
    """列里的 k 个「臣」（读序）。偏右小字恰好 k 个就用它们；k=1 时先看人名前那个，
    再退到全页臣行处补一块（写本「臣」常和邻字粘成一块）。"""
    xs0 = min(it.x0 for it in items)
    xs1 = max(it.x1 for it in items)
    width = xs1 - xs0
    cx = xs0 + 0.5 * width
    cand = [it for it in items if _small_right(it, cx, width)]
    if k == 1 and len(items) > n_last and _small_right(items[-n_last - 1], cx, width):
        return [items[-n_last - 1]]
    if len(cand) == k:
        return cand
    if k == 1 and chen_row is not None and em is not None:
        got = _tight_item(ink, int(chen_row), int(chen_row + 0.75 * em))
        return [got] if got is not None else None
    hs = sorted(it.y1 - it.y0 for it in items)
    em_col = min(em or width, hs[len(hs) // 2])    # 职名页字比正文小，臣段高度按本列字高量
    return _chen_bands(ink, min(it.y0 for it in items), max(it.y1 for it in items), k, xs0, int(cx), em_col)


def _chen_bands(ink: np.ndarray, y0: int, y1: int, k: int, xl: int, xm: int, em: float) -> list[RosterItem] | None:
    """臣和上下字粘成一块时：小字「臣」靠右，它那几行左半边没墨。取左空右有、高 ≥ 0.3 字的行段，最长的 k 段（读序）。"""
    left = ink[y0:y1, xl:xm].sum(axis=1)
    right = ink[y0:y1, xm:].sum(axis=1)
    on = (left <= 2) & (right > 0)
    runs, start = [], None
    for i, v in enumerate([*on, False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= 0.3 * em:
                runs.append((start, i))
            start = None
    if len(runs) < k:
        return None
    runs = sorted(sorted(runs, key=lambda r: r[0] - r[1])[:k])
    out = [_tight_item(ink, y0 + a, y0 + b) for a, b in runs]
    return None if any(it is None for it in out) else out  # type: ignore[return-value]


def _strip_rules(ink: np.ndarray, top_dash: bool = False) -> np.ndarray:
    """抹掉列图两端的横向框线：列底边框常被当成末字的一部分。`prepare` 去竖线后横线断成几截斜碎片，
    所以从列的两头往里，把上下被空行隔开、不过 8 行高、宽是高 6 倍以上的薄片抹掉，碰到第一块不是薄片的墨就停
    （只抹两头，正文里的「一」不碰）。

    `top_dash`（书级开关 `roster_top_dash`，2026-11-02）：目錄页题列顶上的上版框常只剩一小截断续的墨（实测 13×6、
    宽不到高的 6 倍，上面的薄片判据抹不掉），与首字隔着一段空白，几何切会把它并进首字、整列格位上移。
    开了以后，列图上端 EDGE_ZONE 内、高 ≤ 8 行、与下一块墨隔 ≥ 12 行的第一块墨也当框线残段抹掉。"""
    rows = ink.any(axis=1)
    runs, y, h = [], 0, len(ink)
    while y < h:
        if rows[y]:
            a = y
            while y < h and rows[y]:
                y += 1
            runs.append((a, y))
        y += 1

    def thin(r):
        xs = np.nonzero(ink[r[0]:r[1]].any(axis=0))[0]
        return r[1] - r[0] <= 8 and xs[-1] - xs[0] + 1 >= 6 * (r[1] - r[0])

    kill = []
    for seq in (runs, runs[::-1]):
        for r in seq:
            if not thin(r):
                break
            kill.append(r)
    if top_dash:
        left = [r for r in runs if r not in kill]
        if left:
            r0 = left[0]
            nxt = left[1][0] if len(left) > 1 else None
            if (r0 == runs[0] and r0[1] <= EDGE_ZONE * h and r0[1] - r0[0] <= 8
                    and nxt is not None and nxt - r0[1] >= 12):
                kill.append(r0)
    if not kill:
        return ink
    out = ink.copy()
    for a, b in kill:
        out[a:b] = False
    return out


def refit_column(rc: RosterColumn, ink: np.ndarray, ref_line: str,
                 chen_row: float | None = None, em: float | None = None, frag_fix: bool = False,
                 dense_refit: bool = False, title_dp: bool = False, title_dp_guard: bool = False,
                 width: float | None = None) -> bool:
    """`_refit_column` 的外壳：题名 DP 开着时，整理本说是 6–9 字整列普通字、而列里被认成夹注半格的（职名行「漢蘭臺令史班固撰」
    把蘭劈成 jiazhu_a/b 四块，汉书 35 p184）：先按墨的几何带重建成 char 块再走原流程；没改成（返回 False）就原样还回。"""
    orig = None
    if title_dp:
        spec = parse_ref(ref_line)
        if width and spec and len(spec) == 1 and (_noise_cell_refit(rc, ink, spec[0], width)
                                                 or _stain_cell_refit(rc, ink, spec[0], width)):
            return True
        if (spec and len(spec) == 1 and TITLE_DP_MIN_N <= spec[0] <= TITLE_DP_MAX_N and rc.items
                and any(it.kind != "char" for it in rc.items)
                and all(it.kind in ("char", "jiazhu_a", "jiazhu_b") for it in rc.items)):
            top = min(it.y0 for it in rc.items)
            bottom = max(it.y1 for it in rc.items)
            m = _strip_rules(ink)[int(top):int(bottom)]
            blocks = [_tight_item(_strip_rules(ink), int(top) + a, int(top) + b) for a, b in _bands(m)]
            if blocks and all(b is not None for b in blocks):
                orig = (rc.items, list(rc.flags))
                rc.items = blocks  # type: ignore[assignment]
    ok = _refit_column(rc, ink, ref_line, chen_row, em, frag_fix, dense_refit, title_dp, title_dp_guard)
    if not ok and orig is not None:
        if len(rc.items) == spec[0]:      # 几何带正好 n 块、原流程没再动：块本身就是对的，当重切成功（去掉夹注误判）
            _mark_refit(rc)
            return True
        rc.items, rc.flags = orig
    return ok


def _noise_cell_refit(rc: RosterColumn, ink: np.ndarray, n: int, width: float) -> bool:
    """题名列（整理本一整段 6–9 字普通字）里有噪点格（印泥／污点切出的格，去斑后一点墨也没有）：
    噪点格占着名额，真字被挤并（汉书 07:2:3「漢蘭臺令史班固撰」：列首三块印泥斑点各成一格，史班、固撰各并一格）。
    按去斑后的墨带重建块，再用 `_fit_count` 凑成 n 块（少了劈最高的、多了并最矮的一对）；凑出的块每块有墨、
    格高离群不比原来多才用，否则原样不动。去斑后每格都有墨的列不碰。"""
    if not (TITLE_DP_MIN_N <= n <= NOISE_CELL_MAX_N and rc.items and all(it.kind == "char" for it in rc.items)):
        return False
    clean = drop_stain_specks(_strip_rules(ink), width)
    live = [it for it in rc.items if clean[int(it.y0):int(it.y1)].any()]
    if len(live) == len(rc.items) or not live:
        return False
    top, bottom = int(min(it.y0 for it in live)), int(max(it.y1 for it in live))
    raw = _strip_rules(ink)
    bands = [[top + a, top + b] for a, b in _bands(clean[top:bottom])]
    tol = max(2, int(NOISE_REGROW * width))
    hmed = float(np.median([b - a for a, b in bands])) if bands else 0.0
    for i, bd in enumerate(bands):            # 带在去斑图上找（噪点不成带），格界回原墨定：去斑会削掉字尾的点画（41:5「六」下半）
        if bd[1] - bd[0] >= NOISE_TRUNC * hmed:
            continue                          # 只补被削短的带（矮于中位的 NOISE_TRUNC 倍）；整字高的不动，免得把边上的印泥点吞进格（后汉书 26:141:3「宋」）
        lo = bands[i - 1][1] if i else top
        hi = bands[i + 1][0] if i + 1 < len(bands) else bottom
        y = bd[1]
        while y < hi:
            rows = np.nonzero(raw[y:min(y + tol, hi)].any(1))[0]
            if not len(rows):
                break
            y += int(rows[-1]) + 1
        bd[1] = min(y, bd[0] + int(NOISE_GROW_MAX * hmed)) if y - bd[0] > NOISE_GROW_MAX * hmed else y
        y = bd[0]
        while y > lo:
            y0 = max(lo, y - tol)
            rows = np.nonzero(raw[y0:y].any(1))[0]
            if not len(rows):
                break
            y = y0 + int(rows[0])
        bd[0] = y
    blocks = [_tight_item(clean, a, b) for a, b in bands]
    if not blocks or any(b is None for b in blocks):
        return False
    for bl, (a, b) in zip(blocks, bands):
        r = _tight_item(raw, a, b)
        if r is not None:
            bl.y0, bl.y1 = min(bl.y0, r.y0), max(bl.y1, r.y1)
    fit = _fit_count(clean, blocks, n)  # type: ignore[arg-type]
    if fit is None or len(fit) != n or any(not clean[int(it.y0):int(it.y1)].any() for it in fit):
        return False
    if _h_outliers(fit) > _h_outliers(rc.items):
        return False
    rc.items = fit
    _mark_refit(rc)
    return True


#: 大印盖着的题名列：圆形开运算（直径 STAIN_OPEN × 列宽）后还剩的墨算笔画芯，印泥斑点基本没有芯。
#: 一块的墨 ÷ 芯 ≥ STAIN_RATIO、且芯不到各块中位的 STAIN_CORE 倍＝整块印泥；按芯的带重切，带界放宽 STAIN_PAD × 列宽（补回被削的笔尖）。
STAIN_OPEN, STAIN_RATIO, STAIN_CORE, STAIN_PAD, STAIN_GAP = 0.047, 4.0, 0.5, 0.05, 0.08


def _stain_cell_refit(rc: RosterColumn, ink: np.ndarray, n: int, width: float) -> bool:
    """题名列里有一块全是印泥（点子密、连成片，`_noise_cell_refit` 的去斑去不干净）：占掉一个名额，末两字就并成一块
    （汉书 46、47、48、49、51、52 册 p2 第 3 列「漢蘭臺令史班固撰」，首块是印、「固撰」并一块）。按笔画芯的带重切成 n 块；
    带多于 n、要劈的带不够高、或劈出的块没有芯，都不动。「一」这种墨少的字墨全是芯，不会当成印泥。"""
    if not (TITLE_DP_MIN_N <= n <= TITLE_DP_MAX_N and len(rc.items) >= 3 and all(it.kind == "char" for it in rc.items)):
        return False
    raw = _strip_rules(ink)
    k = max(3, int(round(STAIN_OPEN * width)) | 1)
    r = k // 2
    yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
    core = ndi.binary_opening(raw, structure=yy * yy + xx * xx <= r * r + r // 2)

    def stains(spans: list[tuple[int, int]]) -> list[bool]:
        cs = [int(core[a:b].sum()) for a, b in spans]
        med = float(np.median(cs))
        return [c < STAIN_CORE * med and int(raw[a:b].sum()) >= STAIN_RATIO * max(c, 1) for c, (a, b) in zip(cs, spans)]
    if not any(stains([(int(it.y0), int(it.y1)) for it in rc.items])):
        return False
    bands = [(a, b) for a, b in _bands(core, max(1, int(STAIN_GAP * width)))]
    bands = [bd for bd, st in zip(bands, stains(bands)) if not st and core[bd[0]:bd[1]].sum() >= STAIN_SMALL * width * width]
    if not bands or len(bands) > n:
        return False
    hmed = float(np.median([b - a for a, b in bands]))
    if sum(b - a >= 1.35 * hmed for a, b in bands) < n - len(bands):       # 缺的字要能从并在一起的高带里劈出来
        return False
    fit = _fit_count(core, [_tight_item(core, a, b) for a, b in bands], n)  # type: ignore[misc]
    if fit is None or len(fit) != n:
        return False
    pad = int(STAIN_PAD * width)
    lim = [0] + [(p.y1 + q.y0) // 2 for p, q in zip(fit, fit[1:])] + [raw.shape[0]]
    for it, lo, hi in zip(fit, lim, lim[1:]):
        it.y0, it.y1 = max(lo, it.y0 - pad), min(hi, it.y1 + pad)
        it.x0, it.x1 = max(0, it.x0 - pad), min(raw.shape[1], it.x1 + pad)
    rc.items = fit
    _mark_refit(rc)
    return True


#: 列顶斜着的上版框残段（高过 `_strip_rules` 的 8 行，没抹掉）：高 ≤ TOP_RULE_H em、宽 ≥ TOP_RULE_ASPECT × 高、与下一块隔 ≥ TOP_RULE_GAP em。
TOP_RULE_H, TOP_RULE_ASPECT, TOP_RULE_GAP = 0.25, 3.0, 0.5


def _drop_top_rule(rc: RosterColumn, ref_line: str, em: float | None) -> bool:
    """列里比整理本多一块、第一块是贴着列顶的扁横条（上版框残段）时丢掉它（汉书 01:61:3「列傳第十四」）。首字是一二三的列不碰。"""
    its = sorted(rc.items, key=lambda it: it.y0)
    first = re.sub(r"[\s　]", "", ref_line)[:1]
    if not em or len(its) < 3 or first in set("一二三") | _FLAT_FREE:
        return False
    a, b = its[0], its[1]
    h = a.y1 - a.y0
    if not (a.y0 <= TOP_RULE_GAP * em and h <= TOP_RULE_H * em and a.x1 - a.x0 >= TOP_RULE_ASPECT * h and b.y0 - a.y1 >= TOP_RULE_GAP * em):
        return False
    rc.items = its[1:]
    return True


def _refit_column(rc: RosterColumn, ink: np.ndarray, ref_line: str,
                  chen_row: float | None = None, em: float | None = None, frag_fix: bool = False,
                  dense_refit: bool = False, title_dp: bool = False, title_dp_guard: bool = False) -> bool:
    """字数与整理本不符的列按整理本重切；返回是否改了。改不了（认不出臣、切不动）原样留着。
    `chen_row`：全页「臣」行 y（列图坐标）。列里没有自成一块的「臣」（和邻字粘住）时，
    按它在臣行处补一块「臣」，官衔、人名从两侧切。整理本说这一列空的，切出的东西（印章、墨污）全丢。"""
    spec = parse_ref(ref_line)
    if spec is None:
        return False
    if not spec:
        if not rc.items:
            return False
        rc.items = []
        rc.flags = ["roster_ref_empty"]
        return True
    if not rc.items:
        return False
    ink = _strip_rules(ink)
    if len(spec) == 1 and len(rc.items) == spec[0] + 1 and _drop_top_rule(rc, ref_line, em):
        if len(rc.items) == spec[0] and not any(it.dense_guess for it in rc.items):
            _mark_refit(rc)
            return True
    top = min(it.y0 for it in rc.items)
    bottom = max(it.y1 for it in rc.items)
    all_char = all(it.kind == "char" for it in rc.items)
    if len(spec) == 1:                          # 整列普通字：全列等分
        if len(rc.items) == spec[0] and all_char:
            if dense_refit and any(it.dense_guess for it in rc.items):
                # 字数碰巧对、但其中有「粘连密排带按段字距匀切」猜出来的块，且有块比整理本这一位的字小得多（碎块）：
                # 题名列「後漢書卷N」，後、漢、書上半聿粘成一带被匀切成两块，書下半「日」自成一块——五块对五字，
                # 其实是 後漢｜聿｜日｜卷｜三 错位（「書」被劈成上下两框，后汉书至少 15 册）。整理本字数已知，
                # 全列一次 DP 重切（段长近匀、切点落白缝；日这类字内空隙不会因为是白行就被当字缝，段长罚把它拉回）；
                # 重切后碎块变少才用，否则走原路（_fix_fragments）。没有碎块的密排列（字数、切点都对）不碰。
                chars = re.sub(r"[\s　]", "", ref_line)
                its = sorted(rc.items, key=lambda it: it.y0)
                if len(chars) == len(its):
                    if not em:
                        em = float(np.median([it.y1 - it.y0 for it in its]))
                    got = _resplit(ink, top, bottom, spec[0], valley=True)
                    if got is not None and _n_frag(chars, got, em) < _n_frag(chars, its, em):
                        rc.items = got
                        _mark_refit(rc)
                        return True
            if title_dp and _title_dp_refit(rc, ink, ref_line, top, bottom, title_dp_guard):
                return True
            if frag_fix and _fix_fragments(rc, ink, ref_line, em):
                return True
            return False
        got = _resplit(ink, top, bottom, spec[0], valley=True)
        if all_char and abs(len(rc.items) - spec[0]) == 1:
            # 几何块只差整理本一字（题署列 07:2:5、10:2:6：两字粘成一块或一字劈成两块）：再按块凑一版，
            # 切线压在几何块腰上的条数（`_cuts_in_blocks`）比等分少 FIT_MARGIN 条以上才用，否则照旧等分。题署列中间有大段空白（「學」与「士」之间）时
            # 等分会把后面每条线都切偏；字距匀的列（07:2:7，按块凑会劈错块，两版只差 1 条）等分本来就对（2026-11-06，A22 转来）
            seg = [t for t in (_tight_item(ink, it.y0, it.y1) for it in rc.items) if t is not None]
            fit = _fit_count(ink, seg, spec[0]) if len(seg) == len(rc.items) else None
            # 「按段字距匀切」猜出来的块（dense_guess）不是看墨切出来的，等分的线压在它腰上不算切坏字
            # （汉书 01:74:5「前漢書卷六十九」：前漢書卷粘成一带被猜成五块，等分切对了反而因为压着猜的块落选，書劈两格、六十并一格）
            geo = [t for t, it in zip(seg, rc.items) if not it.dense_guess] if len(seg) == len(rc.items) else seg
            if fit is not None and (got is None or _cuts_in_blocks(fit, geo) + FIT_MARGIN <= _cuts_in_blocks(got, geo)):
                got = fit
            elif (title_dp and fit is not None and got is not None and _cuts_in_blocks(fit, geo) <= _cuts_in_blocks(got, geo)
                  and _h_outliers(fit) < _h_outliers(got)):
                got = fit       # 题名列：等分版有超高／过矮格（臺劈两格、固撰并一格），按块凑的版没有，就用按块凑的（汉书 35 p64 职名行「漢蘭臺令史班固撰」）
        if title_dp and all_char and got is not None:
            chars_ = re.sub(r"[\s　]", "", ref_line)
            better = _title_dp_better(ink, top, bottom, chars_, got, title_dp_guard)
            if better is not None:
                got = better
        if got is None:
            return False
        rc.items = got
        _mark_refit(rc)
        return True
    k = len(spec) - 1
    if len(rc.items) == sum(spec) + k and all_char:
        return False
    chens = _find_chens(rc.items, k, spec[-1], chen_row, em, ink)
    if chens is None:
        return False
    # 段界：第一段从列顶到第一个臣，之后每段夹在两个臣之间，末段到列底。
    # 段内先用几何块（裁到段界内）：多了并最矮的相邻两块，少了劈最高的一块；一块没有才整段等分
    chen_ids = {id(c) for c in chens}
    new: list[RosterItem] = []
    for si, n in enumerate(spec):
        y0 = top if si == 0 else chens[si - 1].y1
        y1 = bottom if si == k else chens[si].y0
        seg = []
        for it in rc.items:
            if id(it) in chen_ids or not y0 <= (it.y0 + it.y1) / 2 <= y1 or it.kind != "char":
                continue
            t = _tight_item(ink, max(it.y0, y0), min(it.y1, y1))
            if t is not None:
                seg.append(t)
        seg = _fit_count(ink, seg, n) if seg else _resplit(ink, int(y0), int(y1), n)
        if seg is None:
            return False
        new.extend(seg)
        if si < k:
            new.append(chens[si])
    rc.items = new
    _mark_refit(rc)
    return True


#: 块数碰巧等于整理本字数、实则碎块并字的题署列（汉书 01 册 65:2「列傳第二十二」：「二」上横单成一块，下一块拿了「二」下横＋「十」，
#: 6 块对 6 字）：按整理本这一位的字估块高下限，低于下限的块当碎块，并进邻块后用 `_fit_count` 补回块数（劈最高的块）。
#: 一：不设限；二 ≥0.30 em；三 ≥0.40 em；其余字 ≥0.35 em。`roster_frag_fix`（缺省关）。
FRAG_MIN_EM = {"一": 0.0, "二": 0.30, "三": 0.40}
FRAG_MIN_DEFAULT = 0.35
_FLAT_FREE = set("一丨、。○〇")


#: 题名列 DP 重切（`roster_title_dp`）：字高期望系数（扁字矮），罚的是「块高偏离按字形期望的程度」。
_TITLE_H = {"一": 0.6, "二": 0.8, "三": 0.85}
TITLE_DP_LAM = 2.0
NOISE_CELL_MAX_N = 12                      # 噪点格重建管到 12 字（「趙尹韓張兩王列傳第四十六」12 字）；DP 本身仍只管 6–9 字
NOISE_TRUNC, NOISE_GROW_MAX = 0.8, 1.1      # 带矮于中位高 0.8 倍才补；补后不超过 1.1 倍
NOISE_REGROW = 0.2                         # 噪点格重建：带的上下沿回原墨延伸的容差（列宽比例）
TITLE_DP_MIN_N, TITLE_DP_MAX_N = 6, 9     # 只管 6–9 字的题名列（「後漢書卷三十六」7 字）：短列字高参差大、长列是正文，DP 的均高先验都不稳（册09 p111 「百官三」被并劈）
TITLE_DP_MARGIN = 0.15      # 新切法代价比现切法低这么多（占现切法代价）才采用


def _title_dp_cuts(ink: np.ndarray, top: int, bottom: int, chars: str):
    """整理本字数 n 已知的单段题名列：n 个块、n−1 条切线的 DP。代价＝切线处行墨（归一到列内最大行墨）＋
    LAM×(块高÷字形期望高−1)²；候选块高 0.4–1.8 倍期望。`書` 这类上下两截之间有白缝的字，段长罚把切线拉回字外。"""
    n = len(chars)
    if n < 3 or bottom - top < n * 6:
        return None
    rows = ink[top:bottom].sum(axis=1).astype(float)
    rows = np.convolve(rows, np.ones(3) / 3, "same")
    rows = rows / (rows.max() + 1e-9)
    fac = [_TITLE_H.get(c, 1.0) for c in chars]
    unit = (bottom - top) / sum(fac)
    L = bottom - top
    INF = 1e18
    f = np.full((n + 1, L + 1), INF)
    bp = np.zeros((n + 1, L + 1), dtype=int)
    f[0, 0] = 0.0
    for i in range(1, n + 1):
        exp = fac[i - 1] * unit
        lo_h, hi_h = max(2, int(0.4 * exp)), int(1.8 * exp) + 1
        for y in range(1, L + 1):
            if i == n and y != L:
                continue
            best, arg = INF, 0
            for x in range(max(0, y - hi_h), y - lo_h + 1):
                if f[i - 1, x] >= INF:
                    continue
                c = f[i - 1, x] + TITLE_DP_LAM * ((y - x) / exp - 1.0) ** 2 + (rows[y - 1] if y < L else 0.0)
                if c < best:
                    best, arg = c, x
            f[i, y], bp[i, y] = best, arg
    if f[n, L] >= INF:
        return None
    cuts, y = [L], L
    for i in range(n, 0, -1):
        y = int(bp[i, y])
        cuts.append(y)
    return [top + c for c in cuts[::-1]], float(f[n, L]), rows, fac, unit


def _title_cost(cuts: list[int], top: int, rows: np.ndarray, fac: list[float], unit: float) -> float:
    L = len(rows)
    tot = 0.0
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        exp = fac[i] * unit
        tot += TITLE_DP_LAM * ((b - a) / exp - 1.0) ** 2
        if i < len(fac) - 1:
            tot += rows[min(max(b - top - 1, 0), L - 1)]
    return tot


TITLE_DP_CUT_WORSE = 0.05   # 新切线处的行墨（归一）比现切法同序号切线高过这么多，就认为 DP 把线拉进了字身


def _worse_cut(cur: list[int], cuts: list[int], rows: np.ndarray, top: int) -> bool:
    L = len(rows)
    ink = lambda y: float(rows[min(max(y - top - 1, 0), L - 1)])
    return any(ink(n) > ink(o) + TITLE_DP_CUT_WORSE for o, n in zip(cur[1:-1], cuts[1:-1]))


def _title_dp_better(ink: np.ndarray, top: int, bottom: int, chars: str, its: list[RosterItem], guard: bool = False) -> list[RosterItem] | None:
    """`its`（现切法，块数＝字数）的块高偏离字形期望时给出 DP 重切的块，代价低 TITLE_DP_MARGIN 才给；没有更好的给 None。"""
    its = sorted(its, key=lambda it: it.y0)
    if len(chars) != len(its) or not TITLE_DP_MIN_N <= len(chars) <= TITLE_DP_MAX_N:
        return None
    got = _title_dp_cuts(ink, int(top), int(bottom), chars)
    if got is None:
        return None
    cuts, new_cost, rows, fac, unit = got
    cur = [int(its[0].y0)] + [int(round((a.y1 + b.y0) / 2)) for a, b in zip(its, its[1:])] + [int(its[-1].y1)]
    old_cost = _title_cost(cur, int(top), rows, fac, unit)
    if new_cost > old_cost * (1.0 - TITLE_DP_MARGIN):
        return None
    if guard and _worse_cut(cur, cuts, rows, int(top)):    # `title_dp_guard`（缺省关）
        return None             # DP 的等高先验把某条切线从白缝拉进了字身（史記 42 p82 「欽定四庫全書」：四本来就矮，线被拉到 412 切进字）：不换
    new = [_tight_item(ink, a, b) for a, b in zip(cuts, cuts[1:])]
    if any(it is None for it in new):
        return None
    if _h_outliers(new) > _h_outliers(its):
        return None             # DP 的均高先验不认间距不匀的行（职名「漢蘭臺令史班固撰」：臺劈两格、固撰并一格）：新切法格高离群更多就不换
    if all(abs(a.y0 - b.y0) <= 3 and abs(a.y1 - b.y1) <= 3 for a, b in zip(new, its)):
        return None             # 紧框后与现切法一样（只是白缝里的线挪了挪）：不算改
    return new  # type: ignore[return-value]


def _title_dp_refit(rc: RosterColumn, ink: np.ndarray, ref_line: str, top: int, bottom: int, guard: bool = False) -> bool:
    """字数对、不是 dense_guess 的题名列：块高偏离字形期望（書被劈成聿｜日）时用 DP 重切。"""
    chars = re.sub(r"[\s　]", "", ref_line)
    new = _title_dp_better(ink, top, bottom, chars, rc.items, guard)
    if new is None:
        return False
    rc.items = new
    _mark_refit(rc)
    return True


def _n_frag(chars: str, its: list[RosterItem], em: float) -> int:
    """比整理本这一位的字应有的最小块高还矮的块数（`_fix_fragments` 同一判据；一二三这类扁字有各自下限）。"""
    return sum(1 for c, it in zip(chars, sorted(its, key=lambda t: t.y0))
               if c not in _FLAT_FREE and (it.y1 - it.y0) < FRAG_MIN_EM.get(c, FRAG_MIN_DEFAULT) * em)


def _fix_fragments(rc: RosterColumn, ink: np.ndarray, ref_line: str, em: float | None) -> bool:
    chars = re.sub(r"[\s　]", "", ref_line)
    its = sorted(rc.items, key=lambda it: it.y0)
    if len(chars) != len(its) or len(its) < 3:
        return False
    if not em:
        em = float(np.median([it.y1 - it.y0 for it in its]))
    bad = [i for i, (c, it) in enumerate(zip(chars, its))
           if c not in _FLAT_FREE and (it.y1 - it.y0) < FRAG_MIN_EM.get(c, FRAG_MIN_DEFAULT) * em]
    if not bad:
        return False
    seg = list(its)
    for i in sorted(bad, reverse=True):         # 从后往前并，下标不乱
        j = i + 1 if i + 1 < len(seg) else i - 1
        a, b = sorted((i, j))
        x, y = seg[a], seg[b]
        seg[a:b + 1] = [RosterItem(y0=min(x.y0, y.y0), x0=min(x.x0, y.x0), y1=max(x.y1, y.y1), x1=max(x.x1, y.x1))]
    got = _fit_count(ink, seg, len(chars))
    if got is None or len(got) != len(chars):
        return False
    rc.items = got
    _mark_refit(rc)
    return True


#: 单段列按块凑数要比等分少压这么多条块腰才用（07:2:5 1 对 5 用；07:2:7 1 对 2、10:2:6 1 对 2 不用）
FIT_MARGIN = 2


#: 题名列格高离群：高于／低于本列（候选里的）中位格高这么多倍算离群（与 cut_gate 的格高偏离同口径 0.4–1.6）。
TITLE_H_OUT_LO, TITLE_H_OUT_HI = 0.4, 1.6


def _h_outliers(items: list[RosterItem]) -> int:
    """`items` 里格高不在 [0.4,1.6]×**自己**中位格高内的格数（各候选按自己的中位量，免得被另一版的离群块带偏）。"""
    hs = sorted(it.y1 - it.y0 for it in items)
    if not hs:
        return 0
    med = hs[len(hs) // 2]
    return sum(1 for h in hs if not TITLE_H_OUT_LO * med <= h <= TITLE_H_OUT_HI * med)


def _cuts_in_blocks(items: list[RosterItem], blocks: list[RosterItem]) -> int:
    """切线落在几何块中段（上下各留 20%）的条数：相邻两框中线压在某块字的腰上，就是把那块字切开了。"""
    its = sorted(items, key=lambda it: it.y0)
    n = 0
    for a, b in zip(its, its[1:]):
        y = (a.y1 + b.y0) / 2
        if any(bl.y0 + 0.2 * (bl.y1 - bl.y0) < y < bl.y1 - 0.2 * (bl.y1 - bl.y0) for bl in blocks):
            n += 1
    return n


def _fit_count(ink: np.ndarray, seg: list[RosterItem], n: int) -> list[RosterItem] | None:
    """几何块凑成 n 个：多了并相邻两块里合起来最矮的一对（写本官衔字常被横缝劈成上下两半），
    少了把最高的一块劈成两块（两字粘成一块）。"""
    seg = sorted(seg, key=lambda it: it.y0)
    while len(seg) > n:
        i = min(range(len(seg) - 1), key=lambda j: seg[j + 1].y1 - seg[j].y0)
        a, b = seg[i], seg[i + 1]
        seg[i:i + 2] = [RosterItem(y0=a.y0, x0=min(a.x0, b.x0), y1=max(a.y1, b.y1), x1=max(a.x1, b.x1))]
    while len(seg) < n:
        i = max(range(len(seg)), key=lambda j: seg[j].y1 - seg[j].y0)
        two = _resplit(ink, seg[i].y0, seg[i].y1, 2)
        if two is None:
            return None
        seg[i:i + 1] = two
    return seg


def _mark_refit(rc: RosterColumn) -> None:
    rc.flags = [f for f in rc.flags if f not in ("roster_jiazhu", "roster_dense_guess")]
    if "roster_ref_refit" not in rc.flags:
        rc.flags.append("roster_ref_refit")

def page_ref_lines(dz_dir: str | Path, pins_file: str | Path, book: str, page: int) -> dict[int, str] | None:
    """这一页在殆知阁源记录里的各列 → {列号: 整理本行}。列号 ＝ `no % ncol + 1`（史記一个半叶 8 列）；
    源记录里空的列给空串（这一列不该有字）。整理本行的写法同逐列本：正文照抄，小字「臣」记 `<臣|>`，
    别的小注两行文字照读序接上。钉位或源记录缺失返回 None（该页不做整理本重切）。"""
    head = _load_pins(str(pins_file)).get((str(book), int(page)))
    if not head:
        return None
    rid, _leaf, side = head.split()
    rec = _load_records(str(dz_dir)).get(rid)
    if rec is None or not isinstance(rec.get("cols"), list):
        return None
    ncol = int((rec.get("geom") or {}).get("ncol") or 8)
    side_i = int(side[1:])
    out = {c: "" for c in range(1, ncol + 1)}
    for c in rec["cols"]:
        if c["no"] // ncol != side_i:
            continue
        buf = []
        for r in c.get("runs", []):
            if r.get("t") == "text":
                buf.append(r.get("s", ""))
            elif r.get("t") == "note":
                txt = "".join(t for _o, t in r.get("r", [])) + "".join(t for _o, t in r.get("l", []))
                buf.append("<臣|>" if txt == "臣" else txt)
        out[c["no"] % ncol + 1] = "".join(buf)
    return out


_PINS_CACHE: dict[str, dict] = {}
_REC_CACHE: dict[str, dict] = {}


def _load_pins(path: str) -> dict[tuple[str, int], str]:
    if path not in _PINS_CACHE:
        out: dict[tuple[str, int], str] = {}
        for ln in Path(path).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                out[(str(r["book"]), int(r["page"]))] = str(r["head"]).strip()
        _PINS_CACHE[path] = out
    return _PINS_CACHE[path]


def _load_records(dz_dir: str) -> dict[str, dict]:
    if dz_dir not in _REC_CACHE:
        recs: dict[str, dict] = {}
        for f in sorted(Path(dz_dir).glob("[0-9][0-9][0-9][0-9].jsonl")):
            for ln in f.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    r = json.loads(ln)
                    recs[r["id"]] = r
        _REC_CACHE[dz_dir] = recs
    return _REC_CACHE[dz_dir]


# ═══ 卷端标题列（史記文淵閣本，2026-10-30）══════════════════════════════════════
# 每卷开头一页：欽定四庫全書／史記卷N／漢太史令司馬遷撰／宋中郎外兵曹參軍裴駰集解／唐國子博士…司馬貞索隱／
# 唐諸王侍讀率府長史張守節正義／X本紀第N。写本这些行字距不跟格网（「第二十二」挤成两格高，撰者行疏），
# 格网切把「首」「長」「讀」劈开、「兵」的两点分给下一格。这几列字数整理本里有，按职名页同一条路切
# （几何切 + 按整理本字数重切），壳见 `steps/row_segment._header_columns`。
_ANCHOR_RE = re.compile(r"^史[記訖紀][卷巻][一二三四五六七八九十百]+(上|中|下)?$")   # 参校本异写：巻、史訖、史紀
#: 卷题锚点的书名一段（书配置 `params.row_segment.roster_title_anchor`，正则片段，如汉书「前漢書」）；不写＝史記的 `_ANCHOR_RE`。
_ANCHOR_TAIL = r"[卷巻][一二三四五六七八九十百]+(上|中|下)?$"


def anchor_re(title: str | None = None) -> "re.Pattern[str]":
    """卷题锚点正则：`title`（书名正则片段）空＝史記缺省 `_ANCHOR_RE`；否则 `^(?:title)[卷巻]N(上|中|下)?$`。"""
    return re.compile(rf"^(?:{title}){_ANCHOR_TAIL}") if title else _ANCHOR_RE
_PIAN_RE = re.compile(r"[第苐][一二三四五六七八九十百]+(上|中|下)?$")
_HEADER_MAX = 20      # 题署列整理本字数上限（最长「唐國子博士𢎞文館學士司馬貞索隱」15 字）
_HEADER_SPAN = 6      # 卷题列后面最多几列还算题署（撰、集解、索隱、正義、篇名）
_SIKU = "欽定四庫全書"


def _norm(line: str | None) -> str:
    return re.sub(r"\s", "", line or "").replace("\u3000", "")


#: 题名列按列认全（`header_cols(loose=True)`，随 `row_segment.roster_title_dp`）：
#: ①卷末「<书名>卷N考證」题；②篇名行后接题材的写法（「志第一律歴上」「列傳第六十六循吏」「列傳第四十明帝八王」）；
#: ③不跟在卷题后的单独篇名行（卷中分志／分传的首叶只有篇名）。篇名行整行长度 ≤14、前面的修饰 ≤12 字（人名串「伏侯宋蔡馮趙牟韋列傳第十六」），
#: 后面的题材 ≤6 字；不含「<」。
_PIAN_LOOSE_RE = re.compile(r"^[^，。、；：<]{0,12}(志|列傳|本紀|紀|傳)[第苐][一二三四五六七八九十百]+(上|中|下)?[^，。、；：<第苐]{0,6}$")
_LOOSE_MAX = 14


def header_cols(refs: dict[int, str], anchor: str | None = None, loose: bool = False) -> set[int]:
    """这一页里卷端标题列的列号，按参校本位置认（不靠逐个异写的正则，切分根因台账 R001）。

    - 参校本整列为「欽定四庫全書」的列一律算（卷首叶、序首叶的首列）；
    - 锚点是参校本整列为「史記卷N」的列（含异写「巻」「史訖」「史紀」；卷端、卷末题都有）；别的书按 `anchor`（书名正则片段，
      书配置 `row_segment.roster_title_anchor`）认「<书名>卷N」；
    - 锚点往后连着的列，整列不空、不超过 20 字、不含「<」（小字「臣」记作 `<臣|>`），一直认到篇名列
      （以「第N／苐N」收尾）为止，最多 6 列；碰到空列、长列或下一个锚点就停；含「第N」却不以它收尾的
      （目录页「列傳第二十六刺客」）也停、不算。
    - `loose`（题名列按列认全，见上面 `_PIAN_LOOSE_RE`）：另认卷末「卷N考證」题列、篇名后接题材的行、不跟在锚点后的单独篇名行；
      卷末考證题后面不连着认（后面是考證正文）。
    不再用旧的整列正则 `_HEADER_RE` 兜底（太史公自序里以「…世家第N」收尾的正文列曾被它当题署切坏，42:69:8）。"""
    rx = anchor_re(anchor)
    t = {c: _norm(v) for c, v in refs.items()}
    out = {c for c, v in t.items() if v == _SIKU}
    anchors = sorted(c for c, v in t.items() if rx.match(v))
    if loose:
        # 卷末「<书名>卷N考證」：按锚点正则去掉末尾「考證」后再认；认下的只算它自己
        body = rx.pattern[:-1] if rx.pattern.endswith("$") else rx.pattern
        rx_kz = re.compile(body + r"(考[證证])$")
        out |= {c for c, v in t.items() if v and rx_kz.match(v)}
    for a in anchors:
        out.add(a)
        for c in range(a + 1, a + 1 + _HEADER_SPAN):
            v = t.get(c, "")
            if not v or len(v) > _HEADER_MAX or "<" in v or rx.match(v) or v == _SIKU:
                break
            if re.search(r"[第苐][一二三四五六七八九十百]", v) and not _PIAN_RE.search(v):
                if loose and len(v) <= _LOOSE_MAX and _PIAN_LOOSE_RE.match(v):
                    out.add(c)        # 篇名后接题材（志第一律歴上）：算篇名列，链到此为止
                break     # 目录页「列傳第二十六刺客」：第N 后还接人名，不是篇名列
            out.add(c)
            if _PIAN_RE.search(v):
                break
    if loose:
        # 不跟在锚点后的单独篇名行（卷中分志／分传首叶）
        out |= {c for c, v in t.items() if v and len(v) <= _LOOSE_MAX and _PIAN_LOOSE_RE.match(v)}
    return out
