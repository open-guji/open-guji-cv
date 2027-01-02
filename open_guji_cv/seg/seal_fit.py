"""大印压着的题署列：按整理本字数一次找齐所有字框（2027-01-01，CV2）。

卷首页的大印盖住两三列题名、撰者行。原来的办法先抹印泥点再按连通块并字，残点会被当成字、字的碎笔会并错，
一处错后面全错（史記卷首页的人钉多半为此）。这里字数已知（整理本这一列的字数），不从块往上并：
先取出像笔画的墨，再一遍动态规划摆 N 个互不相叠的字框，代价＝框里的墨铺不满列宽＋框太高太扁＋框线落在墨上
（听字间判官）＋漏在框外的墨。字距疏密不限，印泥残点漏在框外只罚一点。

只依赖 numpy、cv2；判官由调用方传进来。"""
from __future__ import annotations

import numpy as np

REF_PER = 119.0      # 笔画粗细、去框线的像素量在这个字距上调的，别的字距按比例缩放
STEP = 4             # 框线的步长
H_MIN, H_MAX = 0.35, 1.45     # 字框高（倍字距）
COVER_W = 2.0        # 框里有墨的列宽不到六成
TALL_W, FLAT_W = 4.0, 2.0     # 框高过 1.05、矮过 0.7（横画铺满列宽的「一」不算矮）
CUT_W, JUDGE_W = 1.5, 3.0     # 框线压在墨上；判官说这里不是字间
LOOSE_W = 8.0        # 漏在框外的墨（以一个字的墨量计）
GIVE_UP = 3.0        # 每字代价高过这个就认不出（印泥糊住整列），交回原来的切法
FAINT = 0.35         # 首框的墨不到各框中位的这么多：多半是印边残点，遮掉后不明显更差就换
RIM = 0.5            # 墨多的残块只出在印的上边（离列顶半格内）；再往下的是字
TAKE_MIN, TAKE_GAP, TAKE_H = 0.15, 0.2, 1.1     # 收回漏在框外的笔画（倍字距）：块长边、离框、收完的框高
LEFT_OUT = 0.5       # 印以下的干净处，两框之间漏下这么多墨（倍各框中位）：那是一个字，字数对不上，不认


def strokes(img: np.ndarray, per: float, cleaned: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """(像笔画的墨, 只去了长竖条的墨)，0/1。前者去掉界行与印框的长竖条、版框的横条、比笔画细或小的印泥点，拿来摆框；
    后者笔画是全的，摆好后拿来定框的四边。
    `cleaned`：列图已去过印泥（`seg.seal_clean`），剩下的基本是字，只磨掉碎点：细笔画、网点扫描的虚笔画都留着。"""
    import cv2
    f = per / REF_PER
    b = (img < 128).astype(np.uint8)
    h, w = b.shape
    v = cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((max(3, round(9 * f)), 1), np.uint8))
    v = cv2.morphologyEx(v, cv2.MORPH_OPEN, np.ones((int(1.9 * per), 1), np.uint8))
    b = b * (1 - cv2.dilate(v, np.ones((1, 5), np.uint8)))

    def opened(k: int, b: np.ndarray = b) -> np.ndarray:
        o = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        _n, lab, s, _c = cv2.connectedComponentsWithStats(o, connectivity=8)
        y, ww, hh = s[:, cv2.CC_STAT_TOP], s[:, cv2.CC_STAT_WIDTH], s[:, cv2.CC_STAT_HEIGHT]
        keep = np.maximum(ww, hh) > 0.3 * per
        keep &= ~((hh < 0.2 * per) & ((y + hh < 0.35 * per) | (y > h - 0.6 * per)))      # 列端的版框
        keep &= ~((ww < 0.18 * per) & (hh > 0.9 * per))                                   # 界行残段
        keep[0] = False
        # 宽一点的界行、印框残段（连着印泥点）：同一段高度里几乎没有别的笔画才算，「中」「引」的竖旁边总有墨
        rows = (keep[lab]).sum(1)
        for i in np.flatnonzero(keep & (ww < 0.25 * per) & (hh > 0.85 * per)):
            if rows[y[i]:y[i] + hh[i]].sum() < 1.35 * s[i, cv2.CC_STAT_AREA]:
                keep[i] = False
        return keep[lab].astype(np.uint8)
    if cleaned:
        return opened(max(2, round(2 * f)), cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))), b
    thick, thin = opened(max(2, round(4 * f))), opened(max(2, round(3 * f)))
    return (thin if thick.sum() < 0.45 * thin.sum() else thick), b       # 这一列字本来就细：换小一号的核


def _place(s: np.ndarray, n: int, per: float, judge) -> tuple[list[tuple[int, int]], float] | None:
    h, w = s.shape
    rows = s.sum(1).astype(float)
    ys = np.arange(0, h, STEP)
    m = len(ys)
    lo, hi = max(1, int(H_MIN * per / STEP)), int(H_MAX * per / STEP)
    if m <= n * lo:
        return None
    cum = np.r_[0.0, np.cumsum(rows)]
    un = LOOSE_W * cum[ys] / (0.35 * per * per)
    end = LOOSE_W * cum[-1] / (0.35 * per * per)
    col = np.vstack([np.zeros(w), np.cumsum(s, axis=0)])
    line = np.array([rows[max(0, y - 1):y + 2].mean() for y in ys]) / (0.25 * per)
    jc = np.zeros(m)
    if judge is not None:
        near = np.array([cum[min(h, y + 12)] - cum[max(0, y - 12)] for y in ys]) > 0
        bad = JUDGE_W * (1 - np.asarray(judge(ys), float))
        jc = 0.5 * bad * ((line > 0.02).astype(float) + near)
    edge = CUT_W * line + jc
    edge[0] = 0.0                                # 框顶就是列图的上沿：那里没有上一个字可切，顶格的字（「欽」）不受罚
    inf = 1e9
    box = np.full((hi, m), inf)                  # box[d, j]：框 (j-d, j) 的代价
    for d in range(lo, hi):
        cov = np.minimum(1.0, ((col[ys[d:]] - col[ys[:m - d]]) > 2).mean(1) / 0.6)
        hh = d * STEP / per
        box[d, d:] = ((1 - cov) * COVER_W + TALL_W * max(0.0, hh - 1.05) ** 2
                      + FLAT_W * max(0.0, 0.7 - hh) * (cov <= 0.95) + edge[d:] + edge[:m - d])
    prev, back, froms = un.copy(), [], []
    for k in range(n):
        if k:                                    # 上一框底到这一框顶之间漏掉的墨
            v = prev - un
            best = np.minimum.accumulate(v)
            froms.append(np.maximum.accumulate(np.where(np.r_[True, v[1:] < best[:-1]], np.arange(m), 0)))
            prev = best + un
        cand = np.full((hi, m), inf)
        for d in range(lo, hi):
            cand[d, d:] = prev[:m - d] + box[d, d:]
        pick = cand.argmin(0)
        prev = cand[pick, np.arange(m)]
        back.append(pick)
    tot = prev + end - un
    j = int(tot.argmin())
    if tot[j] >= inf:
        return None
    cost, out = float(tot[j]), []
    for k in range(n - 1, -1, -1):
        i = j - int(back[k][j])
        out.append((int(ys[i]), int(ys[j])))
        if k:
            j = int(froms[k - 1][i])
    return out[::-1], cost


def _blobs(ink: np.ndarray, size: float) -> np.ndarray:
    """长边够 `size` 的墨块。"""
    import cv2
    _n, lab, st, _c = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    big = np.maximum(st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT]) > size
    big[0] = False
    return big[lab].astype(np.uint8)


def _whole(seed: np.ndarray, raw: np.ndarray, per: float, clean: int) -> np.ndarray:
    """取墨时磨掉的细笔画找回来：印以下的干净处要全部的墨（去掉碎点），印里只从认出的笔画往外接半个字以内。"""
    import cv2
    f = per / REF_PER
    grown = seed.copy()
    k = np.ones((3, 3), np.uint8)
    for _ in range(max(1, round(20 * f))):
        grown = cv2.dilate(grown, k) & raw
    grown[clean:] |= _blobs(raw[clean:], 0.1 * per)
    return grown


def fit(img: np.ndarray, n: int, per: float, judge_of=None, seal_y1: float = 0.0,
        cleaned: bool = False) -> list[tuple[int, int, int, int]] | None:
    """列图上 `n` 个字的贴墨框 (y0, x0, y1, x1)，从上到下；认不出返回 None。`judge_of(图)` → 那张图上的字间判官；
    `seal_y1`：印的下边，再往下没有印泥；`cleaned`：列图已去过印泥，磨印泥点的取墨摆不出时，
    再用只磨碎点的取墨摆一次（见 `strokes`）。先磨后不磨：糊得厚的列去完还带渣，磨一遍框才贴字。"""
    got = _fit(img, n, per, judge_of, seal_y1, False, cleaned)
    return _fit(img, n, per, judge_of, seal_y1, True, True) if got is None and cleaned else got


def _fit(img: np.ndarray, n: int, per: float, judge_of, seal_y1: float, cleaned: bool,
         cleaned_src: bool) -> list[tuple[int, int, int, int]] | None:
    if n < 2 or per <= 8:
        return None
    g = img if img.ndim == 2 else img.mean(axis=2)
    s, raw = strokes(g, per, cleaned)
    h, w = s.shape
    a, b = int(0.04 * w), int(0.96 * w)
    judge = judge_of((1 - s) * 255) if judge_of is not None else None
    t = s[:, a:b].copy()
    got = _place(t, n, per, judge)
    if got is None:
        return None
    ink = [float(t[p:q].sum()) for p, q in got[0]]
    faint = ink[0] < FAINT * float(np.median(ink))
    rim = got[0][0][0] < RIM * per
    t2 = t.copy()
    t2[:got[0][0][1]] = 0
    again = _place(t2, n, per, judge)
    # 顶上真是残块的话，腾出来的那个框该落在原来漏掉或并掉的字上；跑到列尾之外去的，是拿别处的残点顶真字。
    # 只遮一次：再遮就轮到真字了。去过印的列没有印边残块，首框墨少多半是细笔画的真字，要明显更好才换
    if (again is not None and (faint or rim) and again[0][-1][1] <= got[0][-1][1] + 0.3 * per
            and again[1] <= got[1] + (1.0 if faint and not cleaned else -1.0)):
        t, got = t2, again
    if got[1] / n > GIVE_UP:
        return None
    typical = float(np.median([t[p:q].sum() for p, q in got[0]]))
    clean = max(0, int(seal_y1))
    if any(t[max(q, clean):max(p, clean)].sum() > LEFT_OUT * typical for (_a, q), (p, _b) in zip(got[0], got[0][1:])):
        return None
    full = _whole(t, raw[:, a:b], per, min(clean, h))
    box = got[0]
    lo = [max(0, int(box[0][0] - 0.25 * per))] + [(q + p) // 2 for (_a, q), (p, _b) in zip(box, box[1:])]
    hi = lo[1:] + [min(h, int(box[-1][1] + 0.25 * per))]
    out = []
    for (p, q), u, v in zip(box, lo, hi):
        u, v = max(u, int(p - 0.25 * per)), min(v, int(q + 0.25 * per))      # 隔得远的，空处不归它
        yy, xx = np.nonzero(full[u:v])
        if not len(yy):
            return None
        out.append([u + int(yy.min()), int(xx.min()), u + int(yy.max()) + 1, int(xx.max()) + 1])
    # 印里的细笔画和印泥点分不开，接不全：左右至少放到本列各框的中位；框特别矮的，再看那一段里够大的墨块
    l, r, tall = (float(np.median([f(c) for c in out])) for f in (lambda c: c[1], lambda c: c[3], lambda c: c[2] - c[0]))
    for c, (p, q), u, v in zip(out, box, lo, hi):
        if c[0] >= clean:
            continue
        c[1], c[3] = min(c[1], int(l)), max(c[3], int(r))
        if c[2] - c[0] < 0.6 * tall:
            u, v = max(u, int(p - 0.3 * per)), min(v, int(q + 0.3 * per))
            rows = np.flatnonzero(_blobs(raw[u:v, a + c[1]:a + c[3]], 0.2 * per).any(1))
            if len(rows):
                c[0], c[2] = min(c[0], u + int(rows[0])), max(c[2], u + int(rows[-1]) + 1)
    if cleaned_src:
        _take_in(out, raw[:, a:b], per)
    return [(c[0], a + c[1], c[2], a + c[3]) for c in out]


def _take_in(out: list[list[int]], ink: np.ndarray, per: float) -> None:
    """漏在框外的字脚、字头收回来（原地改框）：去过印的列，框外够大的墨块基本是字的笔画。「兵」的两点、「參」的撇
    离字身有空，摆框时被当成漏墨。离得远、收进来太高、会碰到邻框的不收。"""
    import cv2
    _n, _lab, st, _c = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    bits = []
    for x, y, ww, hh, _s in st[1:]:
        if max(ww, hh) > TAKE_MIN * per and not (ww < 0.1 * per and hh > 0.7 * per):       # 界行残段不收
            bits.append((int(y), int(x), int(y + hh), int(x + ww)))
    for _ in range(3):
        moved = False
        for y0, x0, y1, x1 in bits:
            if any(c[0] <= y0 and y1 <= c[2] for c in out):
                continue
            best = None
            for k, c in enumerate(out):
                gap = max(c[0] - y1, y0 - c[2], 0)
                u, v = min(c[0], y0), max(c[2], y1)
                up, dn = (out[k - 1][2] if k else 0), (out[k + 1][0] if k + 1 < len(out) else ink.shape[0])
                if gap <= TAKE_GAP * per and v - u <= TAKE_H * per and u >= min(up, c[0]) and v <= max(dn, c[2]):
                    best = min(best or (v - u, k), (v - u, k))
            if best is not None:                # 两边都够得着的归收完更矮的那个：缺着一截的字
                c = out[best[1]]
                c[0], c[1], c[2], c[3] = min(c[0], y0), min(c[1], x0), max(c[2], y1), max(c[3], x1)
                moved = True
        if not moved:
            break
