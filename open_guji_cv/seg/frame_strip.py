"""字块里圈框／方框剥除（cell_shrink `frame_strip`，CV2 2026-12-08，KX 康熙字典殿本报）。

殿本康熙字典有两类框包着字：①圆圈包大字（「增」、笔画数圈码），一圈一字；②注文出处名（集韻、廣韻、說文、註…）外的八角／圆角方框，
一框 2–3 小字，切开后每格带框的一段（上下角、竖边、虚线）。只改 `char_patch`（3a 读的图）：把框的像素抹白，格框 `bbox_page` 不动。

判据（全在字块上做，阈值都是字块短边 s 的比例，与分辨率无关）：
- 圆圈：以字块内切椭圆为准，按半径 ρ∈[0.8,1.0] 扫，同一半径上墨覆盖 ≥ `ring_cov`（36 个角度桶里的比例）就认圈，
  抹掉圈上与圈外的墨。圈里的字不动。
- 方框：连通墨块若 ≥ `frame_inband`（比例）像素落在四边 `band`×s 带里、且最长边 ≥ `frame_len`×s，算框片（整块 L／U／八角外框）；
  贴边的细长块（≥`long_`×边长、粗 ≤ `thin`×s）、贴边一列 ≥3 个窄块（虚线）也算。
- 小碎片（角上断片、贴边小块）只在同一块里已有强证据（上面三种之一）时才抹，且要粗细 ≤ `piece_thick`×s、离其余墨 ≥ `gap`×s——
  字自己的点、撇捺尖（言头点、韻尾）不抹。
- 与字笔画连成一块的框不动（只记旗不改图的话留给后续）。
"""
from __future__ import annotations

import numpy as np
from pydantic import BaseModel


class FrameStripParams(BaseModel):
    ink: int = 128
    band: float = 0.16
    corner: float = 0.38
    gap: float = 0.05
    thin: float = 0.08
    long_: float = 0.5
    ring_cov: float = 0.8          # 歪圈（心可偏、可断成几段，但每段须是细线）
    ring_cov_centered: float = 0.85  # 正圈（原做法）
    frame_inband: float = 0.85
    frame_len: float = 0.4
    piece_thick: float = 0.045
    bend: float = 0.15         # 拐弯框片两臂的最短伸出（×s）
    bent_thick: float = 0.07   # 拐弯框片的最大粗（×s）
    square_corner: float = 0.07  # 框片碰到字块四角这么大的方块里（×s）就是方框字，不当书名框
    square_corners: int = 3      # 碰到几个角就算方框字
    link: float = 0.15         # 直条离拐弯片多近才跟着抹（×s）
    core_long: float = 0.55    # 抹完剩下的墨外接框长边至少（×s）
    core_short: float = 0.3    # 短边至少（×s）
    ring_shift: float = 0.06       # 圈心可偏离字块中心多远（×s）
    ring_thin: float = 0.03        # 圈的每一段线粗（半径＝距离变换最大值×2）至多这么多（×s）：圈是细线，字笔画粗
    ring_seg: float = 0.08         # 圈的每一段至少多长（×s）
    split_len: float = 0.25        # 断开的框：横／竖边片至少这么长（×s）
    split_thin: float = 0.05       # 断开的框：边片的平均线粗（面积／长）至多这么多（×s）
    fringe_grow: int = 2           # 抹后向外吞抗锯齿灰边的圈数（0＝不吞）
    keep_min: float = 0.3      # 抹完剩下的墨至少占原来的几成，否则整格不抹
    solo_edge_bar: bool = False  # 是否单独抹贴外缘的孤立极细满高竖线（康熙书名框 |韻／|正；缺省关以保单条直线归列图条带层）


_DBG: list | None = None     # 调试：不为 None 时往里记候选块与判据（只给离线分析用）


def _ring_centered(ink: np.ndarray, p: FrameStripParams):
    """正圈：以字块内切椭圆为心，同一半径带里**连成一圈的最大块**盖住 ≥ ring_cov_centered 的角度桶（原做法，2026-12-08）。"""
    h, w = ink.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - (w - 1) / 2) / (w / 2), (yy - (h - 1) / 2) / (h / 2))
    th = np.arctan2(yy - (h - 1) / 2, xx - (w - 1) / 2)
    import cv2
    best = (0, 0.0)
    for rc in np.arange(0.80, 1.0, 0.01):
        m = ((ink > 0) & (abs(r - rc) < 0.04)).astype(np.uint8)
        if not m.any():
            continue
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        big = 1 + int(np.argmax(st[1:, 4]))
        nb = np.unique(((th[lab == big] + np.pi) / (2 * np.pi) * 36).astype(int)).size
        if nb > best[0]:
            best = (nb, float(rc))
    if best[0] >= p.ring_cov_centered * 36:
        rc = best[1]
        return ((ink > 0) & (abs(r - rc) < 0.05)) | ((ink > 0) & (r > rc + 0.04))
    return None


def _ring(ink: np.ndarray, p: FrameStripParams):
    rm = _ring_centered(ink, p)
    return rm if rm is not None else _ring_loose(ink, p)


def _ring_loose(ink: np.ndarray, p: FrameStripParams):
    """歪圈：以字块中心附近（偏移 ≤ ring_shift×s）为心、某半径带里的墨**拼起来**盖住 ≥ ring_cov 的角度桶（圈可断成几段、
    心可偏一点——殿本「增」的圈是手描的，歪、有缺口）。每段至少 ring_seg×s 长（散点、字笔画碎片不算）。"""
    import cv2
    h, w = ink.shape
    s = float(min(h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    step = max(1, int(round(0.03 * s)))
    sh = int(round(p.ring_shift * s))
    rad = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 3)
    outer = (np.hypot((xx - (w - 1) / 2) / (w / 2), (yy - (h - 1) / 2) / (h / 2)) > 0.7) & (ink > 0)
    if int(outer.sum()) < 36 * 3:            # 外圈一带墨太少，不可能有圈（绝大多数无框字块在此直接返回）
        return None
    seg_min = max(6, int(round(p.ring_seg * s)))
    best = (0, 0.0, 0, 0)
    for dy in range(-sh, sh + 1, step):
        for dx in range(-sh, sh + 1, step):
            cx, cy = (w - 1) / 2 + dx, (h - 1) / 2 + dy
            r = np.hypot((xx - cx) / (w / 2), (yy - cy) / (h / 2))
            th = np.arctan2(yy - cy, xx - cx)
            for rc in np.arange(0.80, 1.02, 0.02):
                m = ((ink > 0) & (abs(r - rc) < 0.05)).astype(np.uint8)
                if int(m.sum()) < 36 * 2:
                    continue
                n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
                bins: set[int] = set()
                for i in range(1, n):
                    if int(st[i, 4]) >= seg_min and float(rad[lab == i].max()) <= p.ring_thin * s / 2:
                        bins |= set(np.unique(((th[lab == i] + np.pi) / (2 * np.pi) * 36).astype(int)).tolist())
                if len(bins) > best[0]:
                    best = (len(bins), float(rc), dx, dy)
    if best[0] >= p.ring_cov * 36:
        _, rc, dx, dy = best
        r = np.hypot((xx - (w - 1) / 2 - dx) / (w / 2), (yy - (h - 1) / 2 - dy) / (h / 2))
        m = ((ink > 0) & (abs(r - rc) < 0.05)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        ev = np.zeros((h, w), bool)
        for i in range(1, n):
            if int(st[i, 4]) >= seg_min and float(rad[lab == i].max()) <= p.ring_thin * s / 2:
                ev |= lab == i
        # 只抹「圈的证据片」（细线）及圈外的墨；带里的粗笔画不抹（八角框的削角会冒充圈，旧做法抹整条带会把靠边的字笔画一起抹掉：韻）
        return ev | ((ink > 0) & (r > rc + 0.05) & ~_thick(ink, p, s))
    return None


def _thick(ink: np.ndarray, p: FrameStripParams, s: float) -> np.ndarray:
    """粗笔画像素（半径 > ring_thin×s/2 的墨核及其连通块）：字的笔画。"""
    import cv2
    rad = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 3)
    core = (rad > p.ring_thin * s / 2).astype(np.uint8)
    if not core.any():
        return np.zeros(ink.shape, bool)
    n, lab = cv2.connectedComponents(core, connectivity=8)
    keep = np.isin(lab, np.arange(1, n))
    return cv2.dilate(keep.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def _core_ok(ink: np.ndarray, out: np.ndarray, p: FrameStripParams) -> bool:
    """抹完剩下的墨要像一个字：墨量 ≥ keep_min 成，外接框长边 ≥ core_long×s、短边 ≥ core_short×s。
    （抹掉整圈外框只剩框里一横的「日」「自」「國」、只剩一个圈的「○」都不抹。）"""
    h, w = ink.shape
    rest = (ink > 0) & ~out
    if float(rest.sum()) < p.keep_min * float((ink > 0).sum()):
        return False
    ys, xs = np.nonzero(rest)
    if ys.size == 0:
        return False
    s = float(min(h, w))
    bh, bw = ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
    return max(bh, bw) >= p.core_long * s and min(bh, bw) >= p.core_short * s


def frame_strip_mask(gray: np.ndarray, p: FrameStripParams) -> np.ndarray:
    """字块（灰度，白底）→ 要抹白的框像素（bool）。"""
    import cv2
    if gray is None or getattr(gray, "size", 0) == 0:
        return np.zeros((0, 0), bool)
    if gray.ndim == 3:
        gray = gray.min(axis=2)
    h, w = gray.shape[:2]
    ink = (gray < p.ink).astype(np.uint8)
    out = np.zeros((h, w), bool)
    if h < 12 or w < 12 or not ink.any():
        return out
    rm = _ring(ink, p)
    if rm is not None:      # 整格只有一个圈（「○」）不抹
        return rm if _core_ok(ink, rm, p) else out
    s = float(min(h, w))
    b, cz = p.band * s, p.corner * s
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    cand: dict[int, tuple[bool, float]] = {}      # 块号 → (强证据, 平均粗)
    for i in range(1, n):
        x, y, cw, ch, a = (int(v) for v in st[i])
        inL, inR, inT, inB = x + cw <= b, x >= w - b, y + ch <= b, y >= h - b
        cL, cR, cT, cB = x + cw <= cz, x >= w - cz, y + ch <= cz, y >= h - cz
        corner_ok = (cL or cR) and (cT or cB) and a < 0.08 * h * w
        line_v = cw <= p.thin * s and ch >= p.long_ * h and (inL or inR)
        line_h = ch <= p.thin * s and cw >= p.long_ * w and (inT or inB)
        small_edge = (inL or inR or inT or inB) and a < 0.05 * h * w
        yy, xx = np.nonzero(lab[y:y + ch, x:x + cw] == i)
        yy, xx = yy + y, xx + x
        inband = float(((xx < b) | (xx >= w - b) | (yy < b) | (yy >= h - b)).mean())
        frame_like = inband >= p.frame_inband and max(cw, ch) >= p.frame_len * s
        if corner_ok or line_v or line_h or small_edge or frame_like:
            cand[i] = (line_v or line_h or frame_like, a / max(cw, ch))
    # 虚线：贴边一列窄小块（≥3 个，总跨度 ≥ 半边）
    for side in "LRTB":
        ds = []
        for i in range(1, n):
            x, y, cw, ch, a = (int(v) for v in st[i])
            if side == "L" and x + cw <= b and cw <= 0.1 * s:
                ds.append((i, y, y + ch))
            elif side == "R" and x >= w - b and cw <= 0.1 * s:
                ds.append((i, y, y + ch))
            elif side == "T" and y + ch <= b and ch <= 0.1 * s:
                ds.append((i, x, x + cw))
            elif side == "B" and y >= h - b and ch <= 0.1 * s:
                ds.append((i, x, x + cw))
        span = (h if side in "LR" else w)
        if len(ds) >= 3 and max(d[2] for d in ds) - min(d[1] for d in ds) >= 0.5 * span:
            for i, _, _ in ds:
                cand[i] = (True, 0.0)
    if _DBG is not None:
        _DBG.append(("cand", {i: (st[i].tolist(), v) for i, v in cand.items()}, n))
    strong = any(v[0] for v in cand.values())
    cand = {i: v for i, v in cand.items() if v[0] or (strong and v[1] <= p.piece_thick * s)}
    if not cand:
        return out
    cm = np.isin(lab, list(cand))
    rest = (ink > 0) & ~cm
    dist = cv2.distanceTransform((~rest).astype(np.uint8), cv2.DIST_L2, 3) if rest.any() else None
    rad = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
    c_sq = max(2, int(round(p.square_corner * s)))
    for i, (is_strong, _) in cand.items():
        m = lab == i
        if dist is None:
            out |= m
            continue
        d_m = dist[m]
        d_min = float(d_m.min())
        if d_min >= p.gap * s:
            out |= m
            continue
        # 强框片（细线 U／L／八角外框，不碰 ≥3 个角、长边 ≥0.70×s）：偶有一点字锋靠近（<8% 像素且 dist_min>=2.0px）也照剥（KX 03:37:2:9a ⌊韻⌋）
        if is_strong and d_min >= 2.0 and float((d_m >= p.gap * s).mean()) >= 0.92:
            x, y, cw, ch, _ = (int(v) for v in st[i])
            if max(cw, ch) >= 0.70 * s and float(rad[m].max()) <= p.bent_thick * s / 2:
                n_cor = sum(bool(m[ys, xs].any()) for ys in (slice(0, c_sq), slice(h - c_sq, h)) for xs in (slice(0, c_sq), slice(w - c_sq, w)))
                if n_cor < p.square_corners:
                    out |= m
    # 框证据：至少一块「拐了弯」的框片（宽高都 ≥ bend×s，贴着横竖各一条边——八角的角、L／U 形外框）才抹；
    # 满宽／满高细线削角帽（cw≥0.75w 或 ch≥0.75h）弯折深度放宽到 0.12×s（KX 03:11:4:7b ⌜說⌝、03:43:1:18b ⌜字⌝）；
    # 直条（线、虚线、小碎片）只抹离拐弯片 ≤ link×s 的。
    bent = np.zeros((h, w), bool)
    for i in cand:
        x, y, cw, ch, _ = (int(v) for v in st[i])
        if not (lab[y:y + ch, x:x + cw] == i)[out[y:y + ch, x:x + cw]].any():
            continue
        yy, xx = np.nonzero(lab[y:y + ch, x:x + cw] == i)
        yy, xx = yy + y, xx + x
        dx = np.minimum(xx, w - 1 - xx)          # 离左右边多远
        dy = np.minimum(yy, h - 1 - yy)          # 离上下边多远
        cm_i = lab == i
        if sum(bool(cm_i[ys, xs].any()) for ys in (slice(0, c_sq), slice(h - c_sq, h)) for xs in (slice(0, c_sq), slice(w - c_sq, w))) >= p.square_corners:
            continue        # 框片碰到字块 ≥3 个角＝方框，是字自己的外框（國、圖、囘、門），书名框的角是削掉的、一块最多碰一两个
        if float(rad[lab == i].max()) > p.bent_thick * s / 2:     # 粗的是字的笔画不是框线
            continue
        full_cap = (cw >= 0.75 * w and ch >= 0.12 * s) or (ch >= 0.75 * h and cw >= 0.12 * s)
        bend_need = 0.12 * s if full_cap else p.bend * s
        if min(cw, ch) >= bend_need and ((dx < b) & (dy >= bend_need)).any() and ((dy < b) & (dx >= bend_need)).any():
            bent |= lab == i
    if _DBG is not None:
        _DBG.append(("bent", sorted(int(i) for i in cand if bent[lab == i].any()), "out", sorted(int(i) for i in cand if out[lab == i].any())))
    if not bent.any():
        bent = _split_frame_evidence(lab, st, cand, out, rad, s, b, cz, p, ink.shape)     # 断成几段的框：一条横边＋一条竖边（或一块角，或孤立贴外缘极细满高竖线）
    if not bent.any():
        return np.zeros((h, w), bool)
    near = cv2.distanceTransform((~bent).astype(np.uint8), cv2.DIST_L2, 3)
    keep = np.zeros((h, w), bool)
    for i in cand:
        m = (lab == i) & out
        if m.any() and (bent[m].any() or float(near[m].min()) <= p.link * s or _on_framed_side(m, bent, int(np.ceil(b)))):
            keep |= m
    out = keep
    if not _core_ok(ink, out, p):
        return np.zeros((h, w), bool)
    return out


def _on_framed_side(m: np.ndarray, bent: np.ndarray, b: int) -> bool:
    """这块（虚线段、断开的线）整块都在某一边的边带里，且这一边的边带里已有拐弯片的墨＝同一条框线断成几段，跟着抹。"""
    h, w = m.shape
    yy, xx = np.nonzero(m)
    for inside, side in (
        (xx < b, bent[:, :b].any()), (xx >= w - b, bent[:, w - b:].any()),
        (yy < b, bent[:b, :].any()), (yy >= h - b, bent[h - b:, :].any()),
    ):
        if side and bool(inside.all()):
            return True
    return False


def _split_frame_evidence(lab, st, cand, out, rad, s, b, cz, p, shape) -> np.ndarray:
    """框断成几段（印得断断续续、被切掉一截）时没有「一块拐弯片」，退一步：候选里**同时**有细而长的横边（贴上／下边带）
    和细而长的竖边（贴左／右边带），或有一块真正弯折的贴角细片（min(cw,ch)≥0.08s，避免把「三」的扁平笔锋当角），
    就认作框；当 `p.solo_edge_bar=True` 时，贴外缘孤立极细长竖线（ch≥0.70h、cw≤0.065s、mean_t≤0.05s、x≤2 或 x+cw≥w-2）亦认作框线。"""
    h, w = shape
    hs, vs, cs, solo_v = [], [], [], []
    rad_cap = max(p.bent_thick * s / 2, 3.0)
    for i in cand:
        x, y, cw, ch, _ = (int(v) for v in st[i])
        m = lab == i
        if not out[m].any():
            continue
        if float(rad[m].max()) > rad_cap:
            continue
        c = max(2, int(round(p.square_corner * s)))
        if sum(bool(m[ys, xs].any()) for ys in (slice(0, c), slice(h - c, h)) for xs in (slice(0, c), slice(w - c, w))) >= p.square_corners:
            continue
        inL, inR, inT, inB = x + cw <= b, x >= w - b, y + ch <= b, y >= h - b
        a = float(st[i][4])
        mean_t = a / max(cw, ch)                                  # 平均线粗（斜一点的线 bbox 厚度不准，用面积／长）
        if mean_t <= p.split_thin * s and ch <= 0.2 * s and cw >= p.split_len * s and (inT or inB):
            hs.append(i)
        elif mean_t <= p.split_thin * s and cw <= 0.2 * s and ch >= p.split_len * s and (inL or inR):
            vs.append(i)
            if p.solo_edge_bar and ch >= 0.70 * h and cw <= 0.065 * s and mean_t <= 0.05 * s and (x <= 2 or x + cw >= w - 2):
                solo_v.append(i)
        elif (x + cw <= cz or x >= w - cz) and (y + ch <= cz or y >= h - cz) and max(cw, ch) >= 0.1 * s and min(cw, ch) >= 0.08 * s:
            cs.append(i)
    if _DBG is not None:
        _DBG.append(("split", hs, vs, cs, solo_v))
    if not ((hs and vs) or cs or solo_v):
        return np.zeros((h, w), bool)
    return np.isin(lab, (hs + vs + cs) if ((hs and vs) or cs) else solo_v)


def frame_strip(gray: np.ndarray, p: FrameStripParams) -> np.ndarray:
    """像素抹白（255）；没有要抹的原样返回（同一对象）。"""
    m = frame_strip_mask(gray, p)
    if not m.any():
        return gray
    m = _grow_fringe(gray, m, p)
    out = gray.copy()
    out[m] = 255
    return out


def _grow_fringe(gray: np.ndarray, m: np.ndarray, p: FrameStripParams) -> np.ndarray:
    """抹掉的框线边缘还有抗锯齿灰边（>ink 阈值、<250），不一并抹会剩一圈灰框（Sheldon 12-08 标注：去框后「黑色去掉了，灰色残留」）。
    把掩膜向外长 fringe_grow 圈（3×3），只吞灰边像素（<250），且不吞贴着剩余字墨（离剩余墨 ≤1px）的。"""
    if p.fringe_grow <= 0:
        return m
    import cv2
    g = gray if gray.ndim == 2 else gray.min(axis=2)
    rest = (g <= p.ink) & ~m
    protect = cv2.dilate(rest.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    soft = (g < 250) & ~protect
    k = np.ones((3, 3), np.uint8)
    cur = m
    for _ in range(p.fringe_grow):
        cur = cur | ((cv2.dilate(cur.astype(np.uint8), k) > 0) & soft)
    return cur
