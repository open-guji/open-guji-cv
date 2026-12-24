"""2b 左右切掉位置（2026-11-25 用户定）：整列竖直墨量投影，先认框线（界行），再在框线内侧附近找墨最少处切。

2b `column_band` 的 `side_cut`（缺省开）用它定文字带；出口闸 `cut_gate` 的 L2c 自检也用它当探针。
以旧算法 `column_text_band` 当金标比过 4 套书 1460 列（CV2 2026-11-25，见 `doc/2-切字/五小步.md` 2b 节）。
"""
from __future__ import annotations

import numpy as np

#: 框线判据：贴边墨占比到这么高才算有框线
RULE_INK = 0.3
#: 框线最多占列宽这么多（再往里就当是字了）
RULE_CAP = 0.15
#: 只在框线内侧这么宽（列宽比例）的小范围里找切点（用户 11-25「更激进：只在里边框很近的小范围里找」）
REACH = 0.15
#: 「够低」：墨占比不超过窗口最小值加这么多
LOW_TOL = 0.01


def side_rule_inner_edge(profile: np.ndarray, side: str, rule_ink: float = RULE_INK, cap: float = RULE_CAP) -> int:
    """列图一侧框线的结束位置（从该侧边缘数起的像素数）；这一侧没有框线（边缘墨占比 < `rule_ink`）返回 0。

    从边缘起，墨占比 ≥ `rule_ink` 的算框线身；之后一路下降的算框线的毛边，降到第一个谷为止（不越过 `cap`×列宽）。
    """
    q = profile if side == "L" else profile[::-1]
    if len(q) == 0:
        return 0
    start = 0
    if q[0] < rule_ink:
        start = _floating_rule_start(q, rule_ink, cap)
        if start < 0:
            return 0
    i, lim = start, min(len(q) - 1, start + int(cap * len(q)))
    while i < lim and (q[i] >= rule_ink or q[i + 1] < q[i] - 1e-9):
        i += 1
    if start and i >= lim and q[i] >= rule_ink:
        return 0          # 浮线必须在宽度上限内收住，否则是一大片墨不是线
    return i


#: 浮线（框线不贴窗口缘、与边之间隔着一段白）：线身峰值至少这么高才认（字的竖笔投影到不了；框线通常 0.8 以上）
FLOAT_PEAK = 0.6
#: 浮线：窗口缘到线之间的白边（墨占比 < `FLOAT_BLANK`）最多占列宽这么多
FLOAT_REACH = 0.35
FLOAT_BLANK = 0.05
#: 浮线：从墨出现（≥ `FLOAT_BLANK`）到线身峰值（≥ `FLOAT_PEAK`）至多隔列宽这么多（线是陡起的；斜线、毛边有一段缓坡）
FLOAT_RAMP = 0.12


def _floating_rule_start(q: np.ndarray, rule_ink: float, cap: float) -> int:
    """窗口缘没有框线时，看缘外一段白边之后是不是紧跟一条粗框线（朱楓林集册2 第 9 列：窗口比别列宽 60px，
    粗版框离缘 45–65px，旧判据只认贴缘的线，线被当字留下、框进字框）。返回线身起点（距边缘像素数），没有返回 -1。"""
    n = len(q)
    ink = np.flatnonzero(q[:int(FLOAT_REACH * n) + 1] >= FLOAT_BLANK)
    if len(ink) == 0 or ink[0] == 0:
        return -1
    j = int(ink[0])
    pk = np.flatnonzero(q[j:j + int(FLOAT_RAMP * n) + 1] >= FLOAT_PEAK)
    if len(pk) == 0:
        return -1
    body = np.flatnonzero(q[j:j + int(FLOAT_RAMP * n) + 1] >= rule_ink)
    return j + int(body[0])


#: `keep_blobs`：切点要保住的「跨着切点的墨块」至少这么大（窗口面积的比例）才算字笔、不是碎墨
BLOB_AREA = 0.0005
#: `keep_blobs`：墨块高度超过这个比例的行范围就不是字（竖线、连成片的框线渣）
BLOB_MAX_H = 0.12
#: `restore_cut_blobs`：整块都在被抹区的墨块，宽至少这么多（列宽比例）才还——更窄的是界行渣；离留下的墨至多这么远（列宽比例，作膨胀核直径，实际半径一半）
NEAR_MIN_W = 0.05
#: `restore_cut_blobs`：墨块宽度上限（列宽比例；字最宽占一整个半行，版框带横贯整列宽）
MAX_W = 0.6
#: `restore_cut_blobs`：跨边界的墨块留下的部分至少占这么多（面积比）才还被抹的那一角；少于就是邻列伸来的半个字
KEPT_MIN = 0.5
NEAR_GAP = 0.04


def keep_blob_cut(ink: np.ndarray, side_edge: int, cut: int, area_min: float, max_h: float) -> int:
    """切点别切进字里：`ink` 是**这一侧贴在 0 位**的布尔图（右侧已左右翻转），`side_edge`＝框线结束位置（该侧边缘数起），
    `cut`＝原切点（从该侧边缘数起，保留 [cut, …)）。框线那几列先抹掉，剩下的连通块里**跨着切点**（一半在切点外、一半在保留区）、
    保留区内面积够大、不太高的，就是被切半的字笔：把切点外移到这些块的最外缘（不越过框线）。"""
    import cv2
    h = ink.shape[0]
    m = ink.copy()
    m[:, :side_edge] = False
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    new = cut
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if not (x < cut < x + bw) or bh > max_h * h:
            continue
        if int((lab[y:y + bh, cut:x + bw] == i).sum()) < area_min:
            continue
        new = min(new, x)
    return max(new, side_edge)


def restore_cut_blobs(den: np.ndarray, stripped: np.ndarray, ink_threshold: int = 128,
                      area_min_frac: float = BLOB_AREA, max_h_frac: float = BLOB_MAX_H) -> np.ndarray:
    """把「被抹界行抹到半截的字」还回来（CV2 2026-12-22，全上古文 001 夹注 a 半右缘／b 半左缘被削 13 格）。

    `strip_column_rules` 按 240 行横条各判一次带，贴边档遇到字笔一路伸到列图边（没有界行，字压着窗口缘）时，
    会把边上那截连同字笔一起抹白（001:65:6:1a「大」的右捺）。这里在整列图上找连通墨块：**跨着抹白边界**
    （一部分被抹、一部分留下）、高度不超过列高 `max_h_frac`（字笔不会比一个字高；界行与字粘连成一整条的块更高，不还）、
    被抹的面积 ≥ `area_min_frac`×列面积（碎墨不还）的，整块被抹的部分还回去。`den` 是抹之前的列图，
    `stripped` 是抹之后的，返回新图（尺寸不变）。"""
    import cv2
    ink = den < ink_threshold
    kept = stripped < ink_threshold
    removed = ink & ~kept
    if not removed.any() or not kept.any():
        return stripped
    h, w = den.shape[:2]
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    near = None
    out = stripped
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if bh > max_h_frac * h or bw > MAX_W * w:      # 太高（界行连着字）、太宽（横贯的版框带）都不是被抹半截的字
            continue
        sel = lab[y:y + bh, x:x + bw] == i
        rem = removed[y:y + bh, x:x + bw] & sel
        if int(rem.sum()) < area_min_frac * w * h:
            continue
        n_kept = int((kept[y:y + bh, x:x + bw] & sel).sum())
        if n_kept and n_kept < KEPT_MIN * area:
            continue          # 大半在被抹区：邻列伸过来的半个字（窗口缘截断），不是本列字被抹了一角
        if not n_kept:
            # 整块都在被抹的区里：字笔中间断开的一截（001:65:6:1a「大」右捺与身子隔了条缝）。离留下的墨不远、
            # 有字笔的宽度（细竖条是界行渣）才还
            if bw < NEAR_MIN_W * w:
                continue
            if near is None:
                k = max(3, int(round(NEAR_GAP * w))) | 1
                near = cv2.dilate(kept.astype(np.uint8), np.ones((k, k), np.uint8)).astype(bool)
            if not near[y:y + bh, x:x + bw][sel].any():
                continue
        if out is stripped:
            out = stripped.copy()
        out[y:y + bh, x:x + bw][rem] = den[y:y + bh, x:x + bw][rem]
    return out


def side_cut_points(raw: np.ndarray, top: float, bottom: float, ink_threshold: int = 128,
                    row_margin: int = 60, inset: int = 2, reach: float = REACH,
                    keep_blobs: bool = False) -> tuple[int, int] | None:
    """左右切掉位置 `(x_left, x_right)`（列图坐标，半开区间：保留 [x_left, x_right)）。

    整列竖直墨量投影，**只取上下边框之间的行、且离上下边框各留 `row_margin` 行不算**（横框墨、字压框的墨
    会把投影带偏，用户 2026-11-25 看图指出）。各侧在框线之后 `reach`×列宽 的窗口里，取**第一个**够低
    （≤ 窗口最小 + `LOW_TOL`）的位置，再往里缩 `inset` 像素（不越出这段够低的带）。行范围不足 200 行返回 None。
    """
    h, w = raw.shape[:2]
    y0 = int(max(0, top)) + row_margin
    y1 = int(min(h, bottom)) - row_margin
    if y1 - y0 < 200:
        return None
    p = (raw[y0:y1] < ink_threshold).mean(axis=0)
    out = []
    for side in ("L", "R"):
        q = p if side == "L" else p[::-1]
        lo = side_rule_inner_edge(p, side) + 1
        seg = q[lo:lo + max(1, int(w * reach))]
        if len(seg) == 0:
            return None
        m = float(seg.min())
        i0 = int(np.argmax(seg <= m + LOW_TOL))
        i1 = i0
        while i1 + 1 < len(seg) and seg[i1 + 1] <= m + LOW_TOL:     # 这段够低的带
            i1 += 1
        x = lo + min(i0 + inset, i1)
        if keep_blobs:
            ink = (raw[y0:y1] < ink_threshold)
            if side == "R":
                ink = ink[:, ::-1]
            x = keep_blob_cut(ink, lo - 1, x, BLOB_AREA * w * (y1 - y0), BLOB_MAX_H)
        out.append(x if side == "L" else w - 1 - x)
    xl, xr = out[0], out[1] + 1
    return (xl, xr) if xr > xl else None


def floating_rule_sides(raw: np.ndarray, top: float, bottom: float, ink_threshold: int = 128,
                        row_margin: int = 60) -> tuple[bool, bool]:
    """`(左, 右)` 哪一侧的框线是「浮线」（不贴窗口缘、与缘之间隔着一段白，见 `_floating_rule_start`）。

    文字带 `band` 用的是旧算法，认不出浮线：窗口把线外那段白边和线一起算进文字带（朱楓林集册2 第 9 列窗 229 宽，
    字只占右侧约 150）。下游夹注判据按窗口量字的跨度与左右偏置，窗口宽出一截、字偏在一侧，整字被当成靠右的
    單行小注（`jiazhu_split.solo_notes`，v0.12.27 起 7 页 27 格误成 a 半格）。取景范围与投影行范围同 `side_cut_points`。"""
    h, w = raw.shape[:2]
    y0 = int(max(0, top)) + row_margin
    y1 = int(min(h, bottom)) - row_margin
    if y1 - y0 < 200:
        return (False, False)
    p = (raw[y0:y1] < ink_threshold).mean(axis=0)
    out = []
    for side in ("L", "R"):
        q = p if side == "L" else p[::-1]
        out.append(len(q) > 0 and q[0] < RULE_INK and _floating_rule_start(q, RULE_INK, RULE_CAP) >= 0
                   and side_rule_inner_edge(p, side) > 0)
    return (out[0], out[1])
