# -*- coding: utf-8 -*-
"""`row_segment` 印章遮挡／去印点／框线残渣／书名列拟合辅助函数（自 `row_segment.py` 拆出，纯搬家，零行为变化）。"""

from __future__ import annotations

import numpy as np

from ..impl.keben.row_boundaries import _thin_bar, YI_LISTEND_MAX_W, YI_LISTEND_MID
from ..products.kinds.cells import PageCells
from ._warpmap import ColumnMapper


#: 列端框线残渣判据：像字的墨行（行墨 ≥ 0.08 列宽且 < 0.5 列宽，同 row_boundaries 的空白格口径）
#: 合起来不到这么多个 period，且满宽横线（±3 行）以外的墨占格面积不到 FRAME_JUNK_RESID，就当这一格没有字
FRAME_JUNK_CHARLIKE = 0.15
FRAME_JUNK_RESID = 0.03


#: 越界墨判据：格里有墨的行中，墨伸到内容窗口左右两侧 EDGE_BAND 列宽以内的行占到 EDGE_ROWS 以上，算越过了界行。
#: 字守在本列界行之内（殿本 vol05/vol09 七千多个字格：95% 分位 0.01、99.9% 分位 0.3）；跨好几列的印章、
#: 整片墨污才伸到列边上（表空格里的这类墨中位 0.39）
EDGE_BAND = 0.06
EDGE_ROWS = 0.35

#: 碎墨判据：格里的墨落在大连通块（面积 > STROKE_AREA 像素，同 occlusion.OCC_AREA_MAX，字的笔画主体）里的比例
#: 不到 STROKE_FRAC，算不像字。字的墨几乎都连成笔画（殿本 vol04/vol09 七万三千个表认下的字格：0.1% 分位 0.75，
#: 中位 1.0）；印章的印泥斑点、篆文残笔是成片的小墨点（vol04 p3 印章压着的表空格 0~0.69）
STROKE_AREA = 150
STROKE_FRAC = 0.75
#: 竖线判据：格里有墨的像素列（一列至少 2 个墨点）不到内容宽的 VLINE_COLS，墨只是一两道竖线（印框的边、界行残段），
#: 不是字——再窄的字也横跨大半格宽（殿本 vol04 p127 c7、vol05 p188 c7：印框左右边落在列端表空格里）
VLINE_COLS = 0.2


def _edge_rows(ink) -> float:
    """格内（二值）墨伸到左右侧边的行数 ÷ 有墨的行数。"""
    w = ink.shape[1]
    e = max(2, int(w * EDGE_BAND))
    rows = int(ink.any(axis=1).sum())
    if rows == 0:
        return 0.0
    return float((ink[:, :e].any(axis=1) | ink[:, -e:].any(axis=1)).sum()) / rows


def _stroke_mask(ink):
    """（二值）墨里属于大连通块（笔画）的像素。"""
    import cv2
    _n, lab, st, _c = cv2.connectedComponentsWithStats(ink.astype("uint8"), connectivity=8)
    big = st[:, cv2.CC_STAT_AREA] > STROKE_AREA
    big[0] = False
    return big[lab]




#: 「整块笔画」：最大连通块面积 ≥ 这么多倍 period²（「史」0.30；印泥斑点粘成的团 ≤ 0.10）
BIG_STROKE = 0.15
#: 表的段尾那格算「图上没有字」：连不成笔画，且墨占比低于此（汉书 01:38:1 只剩印泥斑点 0.04；细笔画的字也有 0.1 上下）
TAIL_EMPTY_INK = 0.06


def _big_stroke(ink, period: float) -> bool:
    """这一格（二值）墨里有没有字的整块笔画：最大连通块够大。"""
    import cv2
    if not ink.any():
        return False
    _n, _lab, st, _c = cv2.connectedComponentsWithStats(ink.astype("uint8"), connectivity=8)
    return float(st[1:, cv2.CC_STAT_AREA].max()) >= BIG_STROKE * period * period


def _blank_frame_junk(img, cells, occ: set, content_x, ink_threshold: int, period: float, in_seal=None,
                      seal_gaps: bool = False) -> int:
    """表说该空、又在表的首字之前或末字之后（列端那一段表空格；表说整列空就是整列）的非空格（字、單行小注、雙行小注的半格都算），
    里面的墨不像字就改成 blank，返回改了几格。不像字 = 只有框线／零星碎点，或者墨越过了界行（印章、墨污，见
    EDGE_ROWS），或者墨大多是碎点、连不成笔画（印章，见 STROKE_FRAC），或者墨只是一两道竖线（见 VLINE_COLS），或者格一半以上落在印框里（`in_seal(cell)`，
    印来自印章定位 `seals`，见 `_in_seal`）。

    `seal_gaps`（书级代码 `seal_ink.GAP_SLOTS_EMPTY`）：表首字与末字之间、表说空的格位（字距拉开的题署行）落在印框里的也记空，
    只认 `in_seal`，不跑上面那些墨像不像字的判据。"""
    body = sorted(occ)
    lo, hi = (body[0], body[-1]) if body else (1, 0)
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    cw = x1 - x0
    ink = g[:, x0:x1] < ink_threshold
    stroke = _stroke_mask(ink)
    row = ink.sum(axis=1)
    charlike = (row >= 0.08 * cw) & (row < 0.5 * cw)
    frame = row >= 0.5 * cw
    near = frame.copy()
    for d in (1, 2, 3):
        near[d:] |= frame[:-d]
        near[:-d] |= frame[d:]
    order = sorted(cells, key=lambda c: c.y0)
    # 表的末段整段低了一格（段尾那格图上没有墨、段首上面那格有整块笔画）：段首上面那格是真字，印泥斑点里也不记空
    # （汉书 01:38:1「史部一」，表说 13–15、图上 12–14，「史」压在印泥里被记空）
    def _no_char(c) -> bool:
        a, b = max(0, int(c.y0)), min(h, int(c.y1))
        return not stroke[a:b].any() and (b <= a or float(ink[a:b].mean()) < TAIL_EMPTY_INK)

    head_up = None
    if body and hi - 1 in occ:
        k = hi
        while k - 1 in occ:
            k -= 1
        last = [c for c in cells if c.slot == hi]
        if k - 1 >= 1 and last and all(c.kind == "blank" or _no_char(c) for c in last):
            head_up = k - 1
    n = 0
    for c in order:
        if c.kind == "blank" or c.slot in occ:
            continue
        if c.slot == head_up and _big_stroke(ink[max(0, int(c.y0)):min(h, int(c.y1))], period):
            continue
        if lo <= c.slot <= hi:
            if seal_gaps and in_seal is not None and in_seal(c):
                c.kind = "blank"
                n += 1
            continue
        a, b = max(0, int(c.y0)), min(h, int(c.y1))
        if b <= a:
            continue
        if in_seal is not None and in_seal(c):
            c.kind = "blank"
            n += 1
            continue
        resid = float(ink[a:b][~near[a:b]].sum()) / ((b - a) * cw)
        frame_only = charlike[a:b].sum() < FRAME_JUNK_CHARLIKE * period and resid < FRAME_JUNK_RESID
        n_ink = int(ink[a:b].sum())
        speckle = n_ink > 0 and stroke[a:b].sum() < STROKE_FRAC * n_ink
        vline = n_ink > 0 and int((ink[a:b].sum(axis=0) >= 2).sum()) < VLINE_COLS * cw
        if frame_only and _thin_bar(ink[a:b].astype('uint8'), period, max_w=YI_LISTEND_MAX_W, mid_band=YI_LISTEND_MID):
            continue          # 居中的一道横（「一」）：宽得够、又没满宽，是字不是框线（殿本 vol21 186:7 列首「一」被记空，格数少一）
        if frame_only or speckle or vline or _edge_rows(ink[a:b]) >= EDGE_ROWS:
            c.kind = "blank"
            n += 1
    return n


#: 书名列候选（`layout_title_fit`）：本列字距 ÷ 页级格高 的合理范围（出了就不出这张候选：多半墨的起止量错了）
TITLE_FIT_PITCH = (0.78, 1.12)
#: 量墨的起止：一行墨 ≥ 这么多列宽算有字；满宽（≥ TITLE_FIT_FRAME 列宽）且薄的行是框线，不算
TITLE_FIT_INK, TITLE_FIT_FRAME = 0.06, 0.5
#: 挑字缝时格高偏离本列字距的权重（偏一成格高 ≈ 0.04×权重，对比缝窄一档的代价 ≤1）
TITLE_FIT_LEN_W = 4.0


def _title_run(lay: dict, occ: set) -> "tuple[int, int] | None":
    """表的这一列是不是「书名＋双行小注」：格连成一段 s0..s1，小注／半格是段尾那几格（中间不夹正文），
    书名至少 2 格。是就返回 (s0, s1)，不是 None。"""
    if not occ or int(lay.get("raised", 0)):
        return None
    notes = set(lay.get("notes") or ()) | set(lay.get("half") or ())
    s0, s1 = min(occ), max(occ)
    if not notes or s0 < 1 or set(range(s0, s1 + 1)) != set(occ):
        return None
    n0 = min(notes)
    if notes != set(range(n0, s1 + 1)) or n0 - s0 < 2:
        return None
    return s0, s1


def _title_gap_cuts(has, k: int, pitch: float) -> "list[float] | None":
    """在一段墨（`has`：逐行有没有墨）里挑 k-1 条格线，都落在白行段（字缝）的正中：DP 让每格高接近 `pitch`、
    缝越宽越好（字内的小白缝 2–4 行，字间缝 8–20 行）。白行段不够 k-1 个返回 None。"""
    import numpy as np
    n = len(has)
    gaps = []
    i = 0
    while i < n:
        if not has[i]:
            j = i
            while j < n and not has[j]:
                j += 1
            if i > 0 and j < n:
                gaps.append(((i + j) / 2.0, j - i))
            i = j
        else:
            i += 1
    m = len(gaps)
    if m < k - 1:
        return None
    if k == 1:
        return []
    wide = max(2.0, 0.1 * pitch)

    def seg(a: float, b: float) -> float:
        return ((b - a - pitch) / pitch) ** 2 * TITLE_FIT_LEN_W

    def gap(w: float) -> float:
        return 1.0 - min(1.0, w / wide)
    INF = float("inf")
    # D[j][g]：第 j 条线（1..k-1）落在缝 g 上的最小代价
    D = np.full((k, m), INF)
    B = np.zeros((k, m), dtype=int)
    for g in range(m):
        D[1][g] = seg(0.0, gaps[g][0]) + gap(gaps[g][1])
    for j in range(2, k):
        for g in range(j - 1, m):
            best, arg = INF, -1
            for q in range(j - 2, g):
                v = D[j - 1][q] + seg(gaps[q][0], gaps[g][0])
                if v < best:
                    best, arg = v, q
            D[j][g] = best + gap(gaps[g][1])
            B[j][g] = arg
    last = min(range(k - 2, m), key=lambda g: D[k - 1][g] + seg(gaps[g][0], float(n)))
    if D[k - 1][last] == INF:
        return None
    out = [last]
    for j in range(k - 1, 1, -1):
        out.append(int(B[j][out[-1]]))
    return [gaps[g][0] for g in reversed(out)]


def _title_fit_bounds(img, lay: dict, occ: set, n_body: int, n_raised: int, content_x, border_top: float,
                      border_bottom: float, period: float, ink_threshold: int) -> "list[float] | None":
    """书名列（`_title_run`）的候选格线：表的 s0..s1 这一段按本列墨的起止等分（本列字距），段前的空格往上、
    段后的空格往下照页级格高排；n_body+1 条（不认抬头列）。格线由 `segment_column` 再就近落缝。
    墨的起止：从 border_top 往下第一段连着有墨（≥ 0.25 格）的行起，到这一段该有的高（×1.15）以内最后一行墨止；
    满宽薄行（框线）不算墨。量不出、或字距出了 TITLE_FIT_PITCH 就返回 None。"""
    import numpy as np
    run = _title_run(lay, occ)
    if run is None or n_raised:
        return None
    s0, s1 = run
    k = s1 - s0 + 1
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    cw = x1 - x0
    row = (g[:, x0:x1] < ink_threshold).sum(axis=1).astype(float)
    has = row >= TITLE_FIT_INK * cw
    frame = row >= TITLE_FIT_FRAME * cw
    # 满宽的行只有成段很薄（≤ 0.08 格）时才当框线去掉；字里的满宽横画上下连着字墨，不碰
    thin = max(2, int(0.08 * period))
    i = 0
    while i < h:
        if frame[i]:
            j = i
            while j < h and frame[j]:
                j += 1
            above = i > 0 and has[i - 1] and not frame[i - 1]
            below = j < h and has[j] and not frame[j]
            if j - i <= thin and not (above and below):
                has[i:j] = False
            i = j
        else:
            i += 1
    lo = max(0, int(border_top - 0.3 * period))
    need = max(2, int(0.25 * period))
    top = None
    for y in range(lo, h - need):
        if has[y:y + need].all():
            top = y
            break
    if top is None:
        return None
    # 起点往上补到这段墨真正开头（need 窗口前面可能还有一两行墨）
    while top > lo and has[top - 1]:
        top -= 1
    lim = min(h, int(top + k * period * 1.15))
    ys = np.nonzero(has[top:lim])[0]
    if not len(ys):
        return None
    end = top + int(ys[-1]) + 1
    pitch = (end - top) / k
    if not (TITLE_FIT_PITCH[0] * period <= pitch <= TITLE_FIT_PITCH[1] * period):
        return None
    cuts = _title_gap_cuts(has[top:end], k, pitch)
    if cuts is None:
        return None
    lines = [float(top)] + [top + c for c in cuts] + [float(end)]          # s0 上沿 .. s1 下沿
    above = [top - (s0 - 1 - i) * period for i in range(s0 - 1)]          # 格 1..s0-1 的上沿
    below = [end + (i + 1) * period for i in range(n_body - s1)]          # 格 s1+1..n_body 的下沿
    out = above + lines + below
    if len(out) != n_body + 1:
        return None
    # 列图装不下的格（段后格太多）压到列图里：均分剩下的高，不让格线越界交叉
    if out[-1] > h - 1 and n_body > s1:
        room = (h - 1 - end) / (n_body - s1)
        if room < 0.3 * period:
            return None
        out = above + lines + [end + (i + 1) * room for i in range(n_body - s1)]
    if out[0] < 0:
        out[0] = 0.0
    # 段前的空格装不下（表说书名从第 s0 格起，图上书名顶到了版框）：这张表的起格不对，交给挪一格的那张
    if s0 > 1 and out[1] - out[0] < 0.5 * period:
        return None
    if any(b <= a for a, b in zip(out, out[1:])):
        return None
    return out


#: 格落在印里的两种量法（印来自印章定位 `seals` 产物，见 `_page_seals`）：大印——格与印框重叠 ≥ SEAL_OVERLAP；
#: 小印——格里 ≥ SEAL_STROKE 的墨属于压着印笔画覆盖区（`seal_detect.stroke_mask`）的连通块。小印按笔画量而不按框：
#: 印边只盖住一列的一小半时，那一列表空格里的墨仍是印（殿本 vol06 p149 c7）。
#: 表说整列空的列记空时（`_in_seal(stain_ink=True)`，只给 `_blank_frame_junk` 用）大印另认墨：格与印框重叠不到一半，但格里
#: ≥ SEAL_STROKE 的墨属于有墨点落在印框里的连通块，也算印——印边压着相邻空列的一窄条，碎墨切成格（史記 r53，SJ 2026-11-13）。
#: 有字的列不开：印压着题列时，字的下半截落在印框里，会被当印泥记空、格网挑错（史記 26 p166 c6「四」）。
SEAL_OVERLAP, SEAL_STROKE = 0.5, 0.7
#: 大印下的列：等距格网在印外比按打分挑出的格网多劈这么多个字，就不硬取等距格网（1.41）
STAIN_GRID_MARGIN = 2


def _is_halftone_seal(s) -> bool:
    """网点斑块印（seal_detect.halftone，v0.12.15 起缺省开）：kind=crisp、source=density、无模板。框由网格密度拉出，边界不准。"""
    return s.kind == "crisp" and s.source == "density" and not s.template


def _page_seals(ctx, page: int, halftone: bool = True) -> list[tuple]:
    """本页的印 [(规范空间印框 x0, y0, x1, y1, 小印笔画掩码或 None)]，掩码是左上原点整页的；读不到产物就是空表。
    `halftone=False` 不要网点斑块印：职名列路径按框重叠丢「落在印里的字」，网点印框会盖住压在印上的整列职名字
    （脉经 6:5:2 丢「聞檢院上護」5 字，v0.12.15–v0.12.30）；职名页本就不靠网点印（≤v0.12.14 没有这路印）。"""
    from .seal_detect import stroke_mask
    if not ctx.has_product("seals", page):
        return []
    ps = ctx.product("seals", page)
    return [(*s.bbox, stroke_mask(s, ps.height, ps.width)) for s in ps.seals if halftone or not _is_halftone_seal(s)]


def _restore_layout_body_slots(n_body_col: int, n_body: int, occ: set, *,
                               grow: bool = False, locked: bool = False) -> int:
    """格位表要求的正文格数多于 `effective_body_slots` 算出的 `n_body_col` 时（且未超出册版式 `n_body`，
    或开了 `layout_slots_grow`），不让页级周期估偏把满列少切一格（全唐文 055:p188:c1,c2）。
    错位短列（正格数 ≤ `n_body_col`）与人裁/逐列字数锁定列（`locked`）不动。"""
    if not occ:
        return n_body_col
    mx = max(occ)
    if grow and mx > n_body_col:
        return mx
    if not locked and n_body_col < mx <= n_body and sum(1 for s in occ if s > 0) > n_body_col:
        return mx
    return n_body_col


def _page_manual_seals(ctx, page: int) -> list[tuple]:
    """本页人定印框（`seal_detect.overrides`，`source="manual"`）→ 同 `_page_seals` 格式；读不到或没有人定印框返回空表。"""
    from .seal_detect import stroke_mask
    if not ctx.has_product("seals", page):
        return []
    ps = ctx.product("seals", page)
    return [(*s.bbox, stroke_mask(s, ps.height, ps.width)) for s in ps.seals if s.source == "manual"]


def _blank_page_manual_seals(columns, seals, wins, page_w, img_of, ink_threshold: int = 128,
                             max_outside_col: int = 3, max_outside_med: int = 1) -> int:
    """无格位表页（如件末空白藏书印页）有人定印框时：整页除印框外几乎无字（各列印外非空格 ≤ `max_outside_col`
    且中位 ≤ `max_outside_med`）才把印内格记空，避免误删带印正文／目录／无表 `text` 页的真字。人钉列不动。"""
    if not seals or not columns:
        return 0
    hits: list[tuple] = []
    outside_counts: list[int] = []
    for cc in columns:
        if not cc.ok or "manual_cells" in (cc.flags or ()):
            continue
        wrec = wins.column(cc.col) if wins is not None else None
        mapper = None if wrec is None else ColumnMapper.of(page_w, wrec)
        if mapper is None:
            continue
        in_seal = _in_seal(seals, mapper, img_of(cc.col), ink_threshold, stain_ink=True)
        if in_seal is None:
            continue
        in_cells = []
        n_out = 0
        for c in cc.cells:
            if c.kind == "blank":
                continue
            if in_seal(c):
                in_cells.append(c)
            else:
                n_out += 1
        outside_counts.append(n_out)
        if in_cells:
            hits.append((cc, in_cells))
    if not hits or not outside_counts:
        return 0
    s_out = sorted(outside_counts)
    med_out = s_out[len(s_out) // 2]
    if max(outside_counts) > max_outside_col or med_out > max_outside_med:
        return 0
    total = 0
    for cc, in_cells in hits:
        for c in in_cells:
            c.kind = "blank"
        cc.flags.append(f"manual_seal_blank：空白页人定印框内 {len(in_cells)} 格记空")
        total += len(in_cells)
    return total


def _seal_rim_residue(items, img, mapper, seals, ink_threshold: int = 128,
                      rim: float = 0.08, min_ink: float = 0.5) -> bool:
    """列首格或列尾格的中心落在某方印上下边的边带里（离印的上边或下边不到 `rim`×印高），且墨少于全列格墨中位的
    `min_ink`：这是印框残点切出的格。印框横贯各列，开运算留得下成团的残点；跨印边的真字墨足（02 册 p2 实测
    残点格 0.27–0.45，真字 ≥0.58）。不认墨宽（残点格横向散满一列）。没有印或列图映射时 False。"""
    import numpy as np
    if mapper is None or not seals or not items:
        return False
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = [int((g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold).sum()) for it in items]
    mi = float(np.median(ink))
    for k in {0, len(items) - 1}:
        it = items[k]
        x, y = mapper.to_page_tr((it.x0 + it.x1) / 2.0, (it.y0 + it.y1) / 2.0)
        for s in seals:
            x0, y0, x1, y1 = s[:4]
            if x0 <= x <= x1 and y0 <= y <= y1 and min(y - y0, y1 - y) < rim * (y1 - y0) \
                    and ink[k] < min_ink * mi:
                return True
    return False


def _trim_low_ink(items, img, n_drop: int, ink_threshold: int = 128, max_ratio: float = 0.5):
    """去掉墨最少的 `n_drop` 格，且这几格的墨都不到全列格墨中位的 `max_ratio`；墨足的格不够数 → None（不动）。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = [int((g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold).sum()) for it in items]
    mi = float(np.median(ink))
    order = sorted(range(len(items)), key=lambda i: ink[i])[:n_drop]
    if mi <= 0 or any(ink[i] >= max_ratio * mi for i in order):
        return None
    drop = set(order)
    return [it for i, it in enumerate(items) if i not in drop]


def _ref_count(line: str | None) -> int:
    """整理本一列的字数（只认整列普通字：去空白、不带标记的行）；认不出 → -1（不会与格数相等）。"""
    import re
    if not line or "<" in line:
        return -1
    return len(re.sub(r"[\s　]", "", line))


def _despeckled_ok(items, img, ink_threshold: int = 128) -> bool:
    """去印点列切出的每格都像字：墨不少于全列格墨中位的 0.3，或墨横跨不窄于全列中位的 0.6（「一」墨少但宽）。
    只框到印泥残点、印边残段的格两样都不够。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink, wid = [], []
    for it in items:
        m = g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold
        xs = np.nonzero(m.any(axis=0))[0]
        ink.append(int(m.sum()))
        wid.append(int(xs[-1] - xs[0] + 1) if len(xs) else 0)
    if not ink:
        return False
    mi, mw = float(np.median(ink)), float(np.median(wid))
    return mi > 0 and all(a >= 0.3 * mi or w >= 0.6 * mw for a, w in zip(ink, wid))


def _despeckle(img, k: int, ink_threshold: int = 128, near: float = 0.15,
               mapper=None, seals=None):
    """去印泥斑点（`roster_seal_despeckle`）：墨做 k×k 开运算；开剩的块里，面积 ≥10k² 的算字的主干，
    离主干不到 `near`（缺省 0.15）列宽的块（字的零碎笔画）一并留，其余（印泥残点、印边残段）丢；再膨胀 k+2 回到笔画边，
    盖住的墨照原图留，其余抹白（史記 07 册 p2 列图宽约 200 px，k＝6 字形完好、印泥与印边只剩极少细点）。
    传了 `mapper` 与 `seals` 时只抹落在印框内的行，印外的干净纸面（如史記 p2 下半列的「遷／撰／駰／隱」）原样保留，
    避免细笔画或离主干远的偏旁被误抹。"""
    import cv2
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = (g < ink_threshold).astype(np.uint8)
    o = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(o, connectivity=8)
    seed = np.isin(lab, [i for i in range(1, n) if st[i, 4] >= 10 * k * k]).astype(np.uint8)
    r = max(1, int(round(near * g.shape[1])))
    close = cv2.dilate(seed, np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0
    hit = set(np.unique(lab[close & (o > 0)]).tolist()) - {0}
    body = np.isin(lab, sorted(hit)).astype(np.uint8)
    keep = (cv2.dilate(body, np.ones((k + 2, k + 2), np.uint8)) > 0) & (ink > 0)
    out = img.copy()
    if mapper is not None and seals:
        w_max = float(max(0, g.shape[1] - 1))
        in_seal = np.fromiter(
            (
                any(min(x0, x1) < s[2] and s[0] < max(x0, x1) and s[1] <= (y0 + y1) / 2.0 <= s[3]
                    for s in seals)
                for y in range(g.shape[0])
                for x0, y0 in (mapper.to_page_tr(0.0, float(y)),)
                for x1, y1 in (mapper.to_page_tr(w_max, float(y)),)
            ),
            dtype=bool,
            count=g.shape[0],
        )
        out[(~keep) & in_seal[:, None]] = 255
    else:
        out[~keep] = 255
    return out


def _clear_seal_top_residue(img, mapper, seals, ink_threshold: int = 128, rim: float = 0.08,
                            gap_w: float = 0.3, narrow_w: float = 0.25, narrow_frac: float = 0.85):
    """去印点后列内残留的印边残块抹白（`roster_seal_despeckle` 的列）。列图墨按行分段（空白 ≥ 8 行算断），
    只对落在某方印框内的段生效：
    1. 竖直印边残条（厚印框在 k×k 开运算后仍成条留下，如史記 20/30/35/38 册 p2 c1 `書` 下）：
       `narrow_frac` 以上墨挤在 `narrow_w`×列宽竖带里且高 > 0.9×列宽，或 ≥0.90 墨在竖带里、
       横跨 < `narrow_w`×列宽、高 ≥ 0.4×列宽 且 高 ≥ 1.5×横跨（不误伤 10–39 px 的小孤点或正文字）；
    2. 列顶印上边残块（循环清，避免拆成两截只清第一截，如史記 38 册 p2 c7 `西` 上角残与 35 册 p2 c4）：
       段上端离印上边 < `rim`×印高，且满足其一：高 ≤ 列宽且与下一段隔 ≥ `gap_w`×列宽空白
       （印上边框的印泥块，02 册 p2 c4–c6、04 册 p2 c4），或 `narrow_frac` 以上墨挤在
       `narrow_w`×列宽的一条竖带里（贴列边的界行残线，10 册 p2 c6），或高 ≤ 列宽、
       横向重心偏离整列重心 ≥ 0.20×列宽且竖带占比 ≥ 0.75（偏一侧的印角残块）。
    3. 列尾孤立小残点（清掉竖直印边残条后留下的细碎印边残段，如史記 20/30/38 册 p2）：
       至少 2 段时，末段高与横跨均 ≤ 0.15×列宽、竖带占比 ≥ 0.90、与上一段隔 ≥ 12 行且墨量 < 剩余墨的 5%。
    题列首字（「欽」「史」）居中、贴着下一字、墨宽，不动。"""
    import numpy as np
    if mapper is None or not seals:
        return img
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = g < ink_threshold
    h, w = ink.shape
    rows = np.flatnonzero(ink.sum(axis=1) >= 2)
    if not len(rows):
        return img
    cut = np.flatnonzero(np.diff(rows) > 8)
    starts = [int(x) for x in np.r_[rows[0], rows[cut + 1]]]
    ends = [int(x) for x in np.r_[rows[cut], rows[-1]] + 1]
    k = max(1, int(narrow_w * w))

    def _stats(y0: int, y1: int) -> tuple[float, int, float, float]:
        cs = ink[y0:y1].sum(axis=0).astype(float)
        tot = float(cs.sum())
        xs = np.nonzero(cs > 0)[0]
        xspan = int(xs[-1] - xs[0] + 1) if len(xs) else 0
        cx = float((np.arange(w) * cs).sum() / max(1.0, tot))
        win = min(k, len(cs))
        strip = float(np.convolve(cs, np.ones(win), "valid").max()) / max(1.0, tot) if tot > 0 else 0.0
        return tot, xspan, cx, strip

    def _in_seal(y0: int, y1: int) -> bool:
        px, py = mapper.to_page_tr(w / 2.0, (y0 + y1) / 2.0)
        return any(s[0] <= px <= s[2] and s[1] <= py <= s[3] for s in seals)

    def _in_top_rim(y0: int) -> bool:
        px, py = mapper.to_page_tr(w / 2.0, float(y0))
        return any(s[0] <= px <= s[2] and abs(py - s[1]) < rim * (s[3] - s[1]) for s in seals)

    out = img
    changed = False

    def _erase(y0: int, y1: int) -> None:
        nonlocal out, changed
        if not changed:
            out = img.copy()
            changed = True
        out[y0:y1] = 255

    # 1. 印框内的竖直印边残条（至少留一段，不把整列清光）
    vbars = []
    for i, (y0, y1) in enumerate(zip(starts, ends)):
        tot, xspan, _cx, strip = _stats(y0, y1)
        bh = y1 - y0
        if _in_seal(y0, y1) and (
            (strip >= narrow_frac and bh > 0.9 * w)
            or (strip >= 0.90 and xspan < narrow_w * w and bh >= 0.4 * w and bh >= 1.5 * xspan)
        ):
            vbars.append(i)
    if vbars and len(vbars) < len(starts):
        drop = set(vbars)
        for i in vbars:
            _erase(starts[i], ends[i])
        starts = [starts[i] for i in range(len(starts)) if i not in drop]
        ends = [ends[i] for i in range(len(ends)) if i not in drop]

    # 2. 列顶印上边残块（基于清掉竖条后的剩余墨重心）
    rem_col = np.zeros(w, dtype=float)
    for y0, y1 in zip(starts, ends):
        rem_col += ink[y0:y1].sum(axis=0)
    cx_all = float((np.arange(w) * rem_col).sum() / max(1.0, float(rem_col.sum())))
    while len(starts) > 1:
        y0, y1 = starts[0], ends[0]
        if not _in_top_rim(y0):
            break
        _tot, _xspan, cx, strip = _stats(y0, y1)
        gap = float(starts[1] - y1)
        if not ((y1 - y0 <= w and gap >= gap_w * w)
                or strip >= narrow_frac
                or (y1 - y0 <= w and abs(cx - cx_all) >= 0.20 * w and strip >= 0.75)):
            break
        _erase(y0, y1)
        starts.pop(0)
        ends.pop(0)

    # 3. 列尾孤立小残点（印框内、与上一段隔开、极窄极少墨）
    tot_left = max(1.0, float((out < ink_threshold).sum()) if changed else float(ink.sum()))
    while len(starts) >= 2:
        y0, y1 = starts[-1], ends[-1]
        if not _in_seal(y0, y1):
            break
        tot, xspan, _cx, strip = _stats(y0, y1)
        gap_prev = float(y0 - ends[-2])
        if y1 - y0 <= 0.15 * w and xspan <= 0.15 * w and strip >= 0.90 and gap_prev >= 12 and tot < 0.05 * tot_left:
            _erase(y0, y1)
            starts.pop()
            ends.pop()
            tot_left = max(1.0, tot_left - tot)
        else:
            break

    return out


def _in_seal(seals, mapper, img=None, ink_threshold: int = 128, stain_ink: bool = False):
    """格（列图坐标）落在某方印里的判定函数（量法见 SEAL_OVERLAP／SEAL_STROKE）；没有印或列图映射时为 None。
    `img` 是这一列的列图（界行、版框已清掉），量小印笔画时取格里的墨点映回原图去对掩码；不给就只按框量。
    `stain_ink`：大印（无掩码）框重叠不到 SEAL_OVERLAP 时再按墨量——格里 ≥ SEAL_STROKE 的墨（按连通块）落在印框里也算。
    只给表说整列空的列记空用，丢字、挑格网、有字的列不开。"""
    import numpy as np
    if not seals or mapper is None:
        return None
    g = None if img is None else (img if img.ndim == 2 else img.mean(axis=2))

    def on_strokes(c, mask) -> bool:
        """格里的墨按连通块算：块里有墨点映回原图落在笔画覆盖区上，整块都算印（每次钤盖跟模板对不严，
        印边的一笔常只有一半压在覆盖区里，vol06 p149 c7）。`mask` 是元组 (x0, y0, x1, y1) 时按印框量（大印 stain_ink）。"""
        import cv2
        a = int(c.y0)
        ink = (g[a:int(c.y1)] < ink_threshold).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        total = int(st[1:, 4].sum()) if n > 1 else 0
        if total == 0:
            return False
        box = mask if isinstance(mask, tuple) else None
        if box is None:
            H, W = mask.shape
        seal = 0
        for i in range(1, n):
            ys, xs = np.nonzero(lab == i)
            k = max(1, len(ys) // 50)               # 每块最多量 50 个墨点
            for x, y in zip(xs[::k], ys[::k]):
                if box is not None:
                    X, Y = mapper.to_page_tr(float(x), float(y) + a)
                    if box[0] <= X <= box[2] and box[1] <= Y <= box[3]:
                        seal += int(st[i, 4])
                        break
                    continue
                X, Y = mapper.to_page_tl(float(x), float(y) + a)
                if 0 <= int(Y) < H and 0 <= int(X) < W and mask[int(Y), int(X)] > 0:
                    seal += int(st[i, 4])
                    break
        return seal >= SEAL_STROKE * total

    def f(c) -> bool:
        q = mapper.quad_tr(c.x0, c.y0, c.x1, c.y1)
        xs, ys = [x for x, _ in q], [y for _, y in q]
        gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
        area = (gx1 - gx0) * (gy1 - gy0)
        if area <= 0:
            return False
        for bx0, by0, bx1, by1, mask in seals:
            ix = max(0.0, min(gx1, bx1) - max(gx0, bx0))
            iy = max(0.0, min(gy1, by1) - max(gy0, by0))
            if ix * iy <= 0:
                continue
            if mask is None or g is None:
                if ix * iy / area >= SEAL_OVERLAP:
                    return True
                if stain_ink and mask is None and g is not None and on_strokes(c, (bx0, by0, bx1, by1)):
                    return True
            elif on_strokes(c, mask):
                return True
        return False
    return f



def _seal_rows(seals, mapper, content_x, h: int) -> tuple[int, int] | None:
    """大印（无笔画掩码的印）在这一列列图里压着的行段 [y0, y1)；不压着就是 None。"""
    if mapper is None or not seals:
        return None
    cx = (float(content_x[0]) + float(content_x[1])) / 2.0
    ys = []
    for y in range(0, h, 4):
        x, yy = mapper.to_page_tr(cx, float(y))
        if any(m is None and bx0 <= x <= bx1 and by0 <= yy <= by1 for bx0, by0, bx1, by1, m in seals):
            ys.append(y)
    return (ys[0], min(h, ys[-1] + 4)) if ys else None


def _under_stain(seals, mapper, content_x, border_top: float, period: float) -> bool:
    """这一列的首格（版框顶下一格）一半以上压在大印（`seals` 里没有笔画掩码的那种）下。"""
    q = mapper.quad_tr(float(content_x[0]), float(border_top), float(content_x[1]), float(border_top) + period)
    xs, ys = [x for x, _ in q], [y for _, y in q]
    gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
    area = (gx1 - gx0) * (gy1 - gy0)
    for bx0, by0, bx1, by1, mask in seals:
        if mask is None and area > 0:
            ix = max(0.0, min(gx1, bx1) - max(gx0, bx0))
            iy = max(0.0, min(gy1, by1) - max(gy0, by0))
            if ix * iy / area >= SEAL_OVERLAP:
                return True
    return False



def _sealed_title_trial(pc: PageCells, sealed: set[int], refs: dict) -> set[int]:
    """压印的题名列里该试去印点重切的：有整理本行（单一纯文本、字数已知），且格网切出的非空白格数≠字数。"""
    import re

    def n_ref(c: int) -> int:
        line = refs.get(c)
        return -1 if not line or "<" in line else len(re.sub(r"[\s\u3000]", "", line))
    return {cc.col for cc in pc.columns if cc.col in sealed and n_ref(cc.col) > 0
            and sum(1 for x in cc.cells if x.kind != "blank") != n_ref(cc.col)}

