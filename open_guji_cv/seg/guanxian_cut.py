"""官衔页名单列的列内切分（CV2 2026-12-25，史記 41 册第 1 页摸底）。

官衔页（欽定四庫全書＋「詳校官侍讀學士臣陸伯焜」这类校官衔名短列）的每条名单列是：
固定官衔段 k 个大字（詳校官侍讀學士＝7、覆校官中書＝5、校對官中書＝5、謄錄監生＝4、洗馬＝2）＋小字「臣」半格＋人名 n 个大字
（人名 2–3 字；洗馬列后面接「王垣修覆勘」5 字）。字挤得很密、笔画常连成一整段，「臣」又斜贴在上一个字右下，
职名页分支按墨带数不准（士臣并一格、官校叠框、伯焜切三段）。

本模块不读参校本、不认字，只用「官衔段字数固定＋人名 2/3 字」这几种模板当字数先验：
1. 墨行按空白切成若干**行段**（`_runs`）；
2. 每种模板（`TEMPLATES`）：行段切成若干格，切点只落在**左道**投影（列左 62% 宽的墨，不含贴在右边的「臣」）的谷底，
   格长跟期望字距比，太短的格重罚；字距逐列拟合（`P_GRID`×`RHO_GRID`，人名字距可比官衔窄）；
3. 代价最小的模板就是本列的字数；「臣」格的墨应落在右道（左道占比大的罚分，区分「洗馬＋臣＋五字」与「四字＋臣＋三字」）；
4. 格框按墨连通块的中心归格（「臣」只收右道小块，所以它与上一字 y 方向可以交叠）。

只对标成官衔页型的页调（`row_segment._run_roster` 读 `gate.flags` 里的 `page_kind_guanxian`）。
挑不准的列（代价高、或与总格数不同的次优模板代价差太小）`ok=False`，调用方不硬切、留给人审。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage as ndi

#: 模板 (官衔段大字数 k, 人名大字数 n)；官衔段后固定一个小字「臣」。
TEMPLATES: tuple[tuple[int, int], ...] = ((7, 2), (7, 3), (5, 2), (5, 3), (4, 2), (4, 3), (2, 5))
SMALL_W = 0.62         # 小字「臣」格长 / 大字字距
LANE_FRAC = 0.62       # 左道：列内墨横向范围左起这一比例
RUN_GAP = 3            # 行段：容许的空白行数
P_GRID = tuple(float(x) for x in np.arange(0.85, 1.25, 0.03))
RHO_GRID = (1.0, 0.9, 0.8, 1.15, 1.3)    # 人名字距 / 官衔字距（洗馬列「修覆勘」字大，可大于 1）
MIN_PIECE = 0.8        # 格长低于期望的这一比例重罚
SPECK = 25             # 小于此面积的墨块当噪点
CHEN_OFF_MIN = 0.12    # 「臣」格墨心比其余墨偏右不到这个列宽比例就罚
CHEN_OFF_W = 4.0
CHEN_CLEAN = 0.06      # 免罚所需的字数拟合代价上限
CHEN_NARROW = 0.55     # 「臣」格行内墨宽占列墨宽不超过此比例＝小字，不看偏右
HALF_NARROW = 0.62     # 大字格框比同列大字中位宽度窄于此：疑似右（左）半落在邻格
SPLIT_H = 1.2          # 墨块高于这么多字距＝两字连笔，按格切线逐行拆
CLIP_TOL = 0.12        # 格框纵向最多越过本格切线这么多字距
COST_MAX = 0.35        # 最优模板每格代价超过它：挑不准
MARGIN_MIN = 0.02      # 与「总格数不同」的次优模板的代价差小于它：挑不准


@dataclass
class GuanxianCut:
    """一列的切分：`items` 每格 (y0, x0, y1, x1)（列图坐标，左上原点），自上而下；`small` 是「臣」格下标。"""
    items: list[tuple[int, int, int, int]] = field(default_factory=list)
    template: tuple[int, int] = (0, 0)
    small: int = -1
    cost: float = 0.0
    margin: float = 0.0
    ok: bool = False
    why: str = ""


def _smooth(p: np.ndarray, k: int = 7) -> np.ndarray:
    return np.convolve(p, np.ones(k) / k, "same")


def _len_cost(ln: float, e: float, p: float, tol: float = 0.2) -> float:
    d = abs(ln - e) / p
    c = 4 * max(0.0, d - tol) ** 2
    if ln < MIN_PIECE * e:
        c += 30 * ((MIN_PIECE * e - ln) / p) ** 2
    return c


def _split_run(s: int, t: int, exp: list[float], p: float, lp: np.ndarray, snap: float = 0.3):
    """行段 [s,t) 按期望长 exp 切成 len(exp) 片：比例切点吸附到左道谷底。返回 (代价, [(y0,y1)…])。"""
    q = len(exp)
    ln = t - s
    if q == 1:
        return _len_cost(ln, exp[0], p), [(s, t)]
    cum = np.cumsum([0.0] + list(exp)) / sum(exp) * ln + s
    cuts = [s]
    for i in range(1, q):
        c = cum[i]
        r = int(snap * exp[i - 1])
        lo = max(int(cuts[-1]) + 2, int(c - r))
        hi = min(t - 2, int(c + r))
        cuts.append(int(c) if hi <= lo else lo + int(np.argmin(lp[lo:hi + 1])))
    cuts.append(t)
    cost = sum(_len_cost(cuts[i + 1] - cuts[i], exp[i], p) for i in range(q))
    cost += 3.0 * sum(float(lp[min(c, len(lp) - 1)]) for c in cuts[1:-1])
    return cost, [(cuts[i], cuts[i + 1]) for i in range(q)]


def _dp_split(s: int, t: int, exp: list[float], p: float, lp: np.ndarray, mu: float = 3.0):
    """已定每段分几格后，行段内切点的精修 DP：长度代价＋切点处左道墨量。"""
    q = len(exp)
    if q == 1:
        return [(s, t)]
    ln = t - s
    inf = 1e18
    best = np.full((q + 1, ln + 1), inf)
    bk = np.zeros((q + 1, ln + 1), int)
    best[0, 0] = 0
    for k in range(1, q + 1):
        e = exp[k - 1]
        lo, hi = max(2, int(0.45 * e)), int(1.7 * e)
        for y in range(k * 2, ln + 1):
            if k < q and y >= ln - 1:
                continue
            a, b = max(0, y - hi), y - lo
            if b < a:
                continue
            prev = best[k - 1, a:b + 1]
            seg = y - np.arange(a, b + 1)
            c = prev + 4 * np.maximum(0, np.abs(seg - e) / p - 0.2) ** 2 + 30 * np.maximum(0, (MIN_PIECE * e - seg) / p) ** 2
            j = int(np.argmin(c))
            v = c[j]
            if k < q:
                v += mu * lp[s + y]
            best[k, y] = v
            bk[k, y] = a + j
    if best[q, ln] >= inf:
        return [(s + int(round(i * ln / q)), s + int(round((i + 1) * ln / q))) for i in range(q)]
    cuts = [ln]
    y = ln
    for k in range(q, 0, -1):
        y = bk[k, y]
        cuts.append(int(y))
    cuts = cuts[::-1]
    return [(s + int(cuts[i]), s + int(cuts[i + 1])) for i in range(q)]


def _fit(runs: list[tuple[int, int]], w: list[float], p: float, lp: np.ndarray, qmax: int = 12, skip_pen: float = 2.0):
    """把行段依次分给各格（每段分 q 格，噪点短段可跳过），返回 (代价, 每格 (y0,y1), 每段 ((s,t), 起格, 格数))。"""
    n = len(w)
    m = len(runs)
    inf = 1e18
    f = [[inf] * (n + 1) for _ in range(m + 1)]
    bk: list[list] = [[None] * (n + 1) for _ in range(m + 1)]
    f[0][0] = 0.0
    for j in range(m):
        s, t = runs[j]
        for i in range(n + 1):
            if f[j][i] >= inf:
                continue
            c = f[j][i] + skip_pen * ((t - s) / p)
            if c < f[j + 1][i]:
                f[j + 1][i] = c
                bk[j + 1][i] = (i, [])
            for q in range(1, min(qmax, n - i) + 1):
                cc, pieces = _split_run(s, t, [w[i + x] * p for x in range(q)], p, lp)
                c = f[j][i] + cc
                if c < f[j + 1][i + q]:
                    f[j + 1][i + q] = c
                    bk[j + 1][i + q] = (i, pieces)
    if f[m][n] >= inf:
        return None
    out: list = [None] * n
    asg = []
    i = n
    for j in range(m, 0, -1):
        pi, pieces = bk[j][i]
        for x, pc in enumerate(pieces):
            out[pi + x] = pc
        asg.append((runs[j - 1], pi, len(pieces)))
        i = pi
    return f[m][n], out, asg[::-1]


def _runs(rows: np.ndarray, gap: int = RUN_GAP) -> list[tuple[int, int]]:
    out = []
    y, h = 0, len(rows)
    while y < h:
        if rows[y]:
            s = y
            while y < h and (rows[y] or rows[y:y + gap + 1].any()):
                y += 1
            e = y
            while e > s and not rows[e - 1]:
                e -= 1
            out.append((s, e))
        else:
            y += 1
    return out


def _clean_ink(gray: np.ndarray, thr: int) -> np.ndarray:
    """列图 → 墨：去噪点、去贯通全列的竖线（版框残段）。"""
    ink = gray < thr
    lab, n = ndi.label(ink, structure=np.ones((3, 3)))
    if n == 0:
        return ink
    objs = ndi.find_objects(lab)
    area = ndi.sum(ink, lab, range(1, n + 1))
    ys = np.nonzero(ink.any(1))[0]
    span = int(ys[-1] - ys[0] + 1)
    keep = np.ones(n + 1, bool)
    keep[0] = False
    w = ink.shape[1]
    for i, o in enumerate(objs, 1):
        h, ww = o[0].stop - o[0].start, o[1].stop - o[1].start
        if area[i - 1] < SPECK or (h > 0.5 * span and ww < 0.12 * w):
            keep[i] = False
    return keep[lab] & ink


def ink_width(gray: np.ndarray, thr: int = 128) -> int:
    """列图墨的横向宽度（去噪后，列墨量 ≥12% 峰值的范围）；没有墨返回 0。"""
    ink = _clean_ink(gray, thr)
    if ink.sum() < 500:
        return 0
    cs = ink.sum(0)
    xs = np.nonzero(cs > 0.12 * cs.max())[0]
    return int(xs[-1] - xs[0] + 1)


def _one(ink: np.ndarray, runs, lp, xl, xb, xa, p0, tpl):
    k, n = tpl
    w = [1.0] * k + [SMALL_W] + [1.0] * n
    best = None
    for rho in RHO_GRID:
        w2 = [x if i <= k else rho for i, x in enumerate(w)]
        for f in P_GRID:
            p = p0 * f
            got = _fit(runs, w2, p, lp)
            if got is None:
                continue
            c = got[0] / len(w)
            if best is None or c < best[0]:
                best = (c, p, got[2], w2)
    if best is None:
        return None
    c, p, asg, w2 = best
    final: list = [None] * len(w)
    for (s, t), i, q in asg:
        if q:
            for x, pc in enumerate(_dp_split(s, t, [w2[i + x] * p for x in range(q)], p, lp)):
                final[i + x] = pc
    # 「臣」格的墨应比其余墨偏右（实测偏右 0.08–0.47 列宽；大字格 −0.28..0.23，多在 ±0.1）：偏得不够、且格内墨又宽（不像小字）的罚分
    a_, b_ = final[k]
    m = np.zeros(ink.shape[0], bool)
    m[a_:b_] = True
    if ink[m].any() and ink[~m].any():
        off = (np.nonzero(ink[m])[1].mean() - np.nonzero(ink[~m])[1].mean()) / max(1, xb - xa)
        cols_ = np.nonzero(ink[m].any(0))[0]
        narrow = (cols_[-1] - cols_[0] + 1) / max(1, xb - xa) <= CHEN_NARROW     # 小字居中（后汉书）：占列宽不到一半，不罚
        if not (narrow and c <= CHEN_CLEAN):      # 只有字数拟合本身很干净时才免罚；拟合勉强的仍按偏右判，免得把大字窄格当「臣」
            c += CHEN_OFF_W * max(0.0, CHEN_OFF_MIN - off)
    return c, p, final


def _regroup_halves(parts: list, k: int, p: float, m: int) -> None:
    """左右结构字（伯、孫…）右半笔画常落在下一格的切线里：格框明显偏窄的大字格，
    把相邻格里紧贴它左／右缘、纵向落在它附近的墨块并过来（原地改 `parts`）。"""
    def box(s):
        xs = [q for q in parts if q[0] == s]
        return None if not xs else (min(q[1] for q in xs), min(q[2] for q in xs), max(q[3] for q in xs), max(q[4] for q in xs))
    big = [box(s) for s in range(m) if s != k]
    ws = [b[3] - b[1] for b in big if b is not None]
    if len(ws) < 3:
        return
    med = float(np.median(ws))
    for s in range(m):
        b = box(s)
        if s == k or b is None or (b[3] - b[1]) >= HALF_NARROW * med:
            continue
        for t in (s - 1, s + 1):
            if t < 0 or t >= m or t == k:
                continue
            mine = [q for q in parts if q[0] == t]
            if len(mine) < 2:
                continue
            for q in mine:
                right = q[2] >= b[3] - 0.15 * med and q[2] <= b[3] + 0.1 * med
                left = q[4] <= b[1] + 0.15 * med and q[4] >= b[1] - 0.1 * med
                cy = (q[1] + q[3]) / 2
                if (right or left) and b[0] - 0.2 * p <= cy <= b[2] + 0.6 * p:
                    nb = (min(b[0], q[1]), min(b[1], q[2]), max(b[2], q[3]), max(b[3], q[4]))
                    if nb[3] - nb[1] <= 1.25 * med:
                        q[0] = s
                        b = nb
                        break


def cut_column(gray: np.ndarray, thr: int = 128) -> GuanxianCut:
    """一条官衔页名单列图（灰度，左上原点）→ `GuanxianCut`。"""
    ink = _clean_ink(gray, thr)
    if ink.sum() < 500:
        return GuanxianCut(why="没有墨")
    runs = _runs(ink.any(1))
    cs = ink.sum(0)
    xs = np.nonzero(cs > 0.12 * cs.max())[0]
    xa, xb = int(xs[0]), int(xs[-1]) + 1
    xl = int(xa + LANE_FRAC * (xb - xa))
    lp = _smooth(ink[:, :xl].sum(1).astype(float))
    lp = lp / (lp.max() + 1e-9)
    lens = sorted(t - s for s, t in runs)
    lo = lens[:max(1, (len(lens) + 1) // 2)]
    pw = 0.8 * (xb - xa)
    p0 = float(np.median(lo))
    if p0 < 0.5 * pw or p0 > 1.5 * pw:
        p0 = pw
    res = []
    for tpl in TEMPLATES:
        got = _one(ink, runs, lp, xl, xb, xa, p0, tpl)
        if got is not None:
            res.append((got[0], tpl, got))
    if not res:
        return GuanxianCut(why="模板都装不下")
    res.sort(key=lambda r: r[0])
    c, tpl, (_, p, pieces) = res[0]
    tot = sum(tpl) + 1
    others = [r[0] for r in res[1:] if sum(r[1]) + 1 != tot]
    margin = (min(others) - c) if others else 1.0
    # 格框：墨连通块中心归格（「臣」只收右道小块）
    lab, _n = ndi.label(ink, structure=np.ones((3, 3)))
    objs = ndi.find_objects(lab)
    m = len(pieces)
    k = tpl[0]
    boxes: list = [None] * m
    parts: list = []                 # (格号, y0, x0, y1, x1)：每个墨块归哪一格
    for i, o in enumerate(objs, 1):
        if (lab[o] == i).sum() < 12:
            continue
        y0, y1, x0, x1 = o[0].start, o[0].stop, o[1].start, o[1].stop
        cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
        dist = [0.0 if pieces[j][0] <= cy < pieces[j][1] else min(abs(cy - pieces[j][0]), abs(cy - pieces[j][1])) for j in range(m)]
        s = int(np.argmin(dist))
        if dist[s] > 0.3 * p:        # 离所有格都远的墨块（墨渍、框线碎屑）不收，免得把末格框拉长
            continue
        if (pieces[k][0] - 0.35 * p <= cy <= pieces[k][1] + 0.35 * p and cx > xl
                and (y1 - y0) < 0.9 * p and (x1 - x0) < 0.9 * p):
            s = k
        if s != k and (y1 - y0) > SPLIT_H * p:
            # 块比一个字还高（两字的笔画连在一起）：按各格的切线逐行分开，每段归所在格
            ys_, xs_ = np.nonzero(lab[o] == i)
            row_piece = np.empty(len(ys_), int)
            for n_, yy in enumerate(ys_ + y0):
                j = next((j for j in range(m) if pieces[j][0] <= yy < pieces[j][1]), None)
                if j is None:
                    j = int(np.argmin([min(abs(yy - pieces[j][0]), abs(yy - pieces[j][1])) for j in range(m)]))
                if j == k:
                    j = k - 1 if yy < (pieces[k][0] + pieces[k][1]) / 2 else k + 1
                row_piece[n_] = min(max(j, 0), m - 1)
            for j in np.unique(row_piece):
                sel = row_piece == j
                if sel.sum() < 12:
                    continue
                parts.append([int(j), int(ys_[sel].min() + y0), int(xs_[sel].min() + o[1].start),
                              int(ys_[sel].max() + y0 + 1), int(xs_[sel].max() + o[1].start + 1)])
            continue
        # 连着邻字的笔画（块跨过切线）只收本格切线上下 CLIP_TOL×字距以内的那部分
        if s != k:
            ylo, yhi = pieces[s][0] - CLIP_TOL * p, pieces[s][1] + CLIP_TOL * p
            ys_, xs_ = np.nonzero(lab[o] == i)
            keep = (ys_ + y0 >= ylo) & (ys_ + y0 < yhi)
            if not keep.any():
                continue
            y0, y1 = int(ys_[keep].min() + y0), int(ys_[keep].max() + y0 + 1)
            x0, x1 = int(xs_[keep].min() + o[1].start), int(xs_[keep].max() + o[1].start + 1)
        parts.append([s, y0, x0, y1, x1])
    _regroup_halves(parts, k, p, m)
    for s, y0, x0, y1, x1 in parts:
        b = boxes[s]
        boxes[s] = (y0, x0, y1, x1) if b is None else (min(b[0], y0), min(b[1], x0), max(b[2], y1), max(b[3], x1))
    out = GuanxianCut(items=[b for b in boxes if b is not None], template=tpl, small=k, cost=float(c), margin=float(margin))
    if any(b is None for b in boxes):
        out.why = "有格没分到墨"
        return out
    if c > COST_MAX:
        out.why = f"代价 {c:.2f} 超过 {COST_MAX}"
    elif margin < MARGIN_MIN:
        out.why = f"与次优字数的代价差 {margin:.3f} 太小"
    else:
        out.ok = True
    return out
