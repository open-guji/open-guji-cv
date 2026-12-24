"""网格模式界行按字墨重定心（`border_detect.col_ink_recenter`，CV1 2026-12-21，全上古文 023 无界行页）。

病因：全上古文（CADAL 刻本）有一批页的界行是淡到几乎看不见的发丝线，网格模式「逐槽验线」只能在槽位容差里
抓到字笔画当界行（斜率相邻两条差到 0.04–0.05，相邻线距 136～336px 不等），整张格网相对字列偏半字：列窗压着邻列的字、
邻列笔画漏进来，下游切字串字。判据与量法是 CV2 的「列窗偏移」：每个正文列窗内 ±0.5 窗宽的墨质心相对窗心的偏移 / 窗宽，
页分＝各列偏移绝对值均值；正常页中位 0.017（p90 0.053），>0.08 的页才动手。

做法：（页分 > `gate` 且相邻界行斜率抖动 > `JIT_MIN`）或（列宽出带／线交叉的列 ≥ `BADW_MIN`）才重定，其余页逐位不变。正文列在版框高度上分 `BANDS` 带，每带在字墨投影上做 DP
（`_band_centers`）：相邻列心距 [`SP_LO`,`SP_HI`] 倍列距、离旧窗心 ≤ `MAX_SHIFT` 倍列距、总墨最大；旧线交叉／列宽出带时旧窗心不可信，
改用等距格网当先验、搜索半径放宽到 0.8。各列的带内列心拟成一条直线（列心线）；两正文列之间的界行 = 两列心线的中线，
正文列与首末半列之间 = 正文列心线 ± 半个列距；版框线（最外两条）合理就不动，交叉／离邻线不合理时按邻线 ± 一个列距重摆。
重定后正文列宽出 [`W_LO`, `W_HI`] 倍中位列距就整页放弃（原样不动）。

再加两道护栏（rev 3）：界行沿线穿字密度 < `CROSS_MIN`（真发丝线，024 p10 型）不动（页分 > `STRONG_SCORE` 的除外）；重定后穿字密度没降到 `MIN_GAIN` 倍以下不采纳。

已知局限：小注页（引文夹注、行距不一）上 CV2 量法本身受小注半宽偏位影响，p12 等页页分降不到 0.05 以下。
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

BANDS = 4                 # 列心折点带数（版框高度等分）
ITERS = 1                 # page_offset 量偏移的迭代数
W_LO, W_HI = 0.70, 1.35   # 重定后列宽相对中位列宽的允许范围
SP_LO, SP_HI = 0.80, 1.20   # 相邻列心距（倍中位列距）
JIT_MIN = 0.03            # 相邻界行斜率离中位的最大偏差：真界行互相平行（正常页 <0.03），抓到字笔画的页相邻线斜率抖到 0.03–0.08
BADW_MIN = 3              # 或者：列宽出带／线交叉的正文列 ≥ 这么多
INK_CENTER_REV = 8        # 改重定判据就升号；开着 col_ink_recenter 时写进 border_detect 参数 dump
STRONG_SCORE = 0.10       # 页分高于它时不看穿字密度（023 p126/p145 穿字密度 0.37–0.44，页分 >0.11；024 p10 页分仅 0.074）
FRAC_OK_MAX = 0.8        # rev 6：内界行里斜率与中位相差 ≤0.01 的占比超过它，说明旧线大体对、只有个别离群（003 p25 14 条里 3 条斜率离群），不整页重定
COVER_OK_MIN = 0.45       # rev 7：重定前内界行沿线「有墨」占比（中位数）≥ 它，说明旧线大体贴着真界行（有断口也一样，脈經 1:36 实测 0.6），不重定；023 要重定的 22 页该值 ≤0.34（旧线抓字笔画、本来就不沿线连墨）
EDGE_LO = 0.85            # rev 8：重定后首／末正文列（贴版框的边列，不参与 DP）窄于它×重定后内列中位宽、而重定前不窄，就把边界行放回「边列保持原宽」的位置；放不回（邻列因此出带）整页不重定。023:10 第 1 列被收到 0.82 倍，第二步判成版心整列丢（v0.12.17–20）
CROSS_MIN = 0.6           # 界行穿字密度（相对均密）低于它＝真发丝线，不动
MIN_GAIN = 0.8            # 重定后界行穿字密度须降到重定前的这个倍数以下才采纳
MAX_SHIFT = 0.60          # 列心离旧窗心最远（倍中位列距）
LAMBDA = 0.5              # 偏离旧位的罚
SCALE = 0.25              # 量墨用的缩放（只为快，定心精度 ±2px 足够）


def _ink(gray: np.ndarray, ink_threshold: int) -> np.ndarray:
    import cv2
    h, w = gray.shape[:2]
    small = cv2.resize(gray, (max(1, int(w * SCALE)), max(1, int(h * SCALE))), interpolation=cv2.INTER_AREA)
    return (small < ink_threshold).astype(np.float32)


def _centroid(ink: np.ndarray, y0: int, y1: int, c: float, half: float, iters: int) -> tuple[float, float]:
    """x（ink 坐标）窗 [c-half, c+half]、行 [y0, y1) 的墨质心迭代；返回 (质心, 窗内墨量)。"""
    w = ink.shape[1]
    band = ink[y0:y1]
    prof = band.sum(0)
    xs = np.arange(w, dtype=np.float64)
    tot = 0.0
    for _ in range(iters):
        a, b = max(int(round(c - half)), 0), min(int(round(c + half)), w)
        if b - a < 2:
            return c, 0.0
        p = prof[a:b]
        tot = float(p.sum())
        if tot <= 0:
            return c, 0.0
        c = float((p * xs[a:b]).sum() / tot)
    return c, tot


def page_offset(res, gray: np.ndarray, ink_threshold: int, body_cols: list[int]) -> float:
    """CV2 口径的页分：各正文列（按当前线定窗）墨质心相对窗心的偏移 / 窗宽 的绝对值均值（只迭代 1 次、不挪窗）。"""
    ink = _ink(gray, ink_threshold)
    W = gray.shape[1]
    ty = float(res.top.y_at(0.0))
    by = float(res.bottom.y_at(0.0))
    y0, y1 = int(ty * SCALE), int(by * SCALE)
    ym = (ty + by) / 2.0
    offs = []
    for col in body_cols:
        xa, xb = res.verticals[col - 1].x_at(ym), res.verticals[col].x_at(ym)
        c = ((W - 1) - (xa + xb) / 2.0) * SCALE
        half = abs(xb - xa) / 2.0 * SCALE
        cen, tot = _centroid(ink, y0, y1, c, half, 1)
        if tot < 50:
            continue
        offs.append(abs(cen - c) / (2 * half))
    return float(np.mean(offs)) if offs else 0.0


def _band_centers(prof: np.ndarray, olds: list[float], pitch: float, max_shift: float = MAX_SHIFT) -> list[float] | None:
    """一个横带里 K 个相邻列心：在墨投影（平滑）上 DP——列心离旧位 ≤ `MAX_SHIFT` 倍列距、相邻列心距在
    [`SP_LO`, `SP_HI`] 倍列距里，总墨最大，旧位偏离罚 `LAMBDA`×均墨×偏离/列距。无解返回 None。"""
    w = len(prof)
    k = int(max(3, round(0.30 * pitch)))
    ker = np.hanning(2 * k + 1)
    sm = np.convolve(prof, ker / ker.sum(), "same")
    mean = float(sm.mean()) + 1e-9
    K = len(olds)
    lo_sp, hi_sp = int(SP_LO * pitch), int(SP_HI * pitch) + 1
    rng = int(max_shift * pitch)
    cand = []
    for o in olds:
        a, b = max(int(o) - rng, 0), min(int(o) + rng + 1, w)
        cand.append(np.arange(a, b))
    NEG = -1e18
    f = [np.full(len(c), NEG) for c in cand]
    par = [np.zeros(len(c), int) for c in cand]
    pen = lambda j, x: LAMBDA * mean * abs(x - olds[j]) / pitch
    f[0] = np.array([sm[x] - pen(0, x) for x in cand[0]])
    for j in range(1, K):
        for ii, x in enumerate(cand[j]):
            d = x - cand[j - 1]
            ok = (d >= lo_sp) & (d <= hi_sp)
            if not ok.any():
                continue
            vals = np.where(ok, f[j - 1], NEG)
            b = int(np.argmax(vals))
            if vals[b] > NEG / 2:
                f[j][ii] = vals[b] + sm[x] - pen(j, x)
                par[j][ii] = b
    if f[-1].max() <= NEG / 2:
        return None
    ii = int(np.argmax(f[-1]))
    out = [0.0] * K
    for j in range(K - 1, -1, -1):
        out[j] = float(cand[j][ii])
        ii = par[j][ii]
    return out


def _crossing(res, ink: np.ndarray, W_img: int, inner: list[int]) -> float:
    """正文列之间的界行沿线穿过的墨密度 / 版框内平均墨密度（中位数）。真界行落在字缝里远小于 1（<0.5），抓到字笔画的线 >1。"""
    ty, by = float(res.top.y_at(0.0)), float(res.bottom.y_at(0.0))
    ys = np.arange(int((ty + 50) * SCALE), int((by - 50) * SCALE), 2)
    if len(ys) < 10:
        return 9.0
    dens = float(ink[ys].mean()) + 1e-9
    vals = []
    for i in range(1, len(res.verticals) - 1):
        if i not in inner and i + 1 not in inner:
            continue
        xs = ((W_img - 1) - np.array([res.verticals[i].x_at(y / SCALE) for y in ys])) * SCALE
        xs = xs.astype(int)
        ok = (xs >= 1) & (xs < ink.shape[1] - 1)
        if ok.sum() < 10:
            continue
        vals.append(float(np.mean([ink[y, x - 1:x + 2].mean() for y, x in zip(ys[ok], xs[ok])])) / dens)
    return float(np.median(vals)) if vals else 9.0


def _line_cover(res, ink: np.ndarray, W_img: int, inner: list[int]) -> float:
    """正文列之间的内界行沿线「有墨」的采样占比（中位数；±1 个 ink 像素＝约 ±4px，版框上下各内缩 20px）。
    真界行（哪怕中段有断口）沿线大半有墨，0.6 以上；抓到字笔画、本就不沿线连墨的淡线页 ≤0.35。"""
    ty, by = float(res.top.y_at(0.0)), float(res.bottom.y_at(0.0))
    ys = np.arange(int((ty + 20) * SCALE), int((by - 20) * SCALE), 1)
    if len(ys) < 10:
        return 0.0
    vals = []
    for i in range(1, len(res.verticals) - 1):
        if i not in inner and i + 1 not in inner:
            continue
        xs = ((W_img - 1) - np.array([res.verticals[i].x_at(y / SCALE) for y in ys])) * SCALE
        xs = xs.astype(int)
        ok = (xs >= 1) & (xs < ink.shape[1] - 1)
        if ok.sum() < 10:
            continue
        vals.append(float(np.mean([ink[y, x - 1:x + 2].any() for y, x in zip(ys[ok], xs[ok])])))
    return float(np.median(vals)) if vals else 0.0


def recenter_lines(res, gray: np.ndarray, ink_threshold: int, body_cols: list[int], gate: float):
    """按字墨重定正文列之间的界行。返回诊断 dict（没动返回空 dict）；动了就改 `res.verticals` 等。

    `body_cols`：正文列号（1 起，列 col 夹在 verticals[col-1] 与 verticals[col] 之间）。首末列（贴版框的半列／版心侧）
    不参与定心，它们与邻列之间的界行按邻列心 ± 半个列距摆。
    """
    from ..seg.frame_types import VLine
    n = len(res.verticals)
    inner = [c for c in sorted(body_cols) if 1 < c < n - 1]
    if len(inner) < 4 or res.top is None or res.bottom is None:
        return {}
    score0 = page_offset(res, gray, ink_threshold, inner)
    ymid = (float(res.top.y_at(0.0)) + float(res.bottom.y_at(0.0))) / 2.0
    _x = [float(v.x_at(ymid)) for v in res.verticals]
    _g = np.diff(_x)
    _med = float(np.median(_g[[c - 1 for c in inner]]))
    n_badw = int(((_g <= 0) | (_g < W_LO * _med) | (_g > W_HI * _med))[[c - 1 for c in inner]].sum())
    _sl = np.array([float(v.slope) for v in res.verticals[1:-1]])
    jit = float(np.max(np.abs(_sl - np.median(_sl)))) if len(_sl) else 0.0
    if not ((score0 > gate and jit > JIT_MIN) or n_badw >= BADW_MIN):
        return {}
    if n_badw < BADW_MIN and len(_sl) and float(np.mean(np.abs(_sl - np.median(_sl)) <= 0.01)) > FRAC_OK_MAX:
        return {}                         # 旧线斜率大体一致、只有个别离群（003 p25）：不是整页界行被字笔画带歪，不动
    ink = _ink(gray, ink_threshold)
    if _line_cover(res, ink, W_img=gray.shape[1], inner=inner) >= COVER_OK_MIN:
        return {}                         # rev 7：旧线本来就贴着真界行（沿线连墨），哪怕有断口也不整页重定（脈經 1:36）
    _cr = _crossing(res, ink, W_img=gray.shape[1], inner=inner)
    if _cr < CROSS_MIN and score0 <= STRONG_SCORE:
        return {}                         # 界行是真发丝线（几乎不穿字，024 p10 型）：不动
    W = gray.shape[1]
    ty = float(res.top.y_at(0.0))
    by = float(res.bottom.y_at(0.0))
    if by - ty < 100:
        return {}
    ym = (ty + by) / 2.0
    edges = np.linspace(ty, by, BANDS + 1)
    ys_c = (edges[:-1] + edges[1:]) / 2.0
    widths = [abs(res.verticals[c].x_at(ym) - res.verticals[c - 1].x_at(ym)) for c in inner]
    pitch = float(np.median(widths))
    # 连续的列段：DP 要相邻列号（中间缺的列号不在 inner 里就断开）
    segs, cur = [], [inner[0]]
    for c in inner[1:]:
        if c == cur[-1] + 1:
            cur.append(c)
        else:
            segs.append(cur); cur = [c]
    segs.append(cur)
    pts: dict[int, list[tuple[float, float]]] = {c: [] for c in inner}
    for yb0, yb1, yc in zip(edges[:-1], edges[1:], ys_c):
        prof = ink[int(yb0 * SCALE):int(yb1 * SCALE)].sum(0).astype(np.float64)
        for seg in segs:
            olds = [((W - 1) - (res.verticals[c - 1].x_at(yc) + res.verticals[c].x_at(yc)) / 2.0) * SCALE for c in seg]
            # 新坐标 x 向左增 → ink 坐标列号大的在右；DP 要 x 升序，反转
            order = list(reversed(range(len(seg))))
            oo = [olds[i] for i in order]
            ms = MAX_SHIFT
            if n_badw:      # 旧线交叉／列宽出带：旧列心不可信，换成等距格网（旧列心减 k×列距 的中位数定相位），搜索半径放宽
                ph = float(np.median([o - k * pitch * SCALE for k, o in enumerate(oo)]))
                oo = [ph + k * pitch * SCALE for k in range(len(oo))]
                ms = 0.8
            cs = _band_centers(prof, oo, pitch * SCALE, ms)
            if cs is None:
                return {}
            for i, cx in zip(order, cs):
                pts[seg[i]].append((yc, (W - 1) - cx / SCALE))
    lines_c: dict[int, tuple[float, float]] = {}
    for col, lst in pts.items():
        ys = np.array([a for a, _ in lst]); xs = np.array([b for _, b in lst])
        sl, ic = np.polyfit(ys - ym, xs, 1)
        lines_c[col] = (float(ic), float(sl))
    body = set(inner)
    new_lines: dict[int, tuple[float, float]] = {}
    for i in range(1, n - 1):                          # 最外两条（版框）不动
        a = lines_c.get(i) if i in body else None       # 界行 i 夹在列 i 与列 i+1 之间
        b = lines_c.get(i + 1) if i + 1 in body else None
        if a is not None and b is not None:
            new_lines[i] = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        elif a is not None:
            new_lines[i] = (a[0] + pitch / 2.0, a[1])
        elif b is not None:
            new_lines[i] = (b[0] - pitch / 2.0, b[1])
    if not new_lines:
        return {}
    xs_new = [new_lines[i][0] if i in new_lines else float(res.verticals[i].x_at(ym)) for i in range(n)]
    # 版框线（最外两条）与邻线的距离不合理（旧线交叉、被推过头）时，按邻线 ± 一个列距重摆；合理就不动
    for i, nb, sg in ((0, 1, -1.0), (n - 1, n - 2, 1.0)):
        d = abs(xs_new[i] - xs_new[nb])
        if (xs_new[i] - xs_new[nb]) * sg < 0 or d < 0.4 * pitch or d > 1.5 * pitch:
            xs_new[i] = xs_new[nb] + sg * pitch
            new_lines[i] = (xs_new[i], new_lines[nb][1] if nb in new_lines else float(res.verticals[nb].slope))
    _pn = float(np.median([abs(xs_new[c] - xs_new[c - 1]) for c in inner]))     # 重定后内列中位宽（旧线乱的页旧列距不可信）
    for i, nb, sg in ((1, 0, 1.0), (n - 2, n - 1, -1.0)):
        if i not in new_lines or not (0 < i < n - 1):
            continue
        w_old = abs(float(res.verticals[i].x_at(ym)) - float(res.verticals[nb].x_at(ym)))
        if abs(xs_new[i] - xs_new[nb]) < EDGE_LO * _pn <= w_old <= 1.3 * _pn:   # 边列被收窄、原来是整宽：保原宽
            _keep = xs_new[i]
            xs_new[i] = xs_new[nb] + sg * w_old
            _g = np.diff(xs_new)
            _ig = np.array([_g[c - 1] for c in inner])
            if (_g <= 0).any() or ((_ig < W_LO * pitch) | (_ig > W_HI * pitch)).any():
                xs_new[i] = _keep                  # 保原宽会让邻列出带：不硬保，交给下游「新线 vs 原线」比（023:4）
            else:
                new_lines[i] = (xs_new[i], new_lines[i][1])
    gaps = np.diff(xs_new)
    if (gaps <= 0).any():
        return {}
    ig = np.array([gaps[c - 1] for c in inner])
    if ((ig < W_LO * pitch) | (ig > W_HI * pitch)).any():
            return {}
    old_state = (list(res.verticals), list(res.verticals_straight), list(res.vline_filled), res.vline_segments)
    verts = list(res.verticals)
    straight = list(res.verticals_straight) if len(res.verticals_straight) == n else None
    filled = list(res.vline_filled) or [False] * n
    for i, (x, sl) in new_lines.items():
        nv = VLine(x_at_top=float(x - sl * ym), slope=float(sl))
        verts[i] = nv
        if straight is not None:
            straight[i] = nv
        filled[i] = True
    if res.vline_segments != 1 and straight is not None:
        verts = [verts[i] if i in new_lines else straight[i] for i in range(n)]
        res.vline_segments = 1
    res.verticals = verts
    res.vline_filled = filled
    if straight is not None:
        res.verticals_straight = straight
    # 回退：重定后界行沿线穿字密度没有明显降（< `MIN_GAIN`）就不采纳（页分在小注页上不可靠，用穿字密度判）
    cr1 = _crossing(res, ink, W_img=gray.shape[1], inner=inner)
    if cr1 > MIN_GAIN * _cr:
        res.verticals, res.verticals_straight, res.vline_filled, res.vline_segments = old_state
        return {}
    return {"offset_before": round(score0, 3), "cross_before": round(_cr, 2), "cross_after": round(cr1, 2), "n_moved": len(new_lines)}
