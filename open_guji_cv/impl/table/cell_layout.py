"""表格一格切成字：先出候选框，判官挑，再看排法（2026-12-28，设计 doc/design/表格处理-CV1到4步.md 第 5.7 节）。

`lanes` 先定短行再切字，短行定错，一整行的字都错：整行横写的、居中大字两边夹小字的、上下两段排法不同的格，常这样坏。
这里反过来，分两步：

1. `candidates`：同一格按几种排法、几种字身各切一遍，再加上按空白连成的块，凑一池候选字框；判官（`one_char`）给每个框打分：
   框里是不是恰好一个字。`pick` 从池里挑一组互不相压、合起来得分最高的。
2. `arrange`：只看挑出来的框的位置和大小，定读序：居中大字、横写的整行、竖写的短行、上下分段。

坐标都在「拉直后的格图」里：左上原点，x 从左往右。长度是字身（em）的倍数。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..seg_block import Lane, best_split, gap_weight, is_chip, segment_block, split_line

SIZES = (1.5, 1.2, 1.0, 0.85, 0.7)      # 各种排法试这几倍字身
BIG = (1.4, 1.7, 2.1)              # 居中大字试这几倍
NEAR = (0.03, 0.07, 0.12, 0.18)    # 按空白连块：隔得不超过这么多字身的墨算一块
STACK, NEXT = 0.7, 0.4             # 逐刀试切：一叠至少这么多字身高；上下隔得不超过这么多字身的算一叠
STEP = 0.05                        # 每隔这么多字身试一刀
SHORT, TALL = 0.12, 1.2            # 切出来的字高在这个范围（「一」最矮）
BAR = (0.4, 0.8, 0.6, 0.5)          # 竖线残段：宽不超过、高至少这么多字身，高至少占格高这么多；左右这么多字身内没有别的墨
MAX_SIDE = 2.6                     # 比这么多字身还大的块不要
CLASH = 0.12                       # 两个候选框共有的墨超过小的那个的这么多，只能留一个
P_MIN = 0.15                       # 判官给到这么低的，不进挑选（一格全低时另说）
P_SURE, LEFT = 0.7, 0.05           # 挑出来的框里有低于这个分的、或剩下的墨超过这个比例，逐刀试切再挑一遍
MAX_NODES = 4000                   # 挑框时一组最多搜这么多步，超了用贪心的结果

Box = tuple[int, int, int, int]


@dataclass
class Row:
    """一条短行：`boxes` 按读序排。"""
    boxes: list[Box]
    dir: str = "v"                 # v 竖写 | h 横写
    big: bool = False              # 居中大字
    p: list[float] = field(default_factory=list)


# ───────── 1 候选 ─────────

def drop_bars(m: np.ndarray, em: float, high: int) -> np.ndarray:
    """去掉混进格里的竖线、版框残段：又窄又高，几乎顶天立地；很细的，左右没有别的墨挨着也算。`high`：格高。"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    keep = np.ones(n, bool)
    for i in range(1, n):
        x, y, w, h = (int(v) for v in st[i, :4])
        if h >= 0.9 * high and w <= 0.6 * em and h >= 2.5 * em:       # 顶天立地的黑条
            keep[i] = False
            continue
        if w > BAR[0] * em or h < BAR[1] * em or h < BAR[2] * high:
            continue
        side = m[y:y + h, max(0, x - int(BAR[3] * em)):x + w + int(BAR[3] * em)].sum() - (lab[y:y + h, x:x + w] == i).sum()
        keep[i] = not (h >= 0.9 * high and h >= 1.5 * em or w <= 0.15 * em and side <= 0.1 * st[i, 4])
    keep[0] = False
    return m if keep[1:].all() else keep[lab]


def _tight(m: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> Box | None:
    s = m[y0:y1, x0:x1]
    if not s.size:
        return None
    xs, ys = np.flatnonzero(s.any(0)), np.flatnonzero(s.any(1))
    return (x0 + int(xs[0]), y0 + int(ys[0]), x0 + int(xs[-1]) + 1, y0 + int(ys[-1]) + 1) if len(xs) else None


def _vertical(m: np.ndarray, em: float) -> list[Box]:
    """当竖写切：先切短行，再逐行切字。"""
    ys = np.flatnonzero(m.any(1))
    segs = best_split(m.sum(0), em, gap=gap_weight(ys[-1] - ys[0] + 1, em))[0]
    h = m.shape[0]
    lanes = [Lane(np.full(h, a), np.full(h, b - 1), i) for i, (a, b) in enumerate(segs, 1)]
    return [c.box for c in segment_block(m, lanes, em=em)]


def _horizontal(m: np.ndarray, em: float) -> list[Box]:
    """当横写切：先切横行，再逐行切字。"""
    return [(y0, x0, y1, x1) for x0, y0, x1, y1 in _vertical(m.T, em)]


def _grid(m: np.ndarray, em: float) -> list[Box]:
    """横行、短行都对得齐：两边的缝一起用。"""
    out = []
    for y0, y1 in split_line(m.sum(1), em)[0]:
        for x0, x1 in best_split(m[y0:y1].sum(0), em, wide=6.0)[0]:
            b = _tight(m, x0, y0, x1, y1)
            if b:
                out.append(b)
    return out


def _blobs(m: np.ndarray, em: float) -> list[Box]:
    """隔得很近的墨连成一块，一块一个框。"""
    out = []
    for k in NEAR:
        r = max(1, int(round(k * em)))
        n, lab = cv2.connectedComponents(cv2.dilate(m.astype(np.uint8), np.ones((r | 1, r | 1), np.uint8)), connectivity=8)
        lab = np.where(m, lab, 0)
        for i in range(1, n):
            yy, xx = np.nonzero(lab == i)
            if len(yy):
                out.append((int(xx.min()), int(yy.min()), int(xx.max()) + 1, int(yy.max()) + 1))
    return out


def _middle(m: np.ndarray, em: float, at: float) -> list[Box]:
    """格子正中间一叠大字，两边是小字。"""
    out, w = [], m.shape[1]
    if w < 3 * em:
        return out
    prof = m.sum(0).astype(float)
    for k in BIG:
        half = k * em / 2
        for c in (at, at - 0.3 * em, at + 0.3 * em):
            lo, hi = (np.arange(max(0, int(x - 0.2 * em)), min(w, int(x + 0.2 * em) + 1)) for x in (c - half, c + half))
            if not len(lo) or not len(hi):
                continue
            a, b = int(lo[np.argmin(prof[lo])]), int(hi[len(hi) - 1 - np.argmin(prof[hi][::-1])])
            band = np.zeros_like(m)
            band[:, a:b + 1] = m[:, a:b + 1]
            if band.any():
                for y0, y1 in split_line(band.sum(1), k * em)[0]:
                    t = _tight(band, a, y0, b + 1, y1)
                    if t:
                        out.append(t)
                rest = m & ~band
                if rest.any():
                    out += _vertical(rest, em)
    return out


def unsure(m: np.ndarray, boxes: list[Box], p: np.ndarray, got: list[int]) -> np.ndarray | None:
    """挑出来的一组哪里不踏实：判官拿不准的框，和没框进来的墨。标出那些像素；都踏实（剩的墨不到 `LEFT`）返回 None。"""
    if not boxes:
        return None
    left = m.copy()
    for i in got:
        x0, y0, x1, y1 = boxes[i]
        left[y0:y1, x0:x1] = False
    low = [i for i in got if p[i] < P_SURE]
    if got and not low and left.sum() <= LEFT * m.sum():
        return None
    for i in low:
        x0, y0, x1, y1 = boxes[i]
        left[y0:y1, x0:x1] |= m[y0:y1, x0:x1]
    return left


def candidates(m: np.ndarray, em: float, more: list[Box] = ()) -> list[Box]:
    """一格的候选字框。`more`：别处已有的切法（`lanes`）。"""
    got: dict[Box, None] = dict.fromkeys(tuple(int(v) for v in b) for b in more)
    full = _tight(m, 0, 0, m.shape[1], m.shape[0])
    if full is None:
        return []
    mid = m.shape[1] / 2 - full[0]
    m = np.ascontiguousarray(m[full[1]:full[3], full[0]:full[2]])       # 只看有墨的一块，快些
    got = {(a - full[0], b - full[1], c - full[0], d - full[1]): None for a, b, c, d in got}
    for s in SIZES:
        for f in (_vertical, _horizontal, _grid):
            got.update(dict.fromkeys(f(m, s * em)))
    got.update(dict.fromkeys(_blobs(m, em)))
    got.update(dict.fromkeys(_middle(m, em, mid)))
    out = []
    dx, dy = full[:2]
    for x0, y0, x1, y1 in got:
        if max(x1 - x0, y1 - y0) <= MAX_SIDE * em and not is_chip(x1 - x0, y1 - y0, float(m[y0:y1, x0:x1].sum()), em):
            out.append((x0 + dx, y0 + dy, x1 + dx, y1 + dy))
    return out


def _stacks_in(m: np.ndarray, em: float) -> list[Box]:
    """上下挨着、难说从哪里断开的一叠叠墨，左右照竖写分好。"""
    out: dict[Box, None] = {}
    ys = np.flatnonzero(m.any(1))
    for s in (1.2, 0.85):
        for x0, x1 in best_split(m.sum(0), s * em, gap=gap_weight(ys[-1] - ys[0] + 1, em))[0]:
            rows = np.concatenate([[False], m[:, x0:x1].any(1), [False]])
            runs: list[list[int]] = []
            for a, b in zip(np.flatnonzero(~rows[:-1] & rows[1:]), np.flatnonzero(rows[:-1] & ~rows[1:]), strict=True):
                if runs and a - runs[-1][1] <= NEXT * em:
                    runs[-1][1] = int(b)
                else:
                    runs.append([int(a), int(b)])
            out.update({(int(x0), a, int(x1), b): None for a, b in runs if b - a >= STACK * em})
    return list(out)


def restack(m: np.ndarray, em: float, score, doubt: np.ndarray | None = None) -> tuple[list[Box], np.ndarray]:
    """上下挤在一起、笔画相连的一叠（窄格里的「二十五」「衡山」）没有空白可切，字高也差得远：每隔 `STEP` 试一刀，每两刀之间的一段都交判官
    （`score(框) → 分`），再挑从上到下连得起来、「墨量 × 判官分」合计最高的一串。框多、费时，只给第一遍挑不踏实的格用；`doubt`（`unsure`）：
    不踏实的墨，只重切这样的墨超过 `LEFT` 的那几叠。"""
    step, stacks, at = max(2, round(STEP * em)), [], {}      # at：框 → 第几个。相邻两刀都落在空白里，切出来是同一个框，只问一次
    for x0, y0, x1, y1 in _stacks_in(m, em) if m.any() else []:
        if doubt is not None and doubt[y0:y1, x0:x1].sum() <= LEFT * m[y0:y1, x0:x1].sum():
            continue
        cuts = [*range(y0, y1 - step // 2, step), y1]
        seg = {}
        for i, a in enumerate(cuts):
            for j in range(i + 1, len(cuts)):
                if SHORT * em <= cuts[j] - a <= TALL * em:
                    t = _tight(m, x0, a, x1, cuts[j])
                    if t:
                        seg[i, j] = at.setdefault(t, len(at))
        stacks.append((len(cuts), seg))
    boxes = list(at)
    p, out = score(boxes), []
    for n, seg in stacks:
        best: list[tuple[float, list[int]]] = [(0.0, [])]
        for j in range(1, n):
            top = best[j - 1]                                      # 这一小段的墨不要
            for i in range(j):
                k = seg.get((i, j))
                if k is not None:
                    x0, y0, x1, y1 = boxes[k]
                    v = best[i][0] + float(p[k]) * float(m[y0:y1, x0:x1].sum())
                    if v > top[0]:
                        top = v, [*best[i][1], k]
            best.append(top)
        out += best[-1][1]
    return [boxes[k] for k in out], np.array([p[k] for k in out], float)


def pick(m: np.ndarray, boxes: list[Box], p: np.ndarray) -> list[int]:
    """挑一组互不相压、`墨量 × 判官分` 合计最高的框，返回下标。"""
    if not boxes:
        return []
    keep = [i for i in range(len(boxes)) if p[i] >= P_MIN] or list(range(len(boxes)))
    ink, both = _shared(m, np.array([boxes[i] for i in keep]))
    clash = both > CLASH * np.minimum.outer(ink, ink)
    np.fill_diagonal(clash, False)
    val = ink * p[keep]
    comp = _components(clash)
    out: list[int] = []
    for g in comp:
        out += _best_set(g, clash, val)
    return sorted(keep[i] for i in out)


def _shared(m: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """每个框里的墨数，每两个框共有的墨数。"""
    s = np.pad(m.astype(np.int64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    x0, y0, x1, y1 = b.T
    a, c = np.maximum.outer(x0, x0), np.maximum.outer(y0, y0)
    d, e = np.maximum(np.minimum.outer(x1, x1), a), np.maximum(np.minimum.outer(y1, y1), c)
    both = s[e, d] - s[c, d] - s[e, a] + s[c, a]
    return np.diag(both).copy(), both


def _components(adj: np.ndarray) -> list[list[int]]:
    seen, out = set(), []
    for i in range(len(adj)):
        if i in seen:
            continue
        st, g = [i], []
        seen.add(i)
        while st:
            k = st.pop()
            g.append(k)
            for j in np.flatnonzero(adj[k]).tolist():
                if j not in seen:
                    seen.add(j)
                    st.append(j)
        out.append(g)
    return out


def _best_set(g: list[int], clash: np.ndarray, val: np.ndarray) -> list[int]:
    """一组互相牵连的框里，挑互不相压、总分最高的（分支限界；太大就用贪心）。"""
    g = sorted(g, key=lambda i: -val[i])
    nb = {i: set(np.flatnonzero(clash[i]).tolist()) for i in g}
    best: list[int] = []
    left = list(g)
    while left:                                                   # 贪心打底：自己的分减去被它挤掉的里头最高一组的粗估
        i = max(left, key=lambda k: val[k] - 0.5 * sum(val[j] for j in nb[k] if j in left))
        best.append(i)
        left = [j for j in left if j != i and j not in nb[i]]
    top = [float(val[best].sum()), best]
    nodes = [0]

    def go(rest: list[int], cur: list[int], v: float):
        nodes[0] += 1
        if v > top[0] + 1e-6:
            top[0], top[1] = v, list(cur)
        if not rest or nodes[0] > MAX_NODES or v + float(val[rest].sum()) <= top[0]:
            return
        i = max(rest, key=lambda k: len(nb[k] & set(rest)))
        if not nb[i] & set(rest):                                 # 剩下的互不相压，全要
            go([], cur + rest, v + float(val[rest].sum()))
            return
        i = rest[0]
        go([j for j in rest[1:] if j not in nb[i]], cur + [i], v + float(val[i]))
        go(rest[1:], cur, v)
    go(g, [], 0.0)
    return top[1]


# ───────── 2 读序 ─────────

ONE_COL = 0.45       # 两个框横向重叠占窄者这么多，算同一条短行
SPLIT_COL = 0.65     # 两截短行中心相距不到这么多字身，可能是同一条
MID_OFF = 0.35       # 居中：离竖栏中线不超过这么多字身
MID_GAP, MID_GAP_BY = 0.3, 1.8    # 中线上的字，左右至少空这么多字身、又是同一排别处字间空档的这么多倍
MID_BIG = 1.3        # 或者比别的字大这么多倍
BIG_BY = 1.3         # 大字比小字（取第 30 百分位）大这么多倍
BIG_SPAN = 4.0       # 这样的大字最多占三条短行宽
MID_ODD, MID_ODD_LONG = 1.2, 1.6   # 中线上一条里只挑出几个字的：比这一条别的字大这么多倍才算数（后者给三个字以上的短行）
MID_SAME = 0.25      # 和两边一样大的，离中线不超过这么多字身
ROW_GAP_MID = 0.1    # 中间上下有两个大字时的
ROW_FAR = 0.45       # 中间有大字时，两排空出这么多字身就算两段
ROW_GAP = 0.3        # 上下两排空出这么多字身，才可能是两段横写
ROW_TILT = 0.3       # 两排的字左右错开这么多字身以上，算没对齐


def _cx(b: Box) -> float:
    return (b[0] + b[2]) / 2


def _cy(b: Box) -> float:
    return (b[1] + b[3]) / 2


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    """两段重叠的长度 ÷ 短的那段。"""
    return (min(a1, b1) - max(a0, b0)) / max(1e-6, min(a1 - a0, b1 - b0))


def _side(b: Box) -> float:
    return float(max(b[2] - b[0], b[3] - b[1]))


def _columns(boxes: list[Box]) -> list[list[Box]]:
    """竖写：框归成短行，右→左，行内自上而下。先放一排里最多字的，其余按横向重叠最多的归过去。"""
    cols: list[list[Box]] = []
    for b in sorted(boxes, key=lambda b: (_cy(b), -b[0])):
        best, at = ONE_COL, None
        for c in cols:
            v = _overlap(b[0], b[2], min(q[0] for q in c[-2:]), max(q[2] for q in c[-2:]))
            if v > best and _overlap(b[1], b[3], c[-1][1], c[-1][3]) < 0.5:
                best, at = v, c
        if at is None:
            cols.append([b])
        else:
            at.append(b)
    cols.sort(key=lambda c: -float(np.mean([_cx(b) for b in c])))
    side = float(np.median([_side(b) for b in boxes])) if boxes else 0.0
    i = 0
    while i + 1 < len(cols):                                       # 歪着写的一条被分成两截：上下不碰头，左右又挨得近
        a, c = cols[i], cols[i + 1]
        near = np.mean([_cx(b) for b in a]) - np.mean([_cx(b) for b in c]) < SPLIT_COL * side
        if near and all(_overlap(p[1], p[3], q[1], q[3]) < 0.3 for p in a for q in c):
            cols[i:i + 2] = [sorted(a + c, key=_cy)]
        else:
            i += 1
    return cols


def _bands(boxes: list[Box], em: float) -> list[list[Box]]:
    """按高低分排：上一排全部结束、下一排才开始的地方断开（许伸进去四分之一个字身）。"""
    out: list[list[Box]] = []
    end = 0.0
    for b in sorted(boxes, key=_cy):
        if out and b[1] < end - 0.25 * em and b[1] < float(np.median([q[3] for q in out[-1]])) - 0.25 * em:
            out[-1].append(b)
            end = max(end, b[3])
        else:
            out.append([b])
            end = b[3]
    return out


def _gaps(row: list[Box], mid: float) -> list[float]:
    """一排字（左→右）里，中线同侧相邻两字的空档。"""
    return [max(0, q[0] - p[2]) for p, q in zip(row, row[1:]) if (_cx(p) < mid) == (_cx(q) < mid)]


def _large(side: np.ndarray) -> np.ndarray:
    """一格里的大字：比小字（取第 30 百分位）大 `BIG_BY` 倍的；「曰」「一」这类扁字多，小字的尺寸被拉低时，改按大小两堆分，两堆的
    中位数也要差这么多倍。"""
    out = side >= BIG_BY * float(np.percentile(side, 30))
    v = np.sort(side)
    if len(v) < 4:
        return out
    k = max(range(1, len(v)), key=lambda i: i * (len(v) - i) * (np.log(v[i:]).mean() - np.log(v[:i]).mean()) ** 2)
    two = side >= v[k]
    return two if np.median(v[k:]) >= BIG_BY * np.median(v[:k]) and two.sum() < out.sum() else out


def _middle_boxes(boxes: list[Box], width: float, em: float) -> list[Box]:
    """夹在小字中间的大字（侯名、年数）。它和两边小字各说各的，不连读。三种样子：

    - 比两边的字大一圈（可以有两条短行）；
    - 正好在竖栏中线上、比别的字大一点；
    - 和两边一样大，但正好在中线上，这一条比左右的短行都短（写满的短行中间夹着一条没写满的）。"""
    if len(boxes) < 2:
        return []
    side = np.array([_side(b) for b in boxes])
    cx = np.array([_cx(b) for b in boxes])
    big = _large(side)
    if big.any() and not big.all():
        lo, hi = min(b[0] for b, g in zip(boxes, big) if g), max(b[2] for b, g in zip(boxes, big) if g)
        inn = (cx > lo) & (cx < hi)
        if hi - lo <= BIG_SPAN * float(np.median(side[big])) and (cx < lo).any() and (cx > hi).any() and big[inn].mean() >= 0.6:
            return [b for b, k in zip(boxes, inn) if k]
    near = np.abs(cx - width / 2) <= MID_OFF * em
    rest = [b for b, k in zip(boxes, near) if not k]
    if not near.any() or not any(_cx(b) < width / 2 for b in rest) or not any(_cx(b) > width / 2 for b in rest):
        return []
    size = float(np.median(side[~near]))
    mid: list[Box] = []
    maybe: list[Box] = []
    # 这一排左右各只有一个字，看不出字间空档：拿别的排的顶上；整格都这样（三条短行）就不凭空档认
    alone = [g for q in _bands(rest, em) for g in _gaps(sorted(q, key=_cx), width / 2)] or [np.inf]
    for b in sorted((b for b, k in zip(boxes, near) if k), key=_cy):
        beside = [q for q in rest if _overlap(b[1], b[3], q[1], q[3]) >= 0.3]
        right, left = (min(g, default=np.inf) for g in ([q[0] - b[2] for q in beside if q[0] > _cx(b)], [b[0] - q[2] for q in beside if q[2] < _cx(b)]))
        row = sorted(beside, key=_cx)
        usual = float(np.median(_gaps(row, _cx(b)) or alone))
        gap = min(right, left)
        if not beside and len(rest) > 2 or _side(b) >= MID_BIG * size or gap >= max(MID_GAP * em, MID_GAP_BY * usual):
            mid.append(b)
        elif _side(b) >= 1.15 * size:
            maybe.append(b)
    for b in maybe:                                                # 紧跟在大字上下、稍小一点的（濟北的「北」）
        if any(0 <= max(b[1] - q[3], q[1] - b[3]) + 0.2 * em <= 0.6 * em for q in mid):
            mid.append(b)
    if mid:
        n, line = max(len(c) for c in _columns(rest)), [b for b, k in zip(boxes, near) if k]
        plain = float(np.median([_side(b) for b in mid])) < 1.4 * size
        # 疏排的竖行正好有一条在中线上：和别的行一样满，不是大字
        if plain and len(mid) == len(line) == n > 1 and len(_columns(line)) == 1:
            return []
        other = [_side(b) for b in line if b not in mid]
        # 只有几个字碰巧离两边远，字又不比这一条别的字大：不拆开这一条
        if plain and other and np.median([_side(b) for b in mid]) < (MID_ODD_LONG if n > 2 else MID_ODD) * np.median(other):
            if len(line) >= max(2, n - (n > 3)) and len(_columns(line)) == 1:
                return []
            for q in _stacks(line, em):
                if 0 < sum(b in mid for b in q) < len(q) <= n:
                    mid = [b for b in mid if b not in q]
        return mid
    if float(np.abs(cx[near] - width / 2).max()) > MID_SAME * em:
        return []
    r, l = (_columns([b for b in rest if (_cx(b) > width / 2) == k]) for k in (True, False))
    return [b for b, k in zip(boxes, near) if k] if near.sum() < min(len(r[-1]), len(l[0])) else []


def _apart(p: list[Box], q: list[Box], em: float, gap: float, mid: bool) -> bool:
    """上下两排是不是各自横写。竖写的短行除了最后一条都写满，上下对得齐；横写的长短、位置各管各的，排与排之间也空得多。
    `mid`：中间有大字，这时两排空得够开就算（两个在位年数各配一排「某年某侯某元年」，字数相同，左右也对得齐）。"""
    d = min(b[1] for b in q) - max(b[3] for b in p)
    if d < gap * em:
        return False
    if mid and d >= ROW_FAR * em:
        return True
    top, low = (sorted((_cx(b) for b in r), reverse=True) for r in (p, q))
    if max(min(abs(x - y) for y in top) for x in low) > ROW_TILT * em:      # 下排有字的上头没有字，或左右错开
        return True
    return any(x > low[0] + 0.5 * em for x in top)                          # 右边的短行没写满，左边的倒有字


def arrange(boxes: list[Box], width: float, em: float, left: float = 0.0) -> list[Row]:
    """字框 → 短行，按读序。`left`、`width`：竖栏左线的 x 和栏宽。"""
    if not boxes:
        return []
    mid = _middle_boxes(boxes, 2 * left + width, em)
    stacks = _stacks(mid, em)
    gap = ROW_GAP if len(stacks) < 2 else ROW_GAP_MID              # 中间上下两个数，各配一排字
    blocks: list[list[list[Box]]] = []
    for q in _bands([b for b in boxes if b not in mid], em):
        if blocks and not _apart(blocks[-1][-1], q, em, gap, bool(mid)):
            blocks[-1].append(q)
        else:
            blocks.append([q])
    rows: list[Row] = []
    for bl in blocks:
        if len(bl) == 1:
            rows.append(Row(sorted(bl[0], key=lambda b: -_cx(b)), "h" if len(bl[0]) > 1 else "v"))
        else:
            rows += [Row(c) for c in _columns([b for q in bl for b in q])]
    return put_big(rows, stacks, em)


def put_big(rows: list[Row], stacks: list[list[Box]], em: float) -> list[Row]:
    """居中大字插进小字的短行里：比同段小字高的排在前面，否则排在后面。"""
    rows = list(rows)
    for g in stacks:
        y, big = min(b[1] for b in g), [Row(c, big=True) for c in _columns(g)]
        before = [i for i, r in enumerate(rows) if min(b[1] for b in r.boxes) < y + 0.3 * em]
        k = before[-1] + 1 if before else 0
        rows[k:k] = big
    return rows


def _stacks(boxes: list[Box], em: float) -> list[list[Box]]:
    out: list[list[Box]] = []
    for b in sorted(boxes, key=_cy):
        if out and b[1] - out[-1][-1][3] <= 0.6 * em:
            out[-1].append(b)
        else:
            out.append([b])
    return out
