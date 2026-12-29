"""表格页横线：整页一起定（2026-12-27，设计 doc/design/表格处理-CV1到4步.md 第四节）。

同一张表的横线贯通各竖栏，原来逐栏各找各的，淡线、断线在哪一栏弱就漏在哪一栏。这里分四步：

1. 每条竖栏算一条「这一行像不像横线」的曲线（`row_profile`）：分箱看有没有薄横墨，上下紧贴着字的箱不算；
2. 各栏曲线按一个共同斜率对齐、按栏宽加权相加，取峰；
3. 每个峰回到各栏里微调位置（`refine`），量沿线连续率 `hrow` 和穿字率 `cross`；整页够连续的是横线（`sure`）；
4. 横栏大多等距：相邻两条 `sure` 隔了整数个栏距时，在该有线的位置用低门槛补弱线。位置上几乎没有线墨的，
   只在已有一长串等距的线、零星缺一两条时补（`_lone`），否则不补（可能真是一格两倍高）。

某栏自己没看见、整页有的线标 `interp`，位置按整页斜率推。各栏横线对不上的地方断开，分成几块（`groups`）各定各的。
坐标是左上原点；像素常数按页宽 W/1788 缩放。只做线，不管格和字。
"""
from __future__ import annotations

import cv2
import numpy as np

REF_W = 1788
SLOPES = np.linspace(-0.02, 0.02, 17)
CAND = 0.20            # 候选峰的下限（对齐相加后的曲线）
SURE = 0.65            # 整页连续率（按栏宽加权）到它、穿字率不到 CROSS，才算横线
CROSS = 0.04
WEAK = 0.10            # 两条横线之间等距位置上补弱线的下限；还要几乎不穿字（cross < WEAK_X×score）
EDGE = 0.30            # 往两头按栏距外推时的下限（没有另一头可对，要严些）
EDGE_FAINT = 0.2       # 已有一长串等距的线、那里又干干净净只有线墨时，外推的下限
WEAK_X = 0.12
CLEAR = 0.30           # 往两头外推的线，有线墨处上下都空着的比例下限；大字、密注里凑出来的假线到不了
V_RUN = 0.80           # 竖线的沿线连续率下限
V_DASH = 0.65          # 断断续续的竖线：连续率到它、又几乎不穿字（DASH_X）也算
V_BARE, V_EVEN, V_PLAIN = 0.28, 0.45, 0.4    # 印得很淡、断成虚点的竖线：沿线有墨而左右都空着的比例到 V_BARE，分二十四段有这么多段见得到，又几乎不穿字，也算；到 V_PLAIN 的，字压着线也不怕
V_BAR = 0.03           # 淡竖线上，被两头都很短的横段穿过的行最多占这么多（一串笔画很细的「十」对得太齐，两旁也空）
V_W = 14               # 竖线的粗细上限（页宽 1788 下的像素，取沿线中位数）；粗版框的边不是竖线，旁边的细内框线才是
SEEN = 0.55            # 单栏连续率不到它＝这一栏没看见
FAIR = 0.33            # 虚线（断断续续、墨淡）的整页连续率下限；要正好落在等距位置上才算
DASH, DASH_X = 0.35, 0.01   # 断断续续的虚线：连续率够不上 SEEN，但一点不穿字；只用来认邻块旁边的虚线栏
STRAY = 7              # 某栏的线比「别的栏在这一行＋这一栏在邻近几行」说的位置差出这么多像素，是贴到了字的长横上
TRACE, TRACE_BY = 0.18, 3.0  # 邻栏几乎印没了的线：在各条线的位置上连续率平均够 TRACE，又是两线正中间处的 TRACE_BY 倍
CRISP = 0.9            # 横线的中位连续率到它，是印得清楚的页
HALF = 0.2             # 两条实线正中间的虚线，连续率到它就算看见（量栏距是不是大了一倍）
RUN_OUT = 6            # 已有这么多条等距的线，头尾才凭残迹一路补到版框
SHAPE_TOL = 0.008      # 两页的横线位置处处差不到版框高的这么多，是同一个样子
PITCH_TOL = 0.12       # 等距的容差（栏距的倍数）


def _sc(W):
    return lambda k: max(1, int(round(k * W / REF_W)))


class _Seen:
    """一页图上反复要用的几张表，各算一次：粗墨、上下胖一圈的墨、逐列和逐行的累计墨数、各栏的横线曲线。"""

    def __init__(self, ink: np.ndarray):
        self.ink = ink
        self.core = _core(ink)
        self.near = cv2.dilate(ink, np.ones((3, 1), np.uint8)).astype(bool)
        self.prof: dict[tuple, np.ndarray] = {}
        self._sum: dict[tuple[str, int], np.ndarray] = {}

    def any(self, of: str, axis: int, lo: np.ndarray, hi: np.ndarray, at: np.ndarray) -> np.ndarray:
        """`of`（ink／core）上逐点看有没有墨：axis=0 是第 `at` 列的 [lo, hi) 行，axis=1 是第 `at` 行的 [lo, hi) 列。"""
        c = self._sum.get((of, axis))
        if c is None:
            m = (getattr(self, of) > 0).astype(np.int32)
            c = self._sum[of, axis] = np.pad(np.cumsum(m, axis=axis), ((1, 0), (0, 0)) if axis == 0 else ((0, 0), (1, 0)))
        top = c.shape[axis] - 1
        lo, hi = np.clip(lo, 0, top), np.clip(hi, 0, top)
        return (c[hi, at] if axis == 0 else c[at, hi]) > (c[lo, at] if axis == 0 else c[at, lo])


_last: list[_Seen] = []


def _seen(ink: np.ndarray) -> _Seen:
    """同一张图（同一个数组）接连用，只算一次。"""
    if not _last or _last[0].ink is not ink:
        _last[:] = [_Seen(ink)]
    return _last[0]


def row_profile(ink: np.ndarray, x0: int, x1: int, y0: int, y1: int, sc) -> np.ndarray:
    """每个 y 的横线证据 0–1：20px 一箱，箱里有薄横墨、且不是上下都贴着墨（那是字）的箱占比；斜率 ±0.02 里取最好的。"""
    sub = ink[y0:y1, x0:x1]
    h, w = sub.shape
    bw = sc(20)
    nb = max(1, w // bw)
    if not h or w < bw:
        return np.zeros(h)
    k = cv2.dilate(cv2.morphologyEx(sub, cv2.MORPH_OPEN, np.ones((1, sc(9)), np.uint8)), np.ones((3, 1), np.uint8))
    best = np.zeros(h)
    for s in SLOPES:
        M = np.float32([[1, 0, 0], [-s, 1, s * w / 2]])

        def bins(a):
            return cv2.warpAffine(a, M, (w, h), flags=cv2.INTER_NEAREST)[:, :nb * bw].reshape(h, nb, bw).max(2).astype(float)
        a, full = bins(k), bins(sub)
        up = np.maximum.reduce([np.roll(full, sc(d), 0) for d in (7, 9, 11)])
        dn = np.maximum.reduce([np.roll(full, -sc(d), 0) for d in (7, 9, 11)])
        best = np.maximum(best, (a * (1 - up * dn)).mean(1))
    return best


def _core(ink: np.ndarray) -> np.ndarray:
    """粗墨（字的笔画、粗版框）。先填小孔：黑白扫描件的粗版框里有白点，不填就被当成细线。"""
    return cv2.erode(cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), np.ones((5, 5), np.uint8))


def refine(see: _Seen, x0: int, x1: int, y: float, sl: float, sc, reach: int) -> tuple[float, float, float, float, float]:
    """一栏里在 (y, sl) 附近找最贴线墨的位置：返回 (栏中线处 y, 斜率, 连续率, 穿字率, 有线墨且上下都空着的占比)。y 是栏中线处的。"""
    H = see.ink.shape[0]
    x0, x1 = max(x0, 0), min(x1, see.ink.shape[1])
    if x1 - x0 < 2:                                  # 伸出图外的窄条，没墨可查
        return y, sl, 0.0, 0.0, 0.0
    xs = np.arange(x0, x1, 2)
    xm = (x0 + x1) / 2
    best = (-1.0, y, sl)
    for s in np.linspace(sl - 0.012, sl + 0.012, 9):
        for d in range(-reach, reach + 1):
            yy = np.round(y + d + s * (xs - xm)).astype(int)
            ok = (yy >= 0) & (yy < H)
            v = float(see.near[yy[ok], xs[ok]].sum()) / len(xs) - 0.0005 * abs(d)
            if v > best[0]:
                best = (v, y + d, s)
    _, yb, sb = best
    m = sc(13)
    yy = np.clip(np.round(yb + sb * (xs - xm)).astype(int), m, H - m - 1)
    on = see.any("ink", 0, yy - 2, yy + 3, xs)
    hrow = float(on.mean())
    clear = float(np.mean(on & ~see.any("ink", 0, yy - sc(11), yy - sc(4), xs) & ~see.any("ink", 0, yy + sc(5), yy + sc(12), xs)))
    cross = float(np.mean(see.any("core", 0, yy - sc(10), yy - sc(3), xs) & see.any("core", 0, yy + sc(4), yy + sc(11), xs)))
    return float(yb), float(sb), hrow, cross, clear


def _to_ends(ink: np.ndarray, x0: int, x1: int, q, sc) -> bool:
    """`refine` 找到的这条线，靠两头各一成的地方都有线墨。"""
    H, m = ink.shape[0], sc(3)
    x0, x1 = max(x0, 0), min(x1, ink.shape[1])
    e = max(2, (x1 - x0) // 10)
    for a, b in ((x0, x0 + e), (x1 - e, x1)):
        n = [ink[max(0, y - m):min(H, y + m + 1), x].any() for x in range(a, b) for y in (int(round(q[0] + q[1] * (x - (x0 + x1) / 2))),)]
        if np.mean(n) < 0.3:
            return False
    return True


def _unstray(rows: list[dict], xm, sl: float, xc: float, again, spans_all, sc) -> None:
    """窄栏里「二」「三」的末笔又长又平，紧挨着淡虚线时线会贴到它身上。每栏每行该在哪，由两头说定：同一行别的栏的位置，
    加上这一栏在上下几行里惯常的高低差（页面弯、栏间错开）。差得远、
    两头又不到边的（真横线通到栏边，字的笔画不通），回到该在的位置近处重找；那里有线墨就用，没有就当没看见。"""
    n = len(xm)
    if len(rows) < 4:
        return
    if n < 2:                                              # 只有一栏：没有别的栏可对，看它是不是在上下两条的正中
        y = [r["raw"][0][0] for r in rows]
        p = float(np.median(np.diff(y)))
        for k in range(1, len(y) - 1):
            want, near2 = (y[k - 1] + y[k + 1]) / 2, abs(y[k + 1] - y[k - 1] - 2 * p) <= 0.1 * p
            if near2 and rows[k]["raw"][0][2] >= FAIR and abs(y[k] - want) > max(sc(STRAY), 0.07 * p) and not spans_all(0, rows[k]["raw"][0]):
                q = again(0, want)
                if q[2] < DASH:                            # 那里只剩残迹：就用正中
                    q = (want, *q[1:])
                rows[k]["raw"][0] = q
                rows[k]["y"] += q[0] - y[k]
                y[k] = q[0]
        return
    Y = np.array([[q[0] - sl * (x - xc) if q[2] >= WEAK else np.nan for q, x in zip(r["raw"], xm)] for r in rows])
    if np.isnan(Y).all(1).any():
        return
    R = Y - np.nanmedian(Y, axis=1, keepdims=True)
    for k, r in enumerate(rows):
        near = [j for j in range(max(0, k - 4), min(len(rows), k + 5)) if j != k]
        hab = np.array([np.median(v) if len(v := R[near, i][~np.isnan(R[near, i])]) >= 3 else np.nan for i in range(n)])
        base = Y[k] - hab                                  # 各栏各自说的「这一行在哪」
        for i in range(n):
            o = np.array([b for j, b in enumerate(base) if j != i and r["raw"][j][2] >= DASH and not np.isnan(b)])
            if np.isnan(base[i]) or not len(o) or np.ptp(o) > sc(STRAY):
                continue                                   # 别的栏也没看清，或自己都说不拢，不凭它们改
            want = float(np.median(o) + hab[i])
            if abs(Y[k, i] - want) <= sc(STRAY) or spans_all(i, r["raw"][i]):
                continue
            q = again(i, want + sl * (xm[i] - xc))
            r["raw"][i] = q if q[2] >= DASH else (*q[:2], 0.0, *q[3:])


def _peaks(S, thr, nms, lo, hi):
    out: list[int] = []
    for y in np.argsort(-S, kind="stable"):
        if S[y] < thr:
            break
        if lo <= y < hi and all(abs(y - q) > nms for q in out):
            out.append(int(y))
    return sorted(out)


def _pitch(ys) -> float | None:
    """等距的栏距：相邻间隔里最多的那一档的中位数（一样多取窄的：漏一条线，间隔就成两倍）；不到 3 个间隔或不到一半成档返回 None。"""
    d = np.sort(np.diff(sorted(ys)))
    if len(d) < 3:
        return None
    n = [int(np.sum(np.abs(d - x) <= PITCH_TOL * x)) for x in d]
    j = int(np.argmax(n))
    if n[j] < max(2, len(d) / 2):
        return None
    p = float(np.median(d[np.abs(d - d[j]) <= PITCH_TOL * d[j]]))
    for m in (2, 3):                                       # 漏的线多过看见的：有一档正好是它的几分之一，别的又都是那一档的整数倍，那一档才是栏距
        q = d[np.abs(d - p / m) <= PITCH_TOL * p / m]
        if len(q) and np.all(np.abs(d / np.median(q) - np.round(d / np.median(q))) <= PITCH_TOL):
            return float(np.median(q))
    return p


def _finer(rows, cand, look, p) -> float:
    """实线隔一条才见一条，量出来的栏距就大了一倍：相邻两条正中间，六成以上的地方都有一道不穿字的虚线，栏距减半。"""
    ys = sorted(r["y"] for r in rows)
    mid = [_best_at((a + b) / 2, cand, look, p / 2) for a, b in zip(ys, ys[1:]) if abs(b - a - p) <= PITCH_TOL * p]
    seen = [c["score"] >= HALF and c["cross"] < WEAK_X * c["score"] and c["clear"] >= 2 * CLEAR for c in mid]
    return p / 2 if len(mid) >= 3 and sum(seen) >= 0.6 * len(mid) else p


def _best_at(y, cand, look, p):
    """等距位置 y 上最像线的候选；曲线上没峰的，直接到那里去量。"""
    c = [*(c for c in cand if abs(c["y"] - y) <= PITCH_TOL * p), look(int(round(y)))]
    best = max(c, key=lambda c: c["score"] - c["cross"])
    if best["cross"] >= WEAK_X * best["score"]:            # 贴到了字上：在容差里上下挪一点，有不穿字的就用它
        c = [q for q in (*c, *(look(int(round(y + d * PITCH_TOL * p))) for d in (-0.7, 0.7))) if q["cross"] < WEAK_X * q["score"]]
        best = max(c, key=lambda c: c["score"] - abs(c["y"] - y) / p) if c else best
    return best


def _on_pitch(rows, cand, p) -> list[dict]:
    """虚线：曲线够高、几乎不穿字、离最近一条已定的横线恰好整数个栏距的候选，也当横线。由近到远认，栏距略有出入不会越积越多。"""
    out = list(rows)
    left = [c for c in cand if not any(c is r for r in rows) and c["score"] >= FAIR and c["cross"] < DASH_X]
    while left:
        d, c = min(((min(abs(c["y"] - r["y"]) for r in out), c) for c in left), key=lambda t: (t[0], t[1]["y"]))
        left = [q for q in left if q is not c]
        if d > 0.5 * p and abs(d / p - round(d / p)) <= PITCH_TOL * 1.5:
            out.append(c)
    return out


def _fill(rows, cand, look, p, lo, hi, bottom) -> list[dict]:
    """按栏距 `p` 补弱线：两条横线之间隔了几个栏距就找几条，头尾再往外推，推到找不到为止。
    `bottom`＝下版框内线的 y：离末条横线恰好整数个栏距的，也当一头用（到版框为止的几条补得上）。上版框不这样用：
    头一栏常比别的高，高出一倍时会切出假线。"""
    def ok(c, thr):
        return c["score"] >= thr and c["cross"] < WEAK_X * c["score"]
    ys = sorted(r["y"] for r in rows)
    out = []
    stops = list(ys)
    n = (bottom - ys[-1]) / p
    if n >= 1.5 and abs(n - round(n)) <= 2 * PITCH_TOL:
        stops.append(bottom)
    for a, b in zip(stops, stops[1:]):
        best = None
        for n in {int((b - a) // p), int((b - a) // p) + 1}:
            if n < 2 or abs((b - a) / n - p) > 1.5 * PITCH_TOL * p:
                continue
            got = [_best_at(a + (b - a) * i / n, cand, look, p) for i in range(1, n)]
            v = float(np.mean([c["score"] if ok(c, WEAK) else 0.0 for c in got]))
            if best is None or v > best[0]:
                best = (v, got)
        out += [c for c in best[1] if ok(c, WEAK)] if best else []
    ys = sorted([*ys, *(c["y"] for c in out)])
    for y, d in ((ys[0], -p), (ys[-1], p)):
        while lo < y + d < hi:
            c = _best_at(y + d, cand, look, p)
            faint = len(ys) >= RUN_OUT and c["score"] >= EDGE_FAINT and c["cross"] < DASH_X and c["clear"] >= 2 * CLEAR
            if not ((ok(c, EDGE) and c["clear"] >= CLEAR or faint) and lo < c["y"] < hi):
                break
            out.append(c)
            y = c["y"]
        if len(ys) >= RUN_OUT:                             # 外头几条都只剩残迹：到版框正好整数个栏距、每个位置上都有一点、又不穿字，一起补
            end = lo if d < 0 else hi
            got = []
            while lo < y + d < hi:
                got.append(_best_at(y + d, cand, look, p))
                y = got[-1]["y"]
            if len(got) >= 2 and all(ok(c, TRACE) and lo < c["y"] < hi for c in got) and abs(end - y) < 1.25 * p \
                    and np.median([c["clear"] for c in got]) >= 2 * CLEAR:
                out += got
    for c in out:
        c["sure"] = False
    return out


def _lone(rows, cand, look, p) -> list[dict]:
    """一长串等距的横线里，零星几处隔了整数个栏距：那里的线快印没了，只剩几个墨点，照等距补上；位置上压着字的不补。
    别的线都印得好好的（中位连续率到 `CRISP`），或一点墨也没有，就当真是一格两倍高，不补。史記、漢書金标 1,600 多页里没有真的两倍高的栏（2026-12-29）。"""
    ys = sorted(r["y"] for r in rows)
    n = np.diff(ys) / p
    k = np.round(n)
    if len(ys) < RUN_OUT or np.any(np.abs(n - k) > PITCH_TOL * k) or np.any(k < 1) or (k > 1).sum() > len(k) / 3 \
            or np.median([r["score"] for r in rows]) >= CRISP:
        return []
    got = [_best_at(a + (b - a) * i / m, cand, look, p) for a, b, m in zip(ys, ys[1:], k.astype(int)) for i in range(1, m)]
    return [{**c, "sure": False} for c in got if c["score"] > 0 and c["cross"] < DASH_X]


def _width(solid: np.ndarray, ys, xs) -> float:
    """沿线各处横向连着的墨有多宽，取中位数；线上没墨的地方不算。"""
    out = []
    for y, x in zip(ys, xs):
        hit = np.flatnonzero(solid[y, x - 2:x + 3])
        if len(hit):
            gap = np.flatnonzero(~solid[y])
            a = x - 2 + int(hit[0])
            k = int(np.searchsorted(gap, a))
            out.append((gap[k] if k < len(gap) else solid.shape[1]) - (gap[k - 1] if k else -1) - 1)
    return float(np.median(out)) if out else 0.0


def page_vlines(ink: np.ndarray, ft: int, fb: int, peaks: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """竖线：`peaks`＝低门槛找来的候选 `[(版框中高处 x, 斜率, 占有率)…]`，逐条微调到最贴线墨的位置，再看沿线连续率和穿字率。
    真竖线连续率 0.82 以上、穿字率 0.013 以下；字的竖笔凑成的不到 0.6，粗版框边穿字率 0.15 以上（四页金标和八页调参页）。
    断续的竖线低到 0.7，但不穿字：205 页里连续率 0.55–0.8 的 6 条候选全是真线（2026-12-29）。更淡的低到 0.43，看左右空不空：
    129 页里真线有墨而两旁空着的比例最低 0.38，字的竖笔凑成的最高 0.18。"""
    H, W = ink.shape
    sc = _sc(W)
    see = _seen(ink)
    solid = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)).astype(bool)
    near = cv2.dilate(ink, np.ones((1, 3), np.uint8)).astype(bool)
    ys, yc = np.arange(ft, fb, 2), (ft + fb) / 2
    y4 = ys[::4]
    found = []
    for x, s, occ in peaks:
        best = (-1.0, x, s)
        for ds in np.linspace(-0.006, 0.006, 9):
            for d in range(-sc(8), sc(8) + 1):
                xs = np.round(x + d + (s + ds) * (y4 - yc)).astype(int)
                ok = (xs >= 0) & (xs < W)
                v = float(near[y4[ok], xs[ok]].sum()) / len(y4) - 0.0005 * abs(d)
                if v > best[0]:
                    best = (v, x + d, s + ds)
        _, xb, sb = best
        m = sc(14)
        if not m < xb < W - m:
            continue
        xs = np.clip(np.round(xb + sb * (ys - yc)).astype(int), m, W - m - 1)
        run = float(np.mean(see.any("ink", 1, xs - 2, xs + 3, ys)))
        cross = float(np.mean(see.any("core", 1, xs - sc(12), xs - sc(5), ys) & see.any("core", 1, xs + sc(6), xs + sc(13), ys)))
        bare = (see.any("ink", 1, xs - 2, xs + 3, ys) & ~see.any("ink", 1, xs - sc(12), xs - sc(5), ys) & ~see.any("ink", 1, xs + sc(6), xs + sc(13), ys))
        bar = (see.any("ink", 1, xs - sc(12), xs - sc(5), ys) & see.any("ink", 1, xs + sc(6), xs + sc(13), ys)
               & ~see.any("ink", 1, xs - sc(60), xs - sc(45), ys) & ~see.any("ink", 1, xs + sc(46), xs + sc(61), ys))
        faint = bar.mean() <= V_BAR and bare.mean() >= V_BARE and np.mean([q.mean() >= 0.15 for q in np.array_split(bare, 24)]) >= V_EVEN
        if (run >= V_RUN and cross < CROSS or (run >= V_DASH or faint) and cross < (CROSS if faint and bare.mean() >= V_PLAIN else DASH_X)) and _width(solid, ys[::8], xs[::8]) <= sc(V_W):
            found.append((float(xb), float(sb), run))
    out: list[tuple[float, float, float]] = []
    for v in sorted(found, key=lambda v: -v[2]):
        if all(abs(v[0] - o[0]) > sc(40) for o in out):
            out.append(v)
    return sorted(out)


def groups(ink: np.ndarray, ft: int, fb: int, spans: list[tuple[int, int]]) -> list[list[int]]:
    """相邻竖栏里横线对得上的归一块：返回 `[[spans 下标…]…]`，不成表的竖栏（正文列、版心条）不在里面。

    先各栏自己找横线；相邻两栏在交界处逐条对，少的那栏有六成对得上就是同一块。自己找不到两条的，看它在邻块的
    横线位置上是不是一半以上看得见线，是就并进去。"""
    H, W = ink.shape
    sc = _sc(W)
    own = [page_rows(ink, ft, fb, [s]) for s in spans]

    def at(i, x):                                          # 第 i 栏各横线延到 x 处的 y
        xm = (spans[i][0] + spans[i][1]) / 2
        return [r["per"][0][0] + r["per"][0][1] * (x - xm) for r in own[i]]

    def same(i, j):
        a, b = at(i, (spans[i][1] + spans[j][0]) / 2), at(j, (spans[i][1] + spans[j][0]) / 2)
        a, b = (a, b) if len(a) <= len(b) else (b, a)
        return len(a) >= 2 and sum(any(abs(y - z) <= sc(16) for z in b) for y in a) >= 0.6 * len(a)
    n = len(spans)
    ok = [len(o) >= 2 for o in own]
    out: list[list[int]] = []
    for i in range(n):
        if ok[i] and out and out[-1][-1] == i - 1 and same(i - 1, i):
            out[-1].append(i)
        elif ok[i]:
            out.append([i])
    see = _seen(ink)

    def joins(i, g):
        rows = page_rows(ink, ft, fb, [spans[k] for k in g])
        hit, xm, trace = 0, (spans[i][0] + spans[i][1]) / 2, []
        k = 0 if g[0] > i else -1
        gm = (spans[g[k]][0] + spans[g[k]][1]) / 2
        for r in rows:
            y, sl = r["per"][k][:2]
            _, _, run, cross, _ = refine(see, spans[i][0] + sc(6), spans[i][1] - sc(6), y + sl * (xm - gm), sl, sc, sc(12))
            hit += (run >= SEEN and cross < CROSS) or (run >= DASH and cross < DASH_X)
            trace.append((run, cross))
        if rows and hit >= 0.5 * len(rows):
            return True
        if len(rows) < RUN_OUT:
            return False
        d = float(np.median(np.diff([r["per"][k][0] for r in rows]))) / 2           # 淡得只剩残迹：和两线正中间处比（那里是字的不算线墨）
        mid = [q[2] * (q[3] < CROSS / 2) for q in (refine(see, spans[i][0] + sc(6), spans[i][1] - sc(6), r["per"][k][0] + d + r["per"][k][1] * (xm - gm),
                                                          r["per"][k][1], sc, sc(12)) for r in rows[:-1])]
        run, cross = np.mean(trace, axis=0)
        return bool(run >= max(TRACE, TRACE_BY * float(np.mean(mid))) and cross < CROSS / 2)
    def real(g):                                           # 一两列正文里「三」「一」的横画也能凑出两条，窄的要成等距的一串才算
        wide = spans[g[-1]][1] - spans[g[0]][0] >= sc(300)
        return wide or any(len(own[i]) >= 4 and _pitch([r["per"][0][0] for r in own[i]]) for i in g)

    def free(i, g):
        """不在别的块里；或者自成一块、又靠不住：看见的横线只有零星几条，混进一条字的横画就和邻栏对不上六成；或者很窄、横线也不等距，全是字的横画。"""
        q = next((q for q in out if i in q), None)
        return q is None or len(q) == 1 and q is not g and (len(own[i]) <= 0.6 * max(len(own[k]) for k in g) or not real(q))
    for g in list(out):
        if not any(g is q for q in out):
            continue
        for step in (-1, 1):
            i = (g[0] if step < 0 else g[-1]) + step
            while 0 <= i < n and free(i, g) and joins(i, g):
                out = [q for q in out if q is g or i not in q]
                g.insert(0, i) if step < 0 else g.append(i)
                i += step

    def flush(g, h):
        """紧挨着的两块，横线条数相同、在交界处对得上（至多一条贴歪了）：一张表，只是交界的那一栏自己看不全。"""
        g_rows, h_rows = (page_rows(ink, ft, fb, [spans[k] for k in q]) for q in (g, h))
        xa, xb, x = (sum(spans[g[-1]]) / 2, sum(spans[h[0]]) / 2, (spans[g[-1]][1] + spans[h[0]][0]) / 2)
        off = [abs(a["per"][-1][0] + a["per"][-1][1] * (x - xa) - b["per"][0][0] - b["per"][0][1] * (x - xb)) > sc(16) for a, b in zip(g_rows, h_rows)]
        return len(g_rows) == len(h_rows) >= 4 and sum(off) <= 1

    def between(g, i, h):
        """夹在两块中间、自己看不见线的一栏：两边的横线条数相同、隔着它也对得齐，字又不压在这些位置上，就是同一张表的线在这一栏太淡。"""
        g_rows, h_rows = (page_rows(ink, ft, fb, [spans[k] for k in q]) for q in (g, h))
        if len(g_rows) != len(h_rows) or len(g_rows) < 3:
            return False
        xa, xb, xm = (sum(spans[k]) / 2 for k in (g[-1], h[0], i))
        for a, b in zip(g_rows, h_rows, strict=True):
            (ya, sa), (yb, sb) = a["per"][-1][:2], b["per"][0][:2]
            if abs(ya + sa * (xm - xa) - yb - sb * (xm - xb)) > sc(24):
                return False
            if refine(see, spans[i][0] + sc(6), spans[i][1] - sc(6), (ya + yb) / 2, (yb - ya) / (xb - xa), sc, sc(12))[3] >= 2 * CROSS:
                return False
        return True
    out = [g for g in out if real(g)]
    k = 0
    while k + 1 < len(out):
        g, h = out[k], out[k + 1]
        if h[0] - g[-1] == 2 and between(g, g[-1] + 1, h):
            out[k:k + 2] = [[*g, g[-1] + 1, *h]]
        elif h[0] - g[-1] == 1 and flush(g, h):
            out[k:k + 2] = [[*g, *h]]
        else:
            k += 1
    return out


def group_rows(ink: np.ndarray, ft: int, fb: int, spans: list[tuple[int, int]], like=()) -> list[dict]:
    """一块表的横线：几栏一起定（`page_rows`）。一起定出来的寥寥无几，而其中一栏自己就有一长串等距的，用那一栏的，别的栏照它推。
    `like`：同一张表别的页是什么样子（`common_shapes`），本页的线太淡时照它补。"""
    rows = page_rows(ink, ft, fb, spans, like)
    if len(spans) < 2 or len(rows) >= RUN_OUT:
        return rows
    own = [page_rows(ink, ft, fb, [s], like) for s in spans]
    i = max(range(len(spans)), key=lambda k: len(own[k]))
    if len(own[i]) < max(RUN_OUT, 2 * len(rows)) or not _pitch([r["per"][0][0] for r in own[i]]):
        return rows
    sc, see = _sc(ink.shape[1]), _seen(ink)
    sl = float(np.median([r["per"][0][1] for r in own[i]]))
    xm = [(a + b) / 2 for a, b in spans]
    out = []
    for r in own[i]:
        y0, per = r["per"][0][0], []
        for k, (a, b) in enumerate(spans):
            y = y0 + sl * (xm[k] - xm[i])
            q = refine(see, a + sc(6), b - sc(6), y, sl, sc, sc(12))
            per.append(r["per"][0] if k == i else (q[0], q[1], round(q[2], 3), False) if q[2] >= SEEN else (y, sl, round(q[2], 3), True))
        out.append({**r, "per": per})
    return out


def shapes(grid: dict | None) -> list[list[float]]:
    """一页的 `table_grid` → 各块表的横线位置，占版框高的几分之几。各栏条数不一的、不到 4 条的不算。"""
    if not grid or not grid.get("frame"):
        return []
    ft, fb = grid["frame"]
    tabs: dict[int, list[list[float]]] = {}
    for s in grid.get("strips") or []:
        if s["kind"] == "table" and s.get("cells"):
            tabs.setdefault(s.get("tab") or 1, []).append([h["a"] for h in s["hl"]])
    return [((np.mean(q, 0) - ft) / (fb - ft)).tolist() for q in tabs.values() if len({len(x) for x in q}) == 1 and len(q[0]) >= 4]


def same_shape(a: list[float], b: list[float]) -> bool:
    """条数一样，整体挪到一起以后，处处差不到版框高的 `SHAPE_TOL`。"""
    x, y = np.array(a), np.array(b)
    return len(x) == len(y) and float(np.abs((x - x[0]) - (y - y[0])).max()) < SHAPE_TOL


def common_shapes(pages: list[list[list[float]]]) -> list[list[float]]:
    """邻近几页（每页是 `shapes` 的结果）共有的样子：至少两页一样的才算，取中位。"""
    kinds: list[list[tuple[int, list[float]]]] = []
    for p, page in enumerate(pages):
        for t in page:
            k = next((k for k in kinds if same_shape(k[0][1], t)), None)
            kinds.append([(p, t)]) if k is None else k.append((p, t))
    return [np.median([t for _, t in k], 0).tolist() for k in kinds if len({p for p, _ in k}) >= 2]


def _as_like(rows: list[dict], look, like, h: int, sc) -> list[dict]:
    """`like`：同一张表别的页的横线位置（占版框高的几分之几）。同一张表各页的栏高几乎一样，本页看得见的线大多合得上，就照它把看不见的补齐、
    把合不上的去掉；合不上，或者本页自己印得清楚、栏却少得多的，原样不动。"""
    near = sc(14)
    seen = [r for r in rows if r["score"] >= FAIR]
    if len(seen) < 3:
        return rows
    own = np.array([r["y"] for r in seen], float)
    best = None
    for shape in like:
        c = np.asarray(shape, float) - 0.5
        for k in np.linspace(0.98, 1.02, 9):
            for d in range(-sc(40), sc(40) + 1, 2):
                t = (c * k + 0.5) * h + d
                if t[0] < 0 or t[-1] >= h:
                    continue
                far = np.abs(np.subtract.outer(own, t)).min(1)
                hit = int((far <= near).sum())
                v = (3 * hit - 0.3 * len(t), -float(np.minimum(far, near).mean()))
                if best is None or v > best[0]:
                    best = (v, t, hit)
    if best is None:
        return rows
    _, t, hit = best
    if hit < max(5, 0.75 * len(own), 0.25 * len(t)):
        return rows
    if len(t) > 1.5 * len(rows) and np.median([r["score"] for r in seen]) >= 0.8:
        return rows
    for _ in range(2):                                     # 拿合得上的几条把整个样子再对准一次
        k = np.abs(np.subtract.outer(own, t)).argmin(1)
        ok = np.abs(own - t[k]) <= near
        far_apart = ok.sum() >= 4 and np.ptp(t[k][ok]) > 0.4 * h
        t = np.polyval(np.polyfit(t[k][ok], own[ok], 1), t) if far_apart else t + float(np.median((own - t[k])[ok]))
    out = []
    for y in t:
        r = min(rows, key=lambda r: abs(r["y"] - y))
        if abs(r["y"] - y) <= (near if r["score"] >= SEEN else near / 2):
            out.append(r)
            continue
        c = look(y)
        if c["cross"] >= DASH_X:                           # 那里有字：不认量到的位置，照推的放
            c["raw"] = [(q[0], q[1], 0.0, *q[3:]) for q in c["raw"]]
        out.append({**c, "y": float(y), "sure": False})
    return out


def page_rows(ink: np.ndarray, ft: int, fb: int, spans: list[tuple[int, int]], like=()) -> list[dict]:
    """几条竖栏（`[(x0, x1)…]`，左上原点）共有的横线，自上而下：
    `[{"score": 整页连续率, "sure": bool, "per": [(y, 斜率, 连续率, interp)…与 spans 同序]}…]`。`like` 见 `_as_like`。"""
    H, W = ink.shape
    sc = _sc(W)
    see = _seen(ink)
    pad = sc(6)
    sp = [(x0 + pad, x1 - pad) for x0, x1 in spans]
    if not sp or min(b - a for a, b in sp) < sc(40) or fb - ft < sc(300):
        return []
    for a, b in sp:
        if (a, b, ft, fb) not in see.prof:
            see.prof[a, b, ft, fb] = cv2.dilate(row_profile(ink, a, b, ft, fb, sc).reshape(-1, 1), np.ones((sc(13), 1))).ravel()
    prof = [see.prof[a, b, ft, fb] for a, b in sp]
    wd = np.array([min(b - a, sc(400)) for a, b in sp], float)
    xm = np.array([(a + b) / 2 for a, b in sp])
    xc = (min(a for a, _ in sp) + max(b for _, b in sp)) / 2
    best = None
    for sl in np.linspace(-0.02, 0.02, 41):
        S = sum(w * np.roll(q, -int(round(sl * (x - xc)))) for q, w, x in zip(prof, wd, xm)) / wd.sum()
        v = float(np.sort(S)[-sc(200):].sum())
        if best is None or v > best[0] + 1e-9 or (abs(v - best[0]) <= 1e-9 and abs(sl) < abs(best[1])):
            best = (v, float(sl), S)
    _, sl, S = best
    m = sc(25)

    def look(y):
        per = [refine(see, a, b, ft + y + sl * (x - xc), sl, sc, sc(12)) for (a, b), x in zip(sp, xm)]
        score = float(np.dot(wd, [p[2] for p in per]) / wd.sum())
        cross = float(np.dot(wd, [p[3] for p in per]) / wd.sum())
        clear = float(np.dot(wd, [p[4] for p in per]) / wd.sum()) / max(score, 1e-6)
        return {"y": y, "score": score, "cross": cross, "clear": clear, "raw": per}

    def inside(c):                                         # 贴着版框的是内框线，不是横栏线
        return ft + sc(30) < np.median([q[0] for q in c["raw"]]) < fb - sc(30)
    cand = [look(y) for y in _peaks(S, CAND, sc(40), m, fb - ft - m)]
    cand = [c for c in cand if inside(c)]
    rows = [c for c in cand if c["score"] >= SURE and c["cross"] < CROSS]
    for r in rows:
        r["sure"] = True
    p = _pitch([r["y"] for r in rows])
    if not p and rows:                                     # 实线太少量不出栏距（整页多是虚线）：连同像样的虚线一起量
        p = _pitch([c["y"] for c in cand if c["score"] >= FAIR and c["cross"] < DASH_X])
    if not p and len(rows) == 2:                           # 只看见两条，而上下版框离它们也正好是整数个栏距
        d = rows[1]["y"] - rows[0]["y"]
        n = [rows[0]["y"] / d, (fb - ft - sc(25) - rows[1]["y"]) / d]
        if all(q > 0.5 and abs(q - round(q)) <= PITCH_TOL for q in n):
            p = float(d)
    if p:
        p = _finer(rows, cand, look, p)
        rows = _on_pitch(rows, cand, p)
        rows += [c for c in _fill(rows, cand, look, p, m, fb - ft - m, fb - ft - sc(25)) if inside(c)]
        rows += _lone(rows, cand, look, p)
        for r in rows:
            r.setdefault("sure", False)
    rows.sort(key=lambda r: r["y"])
    if p and len(spans) > 1:                               # 离版框不到四分之一栏距的，是印歪了的内框线
        rows = [r for r in rows if 0.25 * p < r["y"] < fb - ft - 0.25 * p]
    if like:
        base = rows or [{**c, "sure": False} for c in cand if c["score"] >= FAIR and c["cross"] < DASH_X]     # 整页都是虚线、一条实的也没有
        got = _as_like(base, look, like, fb - ft, sc)
        rows = got if got is not base else rows
    for r in rows:                                         # 某栏贴到了旁边的字上：和左右两栏连起来的线差得远，自己又不如它们连续
        q = r["raw"]
        for i in range(1, len(q) - 1):
            y = np.interp(xm[i], [xm[i - 1], xm[i + 1]], [q[i - 1][0], q[i + 1][0]])
            if abs(q[i][0] - y) > sc(9) and q[i][2] < min(q[i - 1][2], q[i + 1][2]) and min(q[i - 1][2], q[i + 1][2]) >= SEEN:
                q[i] = (*q[i][:2], 0.0, *q[i][3:])
    _unstray(rows, xm, sl, xc, lambda i, y: refine(see, *sp[i], y, sl, sc, sc(5)), lambda i, q: _to_ends(ink, *sp[i], q, sc), sc)
    out = []
    for r in rows:
        # 没看见的栏：由看见的栏拟合的整页线推位置；都是虚线、没有一栏算看见的，用虚线够像样的栏
        run = SEEN if any(q[2] >= SEEN for q in r["raw"]) else DASH
        ys = [q[0] - (ft + sl * (x - xc)) for q, x in zip(r["raw"], xm) if q[2] >= run]
        if not ys:                                         # 更淡的：各栏量到的位置彼此说得拢，就用它们，否则用等距推的位置
            faint = [q[0] - (ft + sl * (x - xc)) for q, x in zip(r["raw"], xm) if q[2] >= WEAK]
            ys = faint if len(faint) >= 2 and np.ptp(faint) <= sc(6) else []
        off = float(np.median(ys)) if ys else float(r["y"])
        out.append({"score": round(r["score"], 3), "cross": round(r["cross"], 3), "sure": r["sure"],
                    "per": [(q[0], q[1], round(q[2], 3), False) if q[2] >= SEEN else (ft + off + sl * (x - xc), sl, round(q[2], 3), True)
                            for q, x in zip(r["raw"], xm)]})
    return out
