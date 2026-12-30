"""表格单元格里的短行：在哪、第几号、空几行、正文还是注——**按整竖栏一起定**（设计 doc/design/表格处理-CV1到4步.md 第五节，2026-12-27）。

输入是各格去掉格线以后的墨，拉直成「高 × 离竖栏右线的距离 u」（u 从右往左数，0＝右线）。分三步：

1. `find_lines`：每格沿 u 切成短行（`seg_block.best_split`）。首行是不是大字（一格一个的国名、带小注的王名）
   不逐格猜：横栏 1 各格合成一组，其余横栏按竖栏各成一组，一组一起投票——大字假设既要在横向更省，又要在竖向更省
   （两行两列小字并在一起，横向像一个大字，竖向却在字中间断开）。
2. `number_lines`：相邻两行相距 ≥ `BLANK_K` 倍行距，中间是空行；同一竖栏至少 `RESTART_N` 格在同一位置重新起头才算数，
   不够的只记 `gap_solo` 待看，不占号。
3. `note_lines`：一格的字按读序找一个分界，后面整段都明显小于正文的是注（四页里没有注后再回正文的）；
   看整段不看单字，略小的正文（「初封／武王／弟」）不会当成注。分界落在一行中间的，这一行记 `mixed`。

长度一律是字身（em）或行距的倍数，不写死像素。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..seg_block import ITEM, LINE_SIZES, NARROW, WIDE, best_split, gap_weight, is_chip, split_line

BIG_SIZES = (1.4, 1.6, 1.8, 2.0, 2.2)   # 首行大字的字身试这几倍
BIG_MIN = 0.9            # 一组的大字证据（横向省的＋竖向省的，每格平均）到这么多，首行按大字切
BIG_CELL = 0.5           # 组定了是大字以后，单独一格的证据要到这么多
JOIN_STROKE = 1.12       # 大字的笔画至少粗这么多（四页里大字约是正文的 1.25 倍）
JOIN_MIN, JOIN_EACH = 1.0, 0.5   # 不在首行的大字：两条短行并起来的证据要到这么多，平均到每个大字也要到这么多
ONE_HIGH = 1.1           # 墨不高过这么多个字身的格，算只有一个字高
HALF, HALF_GAP, HALF_W = 0.6, 0.1, 1.6   # 这样的格里，紧挨着（空不到 0.1 字身）的两块有一块宽高都不到 0.6 字身，是一个字的两半（八）；并后最宽 1.6
WHOLE_SIZES = (1.25, *BIG_SIZES)   # 整格都是大字：字身试这几倍
WHOLE_GAIN = 0.15        # 每个字平均的罚分至少少这么多，才改成整格大字
WHOLE_NEAR = 0.05        # 几种大小罚分只差这么一点时取最小的
WHOLE_FIT = 1.1          # 字身最多是最宽那条短行的这么多倍（十六、百一叠成一条，不是一个大字）
WHOLE_STROKE = 1.03      # 笔画不能比正文细
BIG_H = 0.85             # 大字的字身 ＝ 首行墨宽 × 此（几个字叠起来的墨宽比单字宽）
BIG_MIN_N = 2            # 这组至少有字的格数
EDGE_K = 0.8             # 而且两行的墨之间至少空出这么多倍行距
BLANK_K = 1.7            # 相邻两行中心相距到这么多倍行距才可能有空行（正文转注会松到约 1.5 倍）
RESTART_N = 3            # 同一竖栏至少这么多格在同一位置重新起头
RESTART_TOL = 0.5        # 「同一位置」：相差不到这么多倍行距
PITCH_MAX = 1.5          # 估行距时只用相距不到这么多倍字身的相邻行
NOTE_K = 0.83            # 正文、注的分界：字的大小（宽高的几何平均）÷ 正文字身
REL_MIN, REL_MAX = 0.6, 1.15   # 单个字的大小夹在这之间，免得一个「一」或一个粘连的大块左右一整段
BIG_CLIP = 2.0           # 大字一律按这么大算，不会判成注
MIX_GAIN = 0.1           # 在一行中间转注，要比在行头分多出这么多才认
NOTE_GAIN, NOTE_MIN_N = 0.05, 2   # 注这一段合计至少小这么多、至少这么多字
FLAT_OK, FLAT_COST, FLAT_MAX = 0.75, 1.0, 0.4   # 一行里最高的字高 ÷ 行宽不到 0.75，按差多少罚，最多 0.4（一、二本来就扁）
ROW_CLEAR = 0.25         # 几行加起来，横缝处的墨不到 75 分位的这么多才算对得齐
MID_CELL = 5.0           # 竖栏至少这么多个字身宽，才分得出「正中间」
MID_HALF = 1.05          # 正中间的大字在中线两边各不超过这么多字身
MID_LONG, MID_REACH = 1.6, 1.25   # 长横（一、三）至少这么宽的，两边可以到这么多
MID_W = 0.8              # 大字（一叠里最宽处）至少这么宽
MID_OFF = 0.25           # 大字中心离竖栏中线最多这么多字身
MID_BIT = 0.35           # 一叠里每一块至少这么宽（窄的是旁边字的零件）
MID_CLEAR = 0.02         # 大字左右至少空出这么多字身
MID_BESIDE = 0.3         # 大字的高度里有这么多两边有字，算「并排」
MID_WIDE = 1.25          # 同一高度上两边有字的，大字还要比两边的短行宽这么多倍，否则只是正好排在中间的一行
MID_ROW, MID_WIDE_ROW = 1.7, 1.5   # 只排了一行大字的格（城陽共王子），正中间那个字要更宽才算
MID_OVER = 0.1           # 同上：这一条里混进别的墨，最多占一成宽
MID_SPLIT = 0.04         # 一叠大字中间不会有一条这么宽、从上到下的空
MID_OWN = 0.1            # 别的短行最多有这么多倍字身伸进大字这一条，算「中间这一条是空出来的」
MID_LOSS = 0.1           # 单独拿出来，总罚分最多多这么点
FLAT, EDGE = 0.2, 0.35   # 横条厚不到、离格上下边不到这么多倍字身，且旁边没有别的笔画，是线不是「一」
SPECK = 0.35             # 比这么多字身小的碎块，离别的字也超过这么远，是污点
STROKE = 0.06            # 笔画的平均粗细至少这么多字身；格线、虚线细得多


@dataclass
class CellInk:
    """一格去线后的墨。`U`：高 × u；第 i 行是原图第 `y0 + i` 行，u 处的原图 x（左上原点）＝ `xr[i] − u`。"""
    tab: int
    row: int
    tier: int
    U: np.ndarray
    y0: int
    xr: np.ndarray
    lines: list[Line] = field(default_factory=list)
    gap_solo: int = 0        # 有几处像空行、但同栏没有别的格作证
    width: int = 0           # 竖栏宽（像素）
    mid: np.ndarray | None = None    # 竖栏正中间、和小字短行上下错开的大字（年数）的墨；`U` 里已经拿掉，短行排在最后


@dataclass
class Line:
    u0: int
    u1: int
    em: float
    big: bool = False
    idx: int = 0             # 切字时第几条（从 1），和字对得上用
    line: int = 0            # 短行号，空行也占号
    kind: str = "main"       # main | note | mixed
    note_from: int = 0       # mixed：第几个字起是注（从 1），0＝不是 mixed
    rows: tuple[int, ...] = ()   # 同格各行对齐的横缝（U 的行号）
    seg: int = 1             # 格内第几段：竖栏正中间的大字和两边小字不连读，记 2
    dir: str = "v"           # h＝横写的整行（从右到左）
    free: bool = False       # 位置和别的短行不成一套（居中大字、横写的行）：编号时不看它隔多远

    @property
    def mid(self) -> float:
        return (self.u0 + self.u1) / 2


def _strokes_over(i: int, x, y, w, h, area, em: float, width: int, low: bool) -> np.ndarray:
    """第 i 块贴着格边、但是字的一笔时，回它和谁是一处的（那几块）；不是，空的。先要够粗（格线细得多）、一个字宽，同一高度左右没有别的横段（虚线才有），
    再看：上面不远处正中有一道更短的横（「二」「三」的末笔）；上面不远处是一个字（「十一」）；左右挨着字、和字的中段一样高（横写的「十一年」）；
    单独居中（年数「一」）。`low`：在格的下半，或者本来就没当残段；上半的只认左右挨着字的。"""
    none = np.zeros(0, int)
    if not (0.55 * em <= w[i] <= 1.6 * em and area[i] >= STROKE * em * w[i]):
        return none
    flat = (h <= FLAT * em) & (w >= 3 * h)
    flat[0] = flat[i] = False
    cx = x + w / 2

    def side(k: int) -> bool:
        return bool((flat & (np.arange(len(x)) != k) & (np.abs(y + h / 2 - y[k] - h[k] / 2) <= 0.1 * em) & (np.maximum(x, x[k]) - np.minimum(x + w, x[k] + w[k]) <= 0.5 * em)).any())
    gap = y[i] - (y + h)
    up = flat & (area >= STROKE * em * w) & (w >= 0.3 * em) & (w <= w[i]) & (np.abs(cx - cx[i]) <= 0.25 * w[i]) & (gap > 0) & (gap <= 0.8 * em)
    if side(i):
        return none
    if low and (got := np.array([k for k in np.flatnonzero(up) if not side(k)], int)).size:
        return got
    body = ~flat & (h >= 0.5 * em)
    body[0] = body[i] = False
    # 「十一」「二十一」的「一」：正上方不远处是一个差不多宽的字
    above = body & (w >= 0.6 * w[i]) & (w <= 1.5 * w[i]) & (np.abs(cx - cx[i]) <= 0.25 * w[i]) & (gap > 0) & (gap <= 0.8 * em)
    # 横写的「十一年」的「一」：左右挨着的字，中段和它一样高
    at = (y[i] + h[i] / 2 - y) / np.maximum(h, 1)
    beside = body & (at > 0.2) & (at < 0.8) & (np.maximum(x, x[i]) - np.minimum(x + w, x[i] + w[i]) <= 0.8 * em) & (np.maximum(x, x[i]) >= np.minimum(x + w, x[i] + w[i]))
    if beside.any() or low and above.any():
        return np.flatnonzero(beside | above & low)
    # 单独居中的年数「一」：粗，同一高度整格再没有别的横段
    row = flat & (np.arange(len(x)) != i) & (np.abs(y + h / 2 - y[i] - h[i] / 2) <= 0.15 * em)
    return np.array([i]) if low and abs(cx[i] - width / 2) <= 0.35 * em and area[i] >= 0.08 * em * w[i] and not row.any() else none


def drop_remnants(U: np.ndarray, em: float, top: int, bot: int, width: int, band: int, thin: int) -> np.ndarray:
    """去掉贴着格边的薄片（虚线、断线的碎段）和离字很远的污点。`top`、`bot`、`width`：格在 U 里的上下界和宽。"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(U.astype(np.uint8), connectivity=8)
    keep = np.ones(n, bool)
    keep[0] = False
    x, y, w, h, area = (st[:, k] for k in range(5))
    near_h = (y + h <= top + band + thin / 2) | (y >= bot - band - thin / 2)
    near_v = (x + w <= band + thin / 2) | (x >= width - band - thin / 2)
    keep &= ~((h <= thin) & near_h) & ~((w <= thin) & (h <= 2.5 * em) & near_v)
    # 版框内线这类离格边稍远的长横条：扁、靠近上下边，正下方（上方）一小段里没有别的笔画。「一」印在格中间，不会这么贴边
    for i in np.flatnonzero(keep & (h <= FLAT * em) & (w >= 3 * h)):
        mid = y[i] + h[i] / 2
        if min(mid - top, bot - mid) > EDGE * em:
            continue
        ya, yb = (y[i] + h[i], y[i] + h[i] + int(SPECK * em)) if mid - top < bot - mid else (max(0, y[i] - int(SPECK * em)), y[i])
        keep[i] = bool(np.isin(lab[ya:yb, x[i]:x[i] + w[i]], np.flatnonzero(keep)).any())
    for i in range(1, n):                                    # 「二」「三」的末笔贴着下边、头一笔贴着上边，不是线
        if h[i] <= 1.5 * FLAT * em and w[i] >= 3 * h[i]:
            over = _strokes_over(i, x, y, w, h, area, em, width, bool(keep[i] or y[i] + h[i] / 2 > (top + bot) / 2))
            if len(over):
                keep[i] = keep[over] = True
    big = [i for i in range(1, n) if keep[i] and max(w[i], h[i]) >= SPECK * em]
    for i in range(1, n):
        if keep[i] and max(w[i], h[i]) < SPECK * em:
            d = min((max(x[j] - x[i] - w[i], x[i] - x[j] - w[j], 0) + max(y[j] - y[i] - h[i], y[i] - y[j] - h[j], 0) for j in big),
                    default=np.inf)
            keep[i] = d <= SPECK * em
    return keep[lab]


# ───────── 1 短行在哪 ─────────

def _big_evidence(U: np.ndarray, em: float, sizes) -> list[float]:
    """首行按大字切比按正文切省多少：横向（切行）＋竖向（首行里切字），每个试验字身一个数。"""
    prof, high = U.sum(0), _high(U)
    base = _split(prof, em, high)[1]
    out = []
    for s in sizes:
        segs, c = best_split(prof, em, s, gap=gap_weight(high, em))
        row = U[:, segs[0][0]:segs[0][1]].sum(1)
        out.append(base - c + split_line(row, em)[1] - split_line(row, s)[1])
    return out


def _high(U: np.ndarray) -> int:
    """墨从上到下占多高。"""
    ys = np.flatnonzero(U.any(1))
    return int(ys[-1] - ys[0] + 1) if len(ys) else 0


def _split(prof: np.ndarray, em: float, high: float, at: float | None = None) -> tuple[list[tuple[int, int]], float]:
    """一格里没有大字时的短行：整格都是注的，字身小，几种字身各试一遍取最省的。"""
    return min((best_split(prof, k * em, at=at, gap=gap_weight(high, k * em)) for k in LINE_SIZES), key=lambda t: t[1])


def _best_lines(U: np.ndarray, em: float, at: float | None = None) -> list[tuple[int, int]]:
    """一格的短行：几种字身各切一遍，横向罚分加上「行里的字扁不扁」取最小——两条短行并成一条时，每个字都又宽又扁。"""
    prof, best, high = U.sum(0), None, _high(U)
    for k in LINE_SIZES:
        gw = gap_weight(high, k * em)
        segs, c = best_split(prof, k * em, at=at, gap=gw)
        for a, b in segs:
            hs = [y1 - y0 for y0, y1 in split_line(U[:, a:b].sum(1), k * em)[0]]
            c += gw * min(FLAT_MAX, FLAT_COST * max(0.0, FLAT_OK - max(hs, default=0) / (b - a)))
        if best is None or c < best[1]:
            best = (segs, c)
    segs = best[0]
    if high <= ONE_HIGH * em:
        side = [max(b - a, _high(U[:, a:b])) for a, b in segs]
        for i in range(len(segs) - 2, -1, -1):
            (a, b), (c, d) = segs[i:i + 2]
            if min(side[i:i + 2]) < HALF * em and c - b < HALF_GAP * em and d - a <= HALF_W * em:
                segs[i:i + 2], side[i:i + 2] = [(a, d)], [d - a]
    return segs


def _cost(U: np.ndarray, lines: list[Line], em: float) -> tuple[float, int]:
    """按这几条短行切，总罚分和字数：各行宽窄、行里各字高矮。"""
    cost, n = 0.0, 0
    for ln in lines:
        s, w = ln.em / (BIG_H if ln.big else 1.0), ln.u1 - ln.u0
        ds = [w / (k * s) - 1 for k in LINE_SIZES]
        chars, c = split_line(U[:, ln.u0:ln.u1].sum(1), ln.em)
        cost += ITEM + min((WIDE if d > 0 else NARROW) * d * d for d in ds) + c
        n += len(chars)
    return cost, n


def split_middle(U: np.ndarray, em: float, width: int) -> np.ndarray | None:
    """竖栏正中间、和两边小字不在一条短行上的大字（侯者年表的年数、侯名）：返回它们的墨，没有返回 None。

    印的时候居中，不管两边小字怎么排，所以常压在两条短行中间。先挑正中间一叠、左右都空着的块，
    再看单独拿出来是不是比混在一起切更省。"""
    if width < MID_CELL * em:
        return None
    half, c = MID_HALF * em, width / 2
    n, lab, st, _ = cv2.connectedComponentsWithStats(U.astype(np.uint8), connectivity=8)
    x0, x1 = st[:, 0], st[:, 0] + st[:, 2]
    off = np.maximum(c - x0, x1 - c)
    ok = (off <= half) | ((off <= MID_REACH * em) & (st[:, 2] >= MID_LONG * em))
    ok[0] = False
    inn = ok[lab]
    a, b = max(0, int(c - half - MID_CLEAR * em)), int(c + half + MID_CLEAR * em)
    rest = U & ~inn
    runs = _row_runs(inn.any(1))
    good = []
    for y0, y1 in runs:
        cols = np.flatnonzero(inn[y0:y1].any(0))
        side = np.flatnonzero(rest[y0:y1, a:b].any(0)) + a
        clear = min((min(abs(side - cols[0]).min(), abs(side - cols[-1]).min()) if len(side) else np.inf), np.inf)
        if (clear >= MID_CLEAR * em and cols[-1] - cols[0] >= MID_BIT * em
                and abs((cols[0] + cols[-1]) / 2 - c) <= MID_OFF * em):
            good.append((y0, y1))
    if not good:
        return None
    m = np.zeros_like(U)
    for y0, y1 in good:
        m[y0:y1] = inn[y0:y1]
    left = U & ~m
    cols = np.flatnonzero(m.any(0))
    w = int(cols[-1] - cols[0] + 1)
    if not left.any() or abs((cols[0] + cols[-1]) / 2 - c) > MID_OFF * em or w < MID_W * em:
        return None
    lines = [Line(p, q, em) for p, q in _best_lines(left, em)]
    lines = _whole_big(left, lines, em, 0.0) or lines
    beside = np.mean(np.concatenate([left[y0:y1].any(1) for y0, y1 in good])) >= MID_BESIDE
    wide = MID_WIDE if _high(U) > MID_ROW * em else MID_WIDE_ROW
    if beside and (w < wide * float(np.median([ln.u1 - ln.u0 for ln in lines]))
                   or left[:, cols[0]:cols[-1] + 1].any(0).mean() > MID_OVER):      # 两边同一高度有字：要更宽，而且独占一条
        return None
    plain = [Line(p, q, em) for p, q in _best_lines(U, em)]
    whole = _whole_big(U, plain, em, 0.0)
    if whole and beside and w < wide * float(np.median([ln.u1 - ln.u0 for ln in whole])):      # 整格都是大字，中间这个不特别
        return None
    x = m[:, cols[0]:cols[-1] + 1].any(0)
    third = _row_runs(~x[w // 4:w - w // 4])
    if third and _high(m) > ONE_HIGH * em and max(b - a for a, b in third) >= MID_SPLIT * em:      # 从上到下一条空：是正中间的两条短行
        return None
    now = _cost(U, plain, em)[0]
    return m if _cost(left, lines, em)[0] + ITEM + split_line(m.sum(1), float(w))[1] <= now + MID_LOSS else None


def _put_middle(c: CellInk, em: float) -> None:
    """正中间的大字自成第 2 段（「七年正月己酉莊侯呂馬童元年」中间一个「六」，是另一件事）。中间这一条是空出来的，短行号照位置排；
    小字从它上面或下面穿过去的（「四年三月乙丑康侯劉嬰元年」底下居中一个「三」），短行排在最后，墨留在 `c.mid`。"""
    cols = np.flatnonzero(c.mid.any(0))
    a, b = int(cols[0]), int(cols[-1]) + 1
    ln = Line(a, b, BIG_H * (b - a), True, seg=2)
    if all(min(b, o.u1) - max(a, o.u0) <= MID_OWN * em for o in c.lines):
        c.U, c.mid = c.U | c.mid, None
        c.lines = sorted([*c.lines, ln], key=lambda o: o.u0)
        for o, p in zip(c.lines, c.lines[1:]):                    # 边上蹭到一点的，从大字这边让开
            if o.u1 > p.u0:
                o.u1 = p.u0 = o.u1 if o is ln else p.u0
    else:
        c.lines.append(ln)


def _row_runs(on: np.ndarray) -> list[tuple[int, int]]:
    """逐行有没有墨 → 连着的几段 [起, 止)。"""
    d = np.diff(np.concatenate([[0], on.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist(), strict=True))


def find_lines(cells: list[CellInk], em: float) -> None:
    """定各格的短行（`CellInk.lines`，右起）。`em`：这块表正文的字身。"""
    groups: dict[tuple, list[CellInk]] = {}
    for c in cells:
        c.lines = []
        c.mid = split_middle(c.U, em, c.width)
        if c.mid is not None:
            c.U = c.U & ~c.mid
        if c.U.any():
            groups.setdefault((c.tab, 0 if c.tier == 1 else c.row), []).append(c)
    for cs in groups.values():
        big = None
        if len(cs) >= BIG_MIN_N:
            ev = np.array([_big_evidence(c.U, em, [k * em for k in BIG_SIZES]) for c in cs]).mean(0)
            if ev.max() >= BIG_MIN:                               # 取够格的里最小的：偏大会把旁边的小注一起并进来
                big = BIG_SIZES[int(np.argmax(ev >= BIG_MIN))] * em
        if big is None:
            _plain_lines(cs, em)
            continue
        for _ in range(2):                                        # 第二遍用第一遍量到的首行墨宽
            for c in cs:
                prof = c.U.sum(0)
                s1, s2 = _best_lines(c.U, em), best_split(prof, em, big, gap=gap_weight(_high(c.U), em))[0]
                # 组里也有整格是注的：逐格还要自己够格
                is_big = s2[0][1] - s2[0][0] > 1.2 * em and _big_evidence(c.U, em, [big])[0] >= BIG_CELL
                c.lines = [Line(a, b, em, is_big and i == 1, i) for i, (a, b) in enumerate(s2 if is_big else s1, 1)]
            wide = [ln.u1 - ln.u0 for c in cs for ln in c.lines if ln.big]
            if not wide:
                break
            big = float(np.median(wide))
        for c in cs:
            for ln in c.lines:
                ln.em = BIG_H * big if ln.big else em
    for c in cells:
        c.lines = [ln for ln in c.lines if not _empty(c.U, ln, em)]
    strokes = [stroke_width(c.U[:, ln.u0:ln.u1]) for c in cells for ln in c.lines if not ln.big]
    for c in cells:
        if strokes and c.lines:
            ref = float(np.median(strokes))
            c.lines = _whole_big(c.U, c.lines, em, ref) or _join_big(c.U, c.lines, em, ref)
        row_cuts(c.U, c.lines, em)
        if c.mid is not None:
            _put_middle(c, em)
        for i, ln in enumerate(c.lines, 1):
            ln.idx = i


def stroke_width(m: np.ndarray) -> float:
    """平均笔画宽（像素）＝ 2 × 墨面积 ÷ 墨的边长。"""
    b = np.ascontiguousarray(m).astype(np.uint8)
    edge = int(b.sum()) - int(cv2.erode(b, np.ones((3, 3), np.uint8)).sum())
    return 2.0 * float(b.sum()) / max(edge, 1)


def _whole_big(U: np.ndarray, lines: list[Line], em: float, stroke: float) -> list[Line] | None:
    """整格都是大字（两行大字的侯名、单独的郡名、横排一行的王名）：按大字身切，平均每个字的罚分明显比现在的切法少，就换。

    字身小了，大字会被切成好几块，块块不像字，平均罚分高；真是小字的格，按大字切也省不了。"""
    if stroke_width(U) < WHOLE_STROKE * stroke:
        return None
    now, n = _cost(U, lines, em)
    prof, high, got = U.sum(0), _high(U), []
    for k in WHOLE_SIZES:
        s = k * em
        segs, c = min((best_split(prof, q * s, gap=gap_weight(high, q * s)) for q in LINE_SIZES[:2]), key=lambda t: t[1])
        chars = [split_line(U[:, a:b].sum(1), s) for a, b in segs]
        if s > WHOLE_FIT * max(b - a for a, b in segs):
            continue
        m = sum(len(q) for q, _ in chars)
        got.append(((c + sum(v for _, v in chars)) / max(1, m), s, segs, m))
    low = min((g[0] for g in got), default=np.inf)
    if now / max(n, 1) - low >= WHOLE_GAIN:
        _, s, segs, _ = next(g for g in got if g[0] <= low + WHOLE_NEAR)
    else:                                                         # 行没分错、字身偏小，大字上下劈开了：总罚分省得够多也算
        return None
    return [Line(a, b, s, True) for a, b in segs]


def _join_big(U: np.ndarray, lines: list[Line], em: float, stroke: float) -> list[Line]:
    """不在首行的大字（两行大字的侯名、夹在小字中间的年数）：相邻两条挨着的短行，合起来当大字证据很足的，并成一条。

    证据会随字数累加，所以还要平均到每个大字也够（六个字一行的两行小字，总数不低、平均不够）；
    笔画也要比正文粗（四行密排的小注两行两字并在一起，形状像大字，笔画不粗）。`stroke`：正文笔画宽。"""
    lines = list(lines)
    while True:
        best = (0.0, -1)
        for i, (a, b) in enumerate(zip(lines, lines[1:])):
            w = b.u1 - a.u0
            if a.big or b.big or w > BIG_SIZES[-1] * em or b.u0 - a.u1 > 0.1 * em:
                continue
            sub = U[:, a.u0:b.u1]
            if stroke_width(sub) < JOIN_STROKE * stroke:
                continue
            ev = _big_evidence(sub, em, [w])[0]
            if ev >= JOIN_MIN and ev / len(split_line(sub.sum(1), BIG_H * w)[0]) >= JOIN_EACH:
                best = max(best, (ev, i))
        i = best[1]
        if i < 0:
            return lines
        a, b = lines[i], lines[i + 1]                             # 先并证据最足的一对，免得把大字的半边并给旁边的小字
        lines[i:i + 2] = [Line(a.u0, b.u1, BIG_H * (b.u1 - a.u0), True)]


def row_cuts(U: np.ndarray, lines: list[Line], em: float) -> None:
    """一格里大小相近的几行，字横着是对齐的：墨加在一起切一遍，切得干净的几条横缝记到各行的 `rows`，切字时参考。

    单看一行，「富」像「宀」「畐」两个扁字；旁边一行「侯」是完整的一个字，横缝就不在那里。"""
    for ln in lines:
        ln.rows = ()
    for kind in (True, False):
        same = [ln for ln in lines if ln.big == kind]
        if len(same) < 2:
            continue
        prof = sum(U[:, ln.u0:ln.u1].sum(1) for ln in same)
        segs = split_line(prof, max(ln.em for ln in same))[0]
        top = float(np.percentile(prof[prof > 0], 75))
        cuts = []
        for (_, a), (b, _) in zip(segs, segs[1:]):
            y = a + int(np.argmin(prof[a:b + 1])) if b > a else a
            if prof[max(0, y - 2):y + 3].min() > ROW_CLEAR * top:        # 横着对不齐，不能参考
                break
            cuts.append((a + b) // 2)
        else:
            for ln in same:
                ln.rows = tuple(cuts)


def _empty(U: np.ndarray, ln: Line, em: float) -> bool:
    """这条短行其实只有残渣：先丢掉再编号。"""
    ys = np.flatnonzero(U[:, ln.u0:ln.u1].any(1))
    return is_chip(ln.u1 - ln.u0, ys[-1] - ys[0] + 1 if len(ys) else 0, int(U[:, ln.u0:ln.u1].sum()), em)


def _plain_lines(cs: list[CellInk], em: float) -> None:
    """没有大字的一组：先各切各的，再拿各格首行的中位位置当惯常位置切一遍（同一竖栏各横栏的首行是对齐的）。"""
    at = None
    for _ in range(2):
        for c in cs:
            c.lines = [Line(a, b, em, idx=i) for i, (a, b) in enumerate(_best_lines(c.U, em, at), 1)]
        if len(cs) < RESTART_N or len({c.tier for c in cs}) < 2:
            return
        at = float(np.median([c.lines[0].mid for c in cs]))


# ───────── 2 编号、空行 ─────────

def line_pitch(cells: list[CellInk], em: float) -> float:
    """相邻短行的中心距中位数；量不到用字身。"""
    d = [b.mid - a.mid for c in cells for a, b in zip(c.lines, c.lines[1:]) if not (a.big or b.seg > 1) and b.mid - a.mid <= PITCH_MAX * em]
    return float(np.median(d)) if len(d) >= 3 else em


def number_lines(cells: list[CellInk], em: float) -> dict[tuple[int, int], dict]:
    """给短行编号（空行占号）。返回 `{(块, 表格行): {"pitch", "stops"}}`，`stops`＝空行以后重新起头的短行号。"""
    out: dict[tuple[int, int], dict] = {}
    by: dict[tuple[int, int], list[CellInk]] = {}
    for c in cells:
        by.setdefault((c.tab, c.row), []).append(c)
    whole = {t: line_pitch([c for c in cells if c.tab == t], em) for t in {c.tab for c in cells}}
    for key, cs in by.items():
        own = line_pitch(cs, em)
        pitch = own if own != em else whole[key[0]]
        jumps = []                                                # (格, 第几条短行前面空, 重新起头处的 u)
        for c in cs:
            c.gap_solo = 0
            near = [b.u0 - a.u1 < EDGE_K * pitch for a, b in zip(c.lines, c.lines[1:])]
            for i in range(1, len(c.lines)):
                a, b = c.lines[i - 1], c.lines[i]
                if c.mid is not None and b.seg > 1:               # 压在小字上的大字，不按位置编号
                    continue
                if a.free or b.free or any(a.mid < o.mid < b.mid for o in c.lines if o.free):      # 中间隔着大字，不是空行
                    continue
                extra = max(0.0, a.u1 - a.u0 - em, b.u1 - b.u0 - em) / 2      # 大字占得宽，中心距天然大
                if b.mid - a.mid - extra >= BLANK_K * pitch and not near[i - 1]:
                    c.gap_solo += 1
                    if any(near):                                 # 整格的行都隔得很开，是排得松，不是空行
                        jumps.append((c, i, b.mid))
        real: dict[tuple[int, int], bool] = {}
        for c, i, u in jumps:
            real[id(c), i] = len({id(d) for d, _, v in jumps if abs(u - v) <= RESTART_TOL * pitch}) >= RESTART_N
            c.gap_solo -= real[id(c), i]
        stops = set()
        for c in cs:
            no = 0
            for i, ln in enumerate(c.lines):
                no += 1
                if real.get((id(c), i)):
                    no += max(1, int(round((ln.mid - c.lines[i - 1].mid) / pitch)) - 1)
                    stops.add(no)
                ln.line = no
        out[key] = {"pitch": round(pitch, 1), "stops": sorted(stops)}
    return out


# ───────── 3 正文和注 ─────────

Sizes = list[dict[int, list[tuple[float, float]]]]        # 各格：`Line.idx` → 行内各字的（宽, 高），自上而下


def main_size(cells: list[CellInk], sizes: Sizes, of=max) -> float | None:
    """正文字身：各格首行（不含大字）各字大小的中位数——注总在正文后面，首行绝大多数是正文。`of(宽, 高)`＝用什么当大小。"""
    first = [of(*s) for c, d in zip(cells, sizes) for ln in c.lines[:1] if not ln.big for s in d.get(ln.idx, [])]
    if len(first) < 4:                                            # 全是大字开头的表：后面的行也算
        first = [of(*s) for c, d in zip(cells, sizes) for ln in c.lines if not ln.big for s in d.get(ln.idx, [])]
    return float(np.median(first)) if first else None


def _mean_side(w: float, h: float) -> float:
    return (w * h) ** 0.5


def note_lines(cells: list[CellInk], sizes: Sizes) -> None:
    """定各短行正文／注（`Line.kind`；一行里正文转注的 `note_from`）。"""
    main = main_size(cells, sizes, _mean_side)
    for c, d in zip(cells, sizes):
        seq = [(ln, i, _mean_side(*s) / main) for ln in c.lines if ln.seg == 1
               for i, s in enumerate(d.get(ln.idx, []), 1)] if main else []
        cut = note_start([BIG_CLIP if ln.big else v for ln, _, v in seq], [i == 1 for _, i, _ in seq])
        for ln in c.lines:
            ln.kind, ln.note_from = "main", 0
        for ln, i, _ in seq[cut:]:
            if ln.kind == "main":                                 # 这一行里头一个注字
                ln.kind, ln.note_from = ("note", 0) if i == 1 else ("mixed", i)


def note_start(rel: list[float], head: list[bool]) -> int:
    """一格的字（读序）从第几个起是注（下标；全是正文返回字数）。`rel`：字的大小 ÷ 正文字身；`head`：是不是一行的头一个字。

    后段各字比分界线小多少，加起来最多的分法胜出：单个扁字、小字左右不了，要一段都偏小。只在行头分；
    在行中间分要明显更好（`MIX_GAIN`）。只剩一个字的不算注（「力」「公」本来就窄）。"""
    n = len(rel)
    d = [NOTE_K - min(max(v, REL_MIN), REL_MAX) if v < BIG_CLIP else -BIG_CLIP for v in rel]
    gain = [sum(d[k:]) for k in range(n + 1)]
    at_head = max((k for k in range(n + 1) if k == n or head[k]), key=lambda k: (gain[k], k))
    free = max(range(n + 1), key=lambda k: (gain[k], k))
    k = free if gain[free] > gain[at_head] + MIX_GAIN else at_head
    return k if n - k >= NOTE_MIN_N and gain[k] >= NOTE_GAIN else n
