"""列首／列尾字框剥上下版框线（cell_shrink `end_rule_trim`，CV2 2026-12-02）。

Sheldon 12-02 定：字框不应带上下边框，**1px 也算带**。做法「框线内缩」：在列端那条边附近认出版框横线所在的行，
把框边收到线行里侧，再贴墨。只改列端那一边，左右与字间的边不动。

认线（`frame_rows`）：以整列宽为准、框左右各外伸 `ext`×列宽开窗；逐行先去竖笔竖界行（竖向开运算），把 ≤`close_frac`×半页宽的断口连上
（磨断的虚线内框），只留长 ≥`run_min`×列宽的横段；一行算线＝整窗长段覆盖 ≥`full_min`、列左右外伸段较少一侧 ≥`side_min`
且（两侧都 ≥`side_both` 或较多一侧 ≥`side_one`）。线行上下 `fringe_frac`×半页宽行内、去竖笔后整窗墨 ≥`fringe_raw` 的毛边并进来（用去竖笔后的墨，免得把压在线上的字脚当毛边：朱楓林集 1:101:3:20「而」两腿）。
字自己的横画只在本列里、外伸段没有长横段，所以不算线；邻列的字墨被竖向开运算与「长段」两道筛掉。

框里的线行只认从列端那条边往里连着的一段（`edge_band`；中间可隔空白行或 1–2 行淡毛边）。更深处的「线行」是字的横画连到邻列，不算。

护栏：要收掉的那截里，不在线行上、又和留下的字墨连着的墨（穿线的笔画，如越过内框的勾）≥ max((`guard_side`×半页宽)², `guard_frac`×框面积)
就不收（越框的字按 cut-frame 口径整字进框）。

坐标：`bbox_page` 右上原点，原图上框是 [W−1−x1, W−1−x0) × [y0, y1)，四舍五入取整（同 `cell_shrink._trim_ink`）。

长度阈值一律按半页宽（页图宽 W）的比例记（Sheldon 12-02 通用规矩：换分辨率不错），列宽倍数的照旧。
"""
from __future__ import annotations

import numpy as np
from pydantic import BaseModel

INK = 128


class EndRuleTrimParams(BaseModel):
    """`CellShrinkParams.end_rule_trim` 的判据（CV2 2026-12-02，六书 bench 列端格上量的，见模块头）。"""
    ext: float = 1.5           # 线窗：框（整列宽）左右各外伸几倍列宽
    run_min: float = 0.4       # 长横段：至少几倍列宽
    close_frac: float = 0.008  # 虚线断口：≤ 此比例×半页宽的空隙连上（半页宽 1790px 的史記约 15px）
    vert_frac: float = 0.008   # 去竖笔：竖向开运算核高 max(此比例×半页宽, 0.3×列宽)
    full_min: float = 0.5
    side_min: float = 0.2
    side_both: float = 0.4
    side_one: float = 0.6
    fringe_raw: float = 0.25
    fringe_frac: float = 0.0011  # 毛边最多长几行：此比例×半页宽（史記约 2 行），至少 1 行
    reach_out: float = 0.6     # 认线的行窗：框外几倍框高
    reach_in: float = 0.35     # 框里几倍框高
    guard_side: float = 0.0025  # 护栏下限：穿线墨 ≥ (此比例×半页宽)²（史記约 20px）
    guard_frac: float = 0.01
    #: 斜线线头补认（QTW 12-10 末格带底线 24 格；缺省关，关时不进参数 dump）：`frame_rows` 一行都认不出时（线斜着压过来，窗内每行只占列宽 13–48%，
    #: 列端列另一侧没有线可外伸），框里与列端那条边相接的墨块——竖向各扩 `ext_gap` 行连上毛边后一直连到框外、且顶点落在框靠列端 `ext_top`×框高以内、
    #: 顶点之上有空白行——当作线头收掉。0＝关。
    ext_top: float = 0.0
    ext_gap: int = 3


def frame_rows(ink: np.ndarray, y_lo: int, y_hi: int, lx0: int, lx1: int, w: float, p: EndRuleTrimParams) -> set[int]:
    """[y_lo, y_hi) 里的版框横线行（原图行号）。`ink` 0/1 左上原点；[lx0, lx1) 是整列的横向范围，`w` 是参考列宽。"""
    import cv2
    H, W = ink.shape
    close_px, vert_px = max(3, round(p.close_frac * W)), max(3, round(p.vert_frac * W))
    ext = max(10, int(p.ext * w))
    a, b = max(0, lx0 - ext), min(W, lx1 + ext)
    y_lo, y_hi = max(0, y_lo), min(H, y_hi)
    if y_hi <= y_lo or b - a < 10:
        return set()
    seg = np.ascontiguousarray(ink[y_lo:y_hi, a:b], dtype=np.uint8)
    vert = cv2.morphologyEx(seg, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(vert_px, int(0.3 * w)))))
    hseg = seg & (1 - vert)
    clo = cv2.morphologyEx(hseg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (close_px, 1)))
    run = cv2.morphologyEx(clo, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(8, int(p.run_min * w)), 1)))
    full, raw = run.mean(1), hseg.mean(1)
    L = run[:, : lx0 - a].mean(1) if lx0 > a else full
    R = run[:, lx1 - a:].mean(1) if b > lx1 else full
    rawL = hseg[:, : lx0 - a].mean(1) if lx0 > a else None
    rawR = hseg[:, lx1 - a:].mean(1) if b > lx1 else None
    rows = {y_lo + i for i in range(len(full))
            if (full[i] >= p.full_min and min(L[i], R[i]) >= p.side_min
                and (min(L[i], R[i]) >= p.side_both or max(L[i], R[i]) >= p.side_one))
            or (rawR is not None and L[i] >= 0.8 and rawR[i] <= 0.05)
            or (rawL is not None and R[i] >= 0.8 and rawL[i] <= 0.05)}
    for _ in range(max(1, round(p.fringe_frac * W))):
        for y in list(rows):
            for yy in (y - 1, y + 1):
                if yy not in rows and y_lo <= yy < y_hi and raw[yy - y_lo] >= p.fringe_raw:
                    rows.add(yy)
    return rows


def edge_band(ink: np.ndarray, rows: set[int], ya: int, yb: int, lx0: int, lx1: int, end: str) -> list[int]:
    """框 [ya, yb) 里从列端那条边往里连着的线行（中间可隔空白行；1–2 行淡毛边后面还是线行也算；
    首条线行之前若只有不穿线的薄竖界行线头 < 8% 框宽，一并并入；竖笔直接穿过框线继续进框的拒收）。"""
    seq = list(range(ya, yb)) if end == "head" else list(range(yb - 1, ya - 1, -1))
    out: list[int] = []
    pre: list[int] = []
    seen_row = False
    bw = max(1, lx1 - lx0)
    for i, r in enumerate(seq):
        if r in rows:
            if not seen_row and pre:
                # 找到紧接的连续线行尾端后一截（跳 1–2 行毛边）
                j = i
                while j < len(seq) and (seq[j] in rows or (j + 1 < len(seq) and seq[j + 1] in rows)):
                    j += 1
                pre_x = ink[pre, lx0:lx1].any(axis=0)
                past = seq[j:j + 3]
                if past and ink[past, lx0:lx1][:, pre_x].any():
                    return []
                out.extend(pre)
                pre.clear()
            seen_row = True
            out.append(r)
        elif ink[r, lx0:lx1].any():
            if seen_row and any(q in rows for q in seq[i + 1:i + 3]):
                out.append(r)
                continue
            if not seen_row and ink[r, lx0:lx1].sum() < 0.08 * bw and any(q in rows for q in seq[i + 1:]):
                pre.append(r)
                continue
            if not seen_row and any(q in rows for q in seq[i + 1:i + 3]):
                out.append(r)
                seen_row = True
                continue
            break
    return sorted(out)


def tl_box(bbox, W: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = bbox
    return max(0, int(round(W - 1 - x1))), int(round(y0)), min(W, int(round(W - 1 - x0))), int(round(y1))


def _slanted_line_rows(ink: np.ndarray, ya: int, yb: int, lx0: int, lx1: int, end: str, p: EndRuleTrimParams) -> list[int]:
    """斜线线头（见 `EndRuleTrimParams.ext_top`）：返回框里该收掉的行（原图行号）。"""
    import cv2
    H, W = ink.shape
    bh = yb - ya
    reach = max(6, int(0.2 * bh))
    y_lo, y_hi = (ya, min(H, yb + reach)) if end == "tail" else (max(0, ya - reach), yb)
    if y_hi - y_lo < 8 or lx1 - lx0 < 8:
        return []
    seg = np.ascontiguousarray(ink[y_lo:y_hi, lx0:lx1], dtype=np.uint8)
    dil = cv2.dilate(seg, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 2 * p.ext_gap + 1)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(dil, connectivity=8)
    lim = p.ext_top * bh
    rows: set[int] = set()
    for i in range(1, n):
        gy0, gy1 = y_lo + int(st[i, 1]), y_lo + int(st[i, 1] + st[i, 3])
        ys = np.flatnonzero((seg * (lab == i)).any(axis=1)) + y_lo      # 块里真有墨的行（扩出来的不算）
        if ys.size == 0:
            continue
        top, bot = int(ys[0]), int(ys[-1])
        if end == "tail" and bot >= yb + 2 and yb - lim <= top < yb:
            # 顶点之上要有空白行：块与字身没连着（连着的是字，不是线）
            above = seg[max(0, top - y_lo - p.ext_gap - 1):top - y_lo]
            if above.shape[0] and not above.any(axis=1).all():
                rows.update(range(top, yb))
        if end == "head" and top <= ya - 2 and ya < bot + 1 <= ya + lim:
            below = seg[bot + 1 - y_lo:bot + 1 - y_lo + p.ext_gap + 1]
            if below.shape[0] and not below.any(axis=1).all():
                rows.update(range(ya, bot + 1))
    return sorted(rows)


def _straddle_rows(ink: np.ndarray, ya: int, yb: int, lx0: int, lx1: int, end: str, p: EndRuleTrimParams) -> list[int]:
    """横带骑边（见 `EndRuleTrimParams.ext_top`）：列端那条框边上，边外紧接一条占框宽 ≥0.6 的实线、框里靠边连续几行还有 ≥0.15 的线头墨
    ＝版框线被框边切了一刀，框里留着线头。返回框里该收掉的行（原图行号）；字自己的横笔不会被框边切开（框是贴着墨收的），不中。"""
    H, _ = ink.shape
    w = lx1 - lx0
    lim = max(2, int(round(p.ext_top * (yb - ya))))
    if w < 8:
        return []
    def fr(y: int) -> float:
        return float(ink[y, lx0:lx1].sum()) / w if 0 <= y < H else 0.0
    # 边外紧接实线（≥0.6 框宽），框里靠边连续几行有线头墨（≥0.15）：线被框边切了一刀
    if end == "tail":
        if not (fr(yb) >= 0.6 or fr(yb + 1) >= 0.6):
            return []
        ys = []
        y = yb - 1
        while y >= yb - lim and fr(y) >= 0.15:
            ys.append(y)
            y -= 1
        return sorted(ys) if y >= yb - lim else []
    if not (fr(ya - 1) >= 0.6 or fr(ya - 2) >= 0.6):
        return []
    ys = []
    y = ya
    while y < ya + lim and fr(y) >= 0.15:
        ys.append(y)
        y += 1
    return ys if y < ya + lim else []


def end_rule_trim_box(ink: np.ndarray, bbox, end: str, col_x: tuple[int, int], ref_w: float | None,
                      p: EndRuleTrimParams) -> tuple[float | None, dict]:
    """列端字框收掉框里的版框线行。返回 (新的列端边 y（head＝y0、tail＝y1，原图行号）或 None 不改, 信息)。"""
    import cv2
    H, W = ink.shape
    lx0, ya, lx1, yb = tl_box(bbox, W)
    ya, yb = max(0, ya), min(H, yb)
    w, h = lx1 - lx0, yb - ya
    if h < 8 or w < 4:
        return None, {}
    cx0, cx1 = col_x
    cw = max(cx1 - cx0, ref_w or 0)
    lo, hi = ((ya - int(p.reach_out * h), ya + int(p.reach_in * h)) if end == "head"
              else (yb - int(p.reach_in * h), yb + int(p.reach_out * h)))
    rows = frame_rows(ink, lo, hi, cx0, cx1, cw, p)
    inside = edge_band(ink, rows, ya, yb, lx0, lx1, end)
    if p.ext_top > 0:      # frame_rows 只认出一部分行（线头毛边没认）时也补：并集
        inside = sorted(set(inside) | set(_slanted_line_rows(ink, ya, yb, lx0, lx1, end, p)) | set(_straddle_rows(ink, ya, yb, lx0, lx1, end, p)))
    if not inside:
        return None, {}
    edge = max(inside) + 1 if end == "head" else min(inside)
    loc = np.ascontiguousarray(ink[ya:yb, lx0:lx1], dtype=np.uint8).copy()
    for r in inside:
        loc[r - ya] = 0
    info = {"rows": len(inside)}
    cut = edge - ya
    drop = loc[:cut] if end == "head" else loc[cut:]
    if drop.any():
        _, cc = cv2.connectedComponents(loc, connectivity=8)
        dl, kl = (cc[:cut], cc[cut:]) if end == "head" else (cc[cut:], cc[:cut])
        shared = (set(np.unique(dl).tolist()) & set(np.unique(kl).tolist())) - {0}
        cross = int(sum(int((dl == lab).sum()) for lab in shared))
        if cross >= max((p.guard_side * W) ** 2, p.guard_frac * w * h):
            info["guard"] = cross
            return None, info
    # 贴墨：跳过线行抹掉后没墨的行
    if end == "head":
        ny = edge
        while ny < yb and not loc[ny - ya].any():
            ny += 1
        if ny >= yb:
            return None, info
    else:
        ny = edge
        while ny > ya and not loc[ny - 1 - ya].any():
            ny -= 1
        if ny <= ya:
            return None, info
    return float(ny), info


def end_frame_rows(ink: np.ndarray, bbox, end: str, col_x: tuple[int, int], ref_w: float | None,
                   p: EndRuleTrimParams | None = None) -> int:
    """列端格框里从列端那条边连进来的版框线行数（0＝不带框）。`cut-tb-frame` 的尺子与出口闸 `cell_end_frame` 旗共用这一个量法；
    `end_rule_trim` 剥的也是同一批行（尺子参数 `p` 不给就用缺省，与 bench 钉死的 RULER 同值）。"""
    p = p or EndRuleTrimParams()
    H, W = ink.shape
    lx0, ya, lx1, yb = tl_box(bbox, W)
    ya, yb = max(0, ya), min(H, yb)
    h = yb - ya
    if h < 8 or lx1 - lx0 < 4:
        return 0
    lo, hi = ((ya - int(p.reach_out * h), ya + int(p.reach_in * h)) if end == "head"
              else (yb - int(p.reach_in * h), yb + int(p.reach_out * h)))
    rows = frame_rows(ink, lo, hi, col_x[0], col_x[1], max(col_x[1] - col_x[0], ref_w or 0), p)
    return len(edge_band(ink, rows, ya, yb, lx0, lx1, end))
