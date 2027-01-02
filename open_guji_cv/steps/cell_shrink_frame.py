# -*- coding: utf-8 -*-
"""`cell_shrink` 框线／界行／内框／骑线／列端重裁与整列找框辅助函数（自 `cell_shrink.py` 拆出，纯搬家，零行为变化）。"""

from __future__ import annotations

import dataclasses

import numpy as np

from ..core.spec import cell_key, column_key
from ..core.step import RunContext
from ..products.kinds.cells import ColumnCells, PageCells
from ..products.kinds.columns import PageWindows
from ._colview import merged_windows
from ._warpmap import ColumnMapper
from ..seg.end_rule import EndRuleTrimParams
from ..seg.frame_detect import FrameDetectParams, detect_column, erase_patch, wide_gray_column
from ..seg.frame_strip import frame_strip
from ..seg.ring_read import read_ring
from .cell_shrink_params import CellShrinkParams, SideRuleTrimParams


def rule_cols_extend(lab: np.ndarray, st: np.ndarray, l: int, cx0: int, cx1: int, y0: int, y1: int, need: float) -> bool:
    """墨块 `l` 在像素列 [cx0, cx1) 上从框上沿往上、或从框下沿往下**连续**伸出 ≥ `need` 行：真是穿出框的那条线，
    不是贴线字笔画的列（汉书 2:159:7 列首「以」左竖碰界行、下面又连着下一字，整块连成长墨块，
    框里占高够的列其实是字的竖：它在框边外一行都没有；cv2/side-rule-trim 12-03）。"""
    _, y, _, h, _ = st[l]
    band = (lab[y:y + h, cx0:cx1] == l).any(1)          # 行 y..y+h-1
    up = 0
    r = y0 - 1 - y
    while 0 <= r < h and band[r]:
        up, r = up + 1, r - 1
    down = 0
    r = y1 - y
    while 0 <= r < h and band[r]:
        down, r = down + 1, r + 1
    return max(up, down) >= need


def _is_frame_bar_in_box(mask: np.ndarray, bh: int, bw: int) -> bool:
    """块在框**内**的部分是不是版框横条咬进来的几行：框内只占贴着上沿或下沿的连续几行（跨度 ≤ 0.3 框高）。
    只看框内形状——横条常与旁边竖线连成一大块（外接框又宽又高）、页有倾斜时框内只咬到一小段，都不影响；
    邻字的长撇捺在框里贯穿大半框高，不贴沿成带（脉经 1:47:4:head:1、全上古 010 p170:10:3）。"""
    rows = np.nonzero(mask.any(1))[0]
    if rows.size == 0:
        return False
    r0, r1 = int(rows[0]), int(rows[-1])
    return (r0 == 0 or r1 == bh - 1) and (r1 - r0 + 1) <= 0.3 * bh


def side_rule_trim_box(ink: np.ndarray, lab: np.ndarray, st: np.ndarray, box: tuple[int, int, int, int],
                       p: SideRuleTrimParams) -> tuple[int, int] | None:
    """字框左右边带进的界行／版框竖线：收到线的内沿再贴墨。

    `ink` 页图二值墨、`lab`/`st` 其 8 连通标号与统计；`box`＝原图左上坐标 (x0, y0, x1, y1)，右开。
    → 新的 (x0, x1)（原图左上坐标，右开），不改或不该改时 None。上下不动。
    判据：框内的墨块若伸出框上／下 ≥ `ext_min`×框高、平均线宽 ≤ `mean_w`（长线），且它占框高 ≥ `col_min` 的像素列整段落在左／右外缘 `zone` 里、
    宽不超 `max_w`，就把框的这一侧收到线内沿＋`inset`，再按剩下的墨（面积 ≥ `speck`×页宽²）贴墨。
    收完框外多出的非长线墨 > `keep_lost`×页宽² 不收（线是字的笔画连出去的那种）。像素量都按页宽（半页宽）比例换算。"""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if bw < 8 or bh < 8:
        return None
    W = ink.shape[1]
    max_w, mean_w = p.max_w * W, p.mean_w * W
    inset = max(1, int(round(p.inset * W)))
    keep_lost, speck = p.keep_lost * W * W, p.speck * W * W
    sub = lab[y0:y1, x0:x1]
    z = int(p.zone * bw)
    nx0, nx1 = x0, x1
    long_ids = []
    rule_x: list = []                                    # 认出的长线在原图上的 x 区间（lost_bar 断段判据用）
    for l in np.unique(sub):
        if l == 0:
            continue
        _, y, _, h, a = st[l]
        if max(y0 - y, y + h - y1, 0) < p.ext_min * bh or a / max(1, h) > mean_w:
            continue
        if p.max_comp_w > 0 and st[l][2] > p.max_comp_w * W:
            continue                                     # 连着邻字的偏旁，不是线
        long_ids.append(l)
        colf = (sub == l).sum(0) / bh
        cols = np.nonzero(colf >= p.col_min)[0]
        if cols.size == 0:
            continue
        c0, c1 = int(cols[0]), int(cols[-1]) + 1
        if c1 - c0 > max_w or not rule_cols_extend(lab, st, l, x0 + c0, x0 + c1, y0, y1, p.ext_min * bh):
            continue
        rule_x.append((x0 + c0, x0 + c1))
        if c1 <= z:
            nx0 = max(nx0, x0 + c1 + inset)
        elif c0 >= bw - z:
            nx1 = min(nx1, x0 + c0 - inset)
    if (nx0, nx1) == (x0, x1) or nx1 - nx0 < 8:
        return None
    import cv2
    m = ink[y0:y1, nx0:nx1].astype(np.uint8)
    wide_ids: list = []
    if p.lost_bar > 0:                                   # 宽横条（版框上下横条）咬进框沿的几行：不撑框、不算丢墨
        wide_ids = [int(l) for l in np.unique(sub) if l and st[l][2] >= p.lost_bar * bw and _is_frame_bar_in_box(sub == l, bh, bw)]
        if wide_ids:
            m = (m.astype(bool) & ~np.isin(lab[y0:y1, nx0:nx1], wide_ids)).astype(np.uint8)
    n, _, cst, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = [cst[i] for i in range(1, n) if cst[i, 4] >= speck]
    if not keep:
        return None
    gx0 = nx0 + int(min(k[0] for k in keep))
    gx1 = nx0 + int(max(k[0] + k[2] for k in keep))
    if (gx0, gx1) == (x0, x1):
        return None
    # 保护：框外多出来的非长线墨
    lost = sub.copy()
    lost[:, gx0 - x0:gx1 - x0] = 0
    skip_ids = list(long_ids) + wide_ids
    if p.lost_bar > 0 and rule_x:
        # 同一条界行上端／中段断开的细竖段（没伸出框、不算长线）：x 与已认出的长线重叠（±1px）、细（宽≤max_w、平均线宽≤mean_w）、
        # 高≥2 倍宽——贴着线的真笔画会连在线上成一块，不会与线 x 重叠成独立细段（脉经 1:47:4:head:1 的 id121，MJ 12-21）
        for l in np.unique(lost):
            if not l or int(l) in skip_ids:
                continue
            fx, _, fw, fh, fa = st[l]
            if fw <= max_w and fa / max(1, fh) <= mean_w and fh >= 2 * fw and any(fx < rx1 + 1 and fx + fw > rx0 - 1 for rx0, rx1 in rule_x):
                skip_ids.append(int(l))
    lost_px = int(((lost > 0) & ~np.isin(lost, skip_ids)).sum())
    if lost_px > keep_lost:
        return None
    return gx0, gx1


def _trim_side_rules(ctx: RunContext, page: int, cols: list, p: SideRuleTrimParams) -> None:
    """`side_rule_trim`：逐个字格去掉左右边带进的界行／版框竖线（就地改 `CharRec.bbox_page`／宽）。字块不动。

    `bbox_page` 右上原点：原图左上 x ＝ W−1−x，框在原图上是 [W−1−x1, W−1−x0] 闭区间。骑线字不收。"""
    import cv2
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    ink = gray < INNER_INK_THRESHOLD
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    for c in cols:
        for r in c.chars:
            if r.cell_type != "char" or not r.bbox_page or any(f.startswith(STRADDLE_FLAG) for f in r.flags):
                continue
            x0, y0, x1, y1 = r.bbox_page
            lx0, lx1 = max(0, int(W - 1 - x1)), min(W, int(W - 1 - x0) + 1)
            ya, yb = max(0, int(y0)), min(H, int(y1) + 1)
            got = side_rule_trim_box(ink, lab, st, (lx0, ya, lx1, yb), p)
            if got is None:
                continue
            gx0, gx1 = got
            dl, dr = gx0 - lx0, lx1 - gx1                     # 原图左边收 dl ＝ 右上坐标 x1 减 dl
            nb = (x0 + dr, y0, x1 - dl, y1)
            r.bbox_page = tuple(round(float(v), 2) for v in nb)
            r.width = max(1.0, float(r.width) - dl - dr)
            if SIDE_RULE_FLAG not in r.flags:
                r.flags = list(r.flags) + [SIDE_RULE_FLAG]


#: `side_rule_trim` 收过的格打的旗。
SIDE_RULE_FLAG = "side_rule_trim"
def _trim_end_rule(ctx: RunContext, page: int, cols: list, p: EndRuleTrimParams) -> None:
    """`end_rule_trim`：每列首格（最小格号，夹注 a/b 都算）收上边、尾格（最大格号）收下边，剥掉框里的版框横线行
    （`seg.end_rule.end_rule_trim_box`）。就地改 `CharRec.bbox_page`／高；字块不动。印章压着的格、骑线字不收。"""
    from ..seg.end_rule import INK, end_rule_trim_box, tl_box
    gray = None
    for c in cols:
        chs = [r for r in c.chars if r.cell_type == "char" and r.bbox_page]
        if not chs:
            continue
        if gray is None:
            gray = ctx.raw_page(page)
            if gray.ndim == 3:
                gray = np.asarray(gray.mean(axis=2), dtype=gray.dtype)
            ink = (gray < INK).astype(np.uint8)
            W = ink.shape[1]
            ws = sorted(r.bbox_page[2] - r.bbox_page[0] for cc in cols for r in cc.chars
                        if r.cell_type == "char" and r.bbox_page and not r.sub)
            ref_w = ws[len(ws) // 2] if ws else None
        tl = [tl_box(r.bbox_page, W) for r in chs]
        col_x = (min(t[0] for t in tl), max(t[2] for t in tl))
        smin, smax = min(r.slot for r in chs), max(r.slot for r in chs)
        for r in chs:
            if "seal_region" in r.flags or any(f.startswith(STRADDLE_FLAG) or f.startswith(STRADDLE_INTO_FLAG) for f in r.flags):
                continue
            for end in (("head",) if r.slot == smin else ()) + (("tail",) if r.slot == smax else ()):
                ny, _ = end_rule_trim_box(ink, r.bbox_page, end, col_x, ref_w, p)
                if ny is None:
                    continue
                x0, y0, x1, y1 = r.bbox_page
                d = (ny - round(y0)) if end == "head" else (round(y1) - ny)
                if d <= 0:
                    continue
                # 紧框原先贴着框线收（线比字宽，左右边被线撑开）：线剥掉后左右边也收回到余下的字墨，只收不放
                lx0, ya, lx1, yb = tl_box(r.bbox_page, W)
                ya, yb, iy = max(0, ya), min(ink.shape[0], yb), int(round(ny))
                keep = ink[iy:yb, lx0:lx1] if end == "head" else ink[ya:iy, lx0:lx1]
                cut = ink[ya:iy, lx0:lx1] if end == "head" else ink[iy:yb, lx0:lx1]
                dl = dr = 0
                kc = np.nonzero(keep.any(axis=0))[0]
                cc = np.nonzero(cut.any(axis=0))[0]
                if kc.size and cc.size:
                    if cc[0] < kc[0]:                       # 这边原是线撑着的：收到余下字墨
                        dl = int(kc[0])
                    if cc[-1] > kc[-1]:
                        dr = int(keep.shape[1] - 1 - kc[-1])
                # 原图左收 dl ＝ 右上坐标 x1 减 dl
                x0n, x1n = x0 + dr, x1 - dl
                r.bbox_page = ((round(float(x0n), 2), round(float(ny), 2), round(float(x1n), 2), y1) if end == "head"
                               else (round(float(x0n), 2), y0, round(float(x1n), 2), round(float(ny), 2)))
                r.height = max(1.0, float(r.height) - d)
                r.width = max(1.0, float(r.width) - dl - dr)


#: 骑线字（row_segment `straddle_merge` 打的格旗）：`straddle:<左列>:<左格>` 记在右列（先读的那列）那一格上，
#: `straddle_into:<右列>:<右格>` 记在左列被并掉的那一格上。
STRADDLE_FLAG, STRADDLE_INTO_FLAG = "straddle:", "straddle_into:"


def _straddle_partner(cell) -> tuple[int, int] | None:
    for f in cell.flags or []:
        if f.startswith(STRADDLE_FLAG):
            c_, s_ = f[len(STRADDLE_FLAG):].split(":")
            return int(c_), int(s_)
    return None


def straddle_patch(ctx: RunContext, page: int, cells: PageCells, col: int, slot: int, padding_ratio: float):
    """骑线字的整字字块：右列 (col, slot) 与它旗上记的左列格两格合起来，在原图上取墨裁。→ (字块, bbox_tr) 或 None。

    两格外接框内的连通块，质心落在框里、又不是长线（高 >1.5 格高或宽 >1.5 列宽：界行、框线）的留下，其余抹白；
    按留下的墨收紧框、外扩 `padding_ratio`×格高。坐标：`bbox_tr` 右上原点（同 `CharRec.bbox_page`）。"""
    import cv2
    cc = cells.column(col)
    cell = next((c for c in (cc.cells if cc else []) if c.slot == slot and not c.sub), None)
    part = _straddle_partner(cell) if cell is not None else None
    if part is None:
        return None
    oc = cells.column(part[0])
    other = next((c for c in (oc.cells if oc else []) if c.slot == part[1] and not c.sub), None)
    if other is None or not cell.quad_page or not other.quad_page:
        return None
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    pts = [*cell.quad_page, *other.quad_page]
    bx0, bx1 = W - 1 - max(q[0] for q in pts), W - 1 - min(q[0] for q in pts)
    by0, by1 = min(q[1] for q in pts), max(q[1] for q in pts)
    per = float(cc.period or cells.period or (by1 - by0))
    rw = float(cells.ref_w or (bx1 - bx0) / 2)
    m = int(round(per * 0.5))
    X0, Y0 = max(0, int(bx0) - m), max(0, int(by0) - m)
    X1, Y1 = min(W, int(bx1) + m + 1), min(H, int(by1) + m + 1)
    ink = (gray[Y0:Y1, X0:X1] < INNER_INK_THRESHOLD).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = np.zeros(n, bool)
    part_ids = []
    ix0, iy0, ix1, iy1 = int(bx0) - X0, int(by0) - Y0, int(bx1) - X0 + 1, int(by1) - Y0 + 1
    for i in range(1, n):
        cx, cy = cen[i][0] + X0, cen[i][1] + Y0
        if st[i, 2] > 1.5 * rw:
            continue
        if bx0 <= cx <= bx1 and by0 <= cy <= by1 and st[i, 3] <= 1.5 * per:
            keep[i] = True
        elif st[i, 3] <= 2.5 * per:
            part_ids.append(i)
    mask = keep[lab]
    if part_ids:
        # 跨格粘连的墨（朱楓林集 37 页「裔」「孫」连成一块）：本格框里占 ≥30% 的那块，只取框内那截
        inner = np.zeros_like(mask)
        inner[max(0, iy0):iy1, max(0, ix0):ix1] = True
        for i in part_ids:
            m_i = lab == i
            got = m_i & inner
            if got.sum() >= 0.3 * st[i, 4]:
                mask |= got
    if not mask.any():
        return None
    ys, xs = np.nonzero(mask)
    pad = int(round(per * padding_ratio))
    tx0, tx1 = max(0, int(xs.min()) - pad), min(X1 - X0, int(xs.max()) + pad + 1)
    ty0, ty1 = max(0, int(ys.min()) - pad), min(Y1 - Y0, int(ys.max()) + pad + 1)
    patch = gray[Y0:Y1, X0:X1].copy()
    patch[~mask] = 255
    patch = np.ascontiguousarray(patch[ty0:ty1, tx0:tx1])
    lx0, lx1, ly0, ly1 = X0 + tx0, X0 + tx1 - 1, Y0 + ty0, Y0 + ty1 - 1
    return patch, (float(W - 1 - lx1), float(ly0), float(W - 1 - lx0), float(ly1))


def _open_segments(pairs: list) -> dict:
    """`detect_column` 补找开口片用：把本列夹注格按 a／b 行（a＝右行＝半行 1，b＝左行＝半行 0）分行段（被字头大字隔开的各段各算一段），
    给每段首格顶、尾格底和段内格间界 y（列图坐标）。"""
    out: dict = {0: [], 1: []}
    for sub, half in (("a", 1), ("b", 0)):
        cs = sorted((i.bbox for i, _ in pairs if getattr(i, "sub", None) == sub), key=lambda b: b[1])
        if len(cs) < 1:
            continue
        hs = sorted(b[3] - b[1] for b in cs)
        h = max(8.0, hs[len(hs) // 2])
        seg = [cs[0]]
        for b in cs[1:]:
            if b[1] - seg[-1][3] > 0.8 * h:
                out[half].append(_seg_of(seg, h))
                seg = [b]
            else:
                seg.append(b)
        out[half].append(_seg_of(seg, h))
    return out


def _seg_of(seg: list, h: float) -> dict:
    return {"y0": float(seg[0][1]) - 0.1 * h, "y1": float(seg[-1][3]) + 0.1 * h, "c0": float(seg[0][1]), "c1": float(seg[-1][3]), "h": float(h),
            "cuts": [(seg[j][3] + seg[j + 1][1]) / 2.0 for j in range(len(seg) - 1)]}


def _reading_lines(out: list) -> list[tuple[int, int, str, list]]:
    """一页逐列字格按阅读序排成「行」：每列先右行 a 后左行 b；列内被大字格（无 a／b、不在书名框里）隔开的各段各自一对。
    返回 [(列号, 段号, 'a'|'b', [CharRec…按格位序])]。框里的阔格（无 a／b 但在书名框内，如 禮春官 的「禮」）算后面那段 a 行的头。"""
    lines: list[tuple[int, int, str, list]] = []
    for cc in out:
        if not cc.ok:
            continue
        recs = sorted(cc.chars, key=lambda r: (r.slot, r.sub or ""))
        seg, cur = 0, {"a": [], "b": []}
        segs: list[tuple[int, dict]] = []
        for r in recs:
            if not r.sub:
                f = r.in_frame
                if f and f.get("kind") == "shuming":
                    cur["a"].append(r)
                    continue
                segs.append((seg, cur))
                seg, cur = seg + 1, {"a": [], "b": []}
            else:
                cur["a" if r.sub == "a" else "b"].append(r)
        segs.append((seg, cur))
        for sg, d in segs:
            if d["a"]:
                lines.append((cc.col, sg, "a", d["a"]))
            if d["b"]:
                lines.append((cc.col, sg, "b", d["b"]))
    return lines


def link_frames(out: list) -> None:
    """跨小行续框的页级链接（`frame_detect.seam_open`，CV2 2026-12-21）：殿本康熙字典的书名框跨一行时（a 行尾接同列 b 行头，b 行尾接下一列 a 行头）
    被拆在两行里，每行各认成一个框（`group` 按列编、互不相识）。这里按阅读序把「下口开着」的行尾片和紧接着的「上口开着」的下一行行首片接起来：
    给书名框每个片补 `fid`（本页第几个框，续框的各片同号）、`part`（本框第几片，0 起）、`parts`（本框共几片）；只有一头、另一头没找到的片补 `cont`（'next'／'prev'，
    框口开着但没接上，下游可挂待审）。`pos`／`n`／`group` 仍是片内的，不动。"""
    lines = _reading_lines(out)
    pieces: list[list] = []                # 按阅读序的片：[该片各格 CharRec]
    for li, (_c, _s, _sub, recs) in enumerate(lines):
        cur: list = []
        for r in recs:
            f = r.in_frame
            if f and f.get("kind") == "shuming":
                if cur and cur[-1].in_frame.get("group") == f.get("group") and cur[-1].in_frame is not None:
                    cur.append(r)
                    continue
                if cur:
                    pieces.append(cur)
                cur = [r]
            else:
                if cur:
                    pieces.append(cur)
                cur = []
        if cur:
            pieces.append(cur)
    if not pieces:
        return
    # 每个片所在的行号 → 行首片、行尾片
    line_of: dict[int, int] = {}
    for li, (_c, _s, _sub, recs) in enumerate(lines):
        for r in recs:
            line_of[id(r)] = li
    first_piece: dict[int, int] = {}
    last_piece: dict[int, int] = {}
    for pi, pc in enumerate(pieces):
        li = line_of[id(pc[0])]
        recs = lines[li][3]
        if pc[0] is recs[0]:
            first_piece[li] = pi
        if pc[-1] is recs[-1]:
            last_piece[li] = pi
    nxt: dict[int, int] = {}
    for li in range(len(lines) - 1):
        a, b = lines[li], lines[li + 1]
        wrap = (a[0] == b[0] and a[1] == b[1] and a[2] == "a" and b[2] == "b") or (a[0] != b[0] and a[2] == "b" and b[2] == "a")
        if not wrap:
            continue
        pi, qi = last_piece.get(li), first_piece.get(li + 1)
        if pi is None or qi is None:
            continue
        if pieces[pi][-1].in_frame.get("bottom_open") and pieces[qi][0].in_frame.get("top_open"):
            nxt[pi] = qi
    has_prev = set(nxt.values())
    fid = 0
    chain_of: dict[int, tuple[int, int]] = {}
    for pi in range(len(pieces)):
        if pi in has_prev:
            continue
        chain = [pi]
        while chain[-1] in nxt:
            chain.append(nxt[chain[-1]])
        for part, pj in enumerate(chain):
            chain_of[pj] = (fid, part, len(chain))
        fid += 1
    for pi, pc in enumerate(pieces):
        # 框口开合只对行首片的上端、行尾片的下端有意义；片在行中间时量出来的开合是巧合，不留
        li0, li1 = line_of[id(pc[0])], line_of[id(pc[-1])]
        if pc[0] is not lines[li0][3][0]:
            pc[0].in_frame.pop("top_open", None)
            for r in pc:
                r.in_frame.pop("top_open", None)
        if pc[-1] is not lines[li1][3][-1]:
            for r in pc:
                r.in_frame.pop("bottom_open", None)
        f_id, part, parts = chain_of[pi]
        for r in pc:
            r.in_frame["fid"] = f_id
            r.in_frame["part"] = part
            r.in_frame["parts"] = parts
        if parts == 1:
            ends = []
            if pc[0].in_frame.get("top_open") and pc[0] is lines[line_of[id(pc[0])]][3][0]:
                ends.append("prev")
            if pc[-1].in_frame.get("bottom_open") and pc[-1] is lines[line_of[id(pc[-1])]][3][-1]:
                ends.append("next")
            if ends:
                for r in pc:
                    r.in_frame["cont"] = ends if len(ends) > 1 else ends[0]
                # 开口片在本页第一行的头（prev）／最后一行的尾（next）：框接着上一页／下一页，页内接不上；由 manager 按相邻页的 pgedge 跨页合框（cv 不读邻页，产物不依赖邻页）
                edge = [e for e in ends if (e == "prev" and li0 == 0) or (e == "next" and li1 == len(lines) - 1)]
                if edge:
                    for r in pc:
                        r.in_frame["pgedge"] = edge if len(edge) > 1 else edge[0]


def _apply_straddle(ctx: RunContext, page: int, cells: PageCells, out: list, padding_ratio: float) -> None:
    """骑线字（Step3 `straddle_merge` 的格旗）：右列那格换成整字字块、外接框；左列那格记空、不出字块（就地改 `out`）。"""
    recs = {(c.col, r.slot): r for c in out for r in c.chars if not r.sub}
    for cc in cells.columns:
        for cell in cc.cells:
            part = _straddle_partner(cell)
            if part is None or cell.sub:
                continue
            r, lr = recs.get((cc.col, cell.slot)), recs.get(part)
            got = straddle_patch(ctx, page, cells, cc.col, cell.slot, padding_ratio)
            if r is None or got is None:          # 左列那格 Step3 记空了，Step4 多半不发记录（lr 为 None），无需再记
                continue
            patch, box = got
            key = r.patch_key or (cell_key(page, cc.col, cell.slot))
            ctx.cache.put(ctx.book.id, "char_patch", key, _upright(ctx, patch))
            r.patch_key, r.cell_type, r.bbox_page = key, "char", tuple(round(v, 2) for v in box)
            r.width, r.height = float(box[2] - box[0]), float(box[3] - box[1])
            r.cand_variants = []
            r.flags = [f for f in r.flags if f != "lost_patch"] + [f"{STRADDLE_FLAG}{part[0]}:{part[1]}"]
            if lr is not None:
                lr.cell_type, lr.patch_key, lr.cand_variants = "empty", None, []
                lr.flags = [f for f in lr.flags if f != "lost_patch"] + [f"{STRADDLE_INTO_FLAG}{cc.col}:{cell.slot}"]


def frame_band_placeholder(cells) -> tuple[list, set[int]]:
    """版框带格（row_segment 记空：kind=blank、旗 frame_line、非夹注半格）换回「占位格」，返回 (新格表, 带格 pos 集合)。原 `CellShrinkParams.blank_frame_keep`（已收成固定开）。

    占位格照 frame_edge_rules 之前那一格的样子：单格→char；夹注列里同一 pos 的左右两半（row_segment 把带格也按 a／b 两半记空）→ 右 jiazhu_a、左 jiazhu_b；
    都带 layout_char（当年表认这一格有字，列端渣格闸不判它空，邻字不被连带判渣）。没有带格时原样返回。"""
    band = {c.pos for c in cells if c.kind == "blank" and "frame_line" in (c.flags or ()) and c.sub is None}
    if not band:
        return list(cells), set()
    out = []
    for pos in sorted({c.pos for c in cells}):
        row = [c for c in cells if c.pos == pos]
        if pos not in band or not all(c.kind == "blank" for c in row):
            out.extend(row)
            continue
        flags = [f for f in (row[0].flags or []) if f != "frame_line"] + ["layout_char"]
        if len(row) == 2:
            right, left = sorted(row, key=lambda c: -c.x0)
            out.append(right.model_copy(update={"kind": "jiazhu_a", "sub": "a", "flags": flags}))
            out.append(left.model_copy(update={"kind": "jiazhu_b", "sub": "b", "flags": flags}))
        else:
            out.extend(c.model_copy(update={"kind": "char", "flags": flags}) for c in row)
    return out, band


def _upright(ctx: RunContext, patch):
    """字块转回正。

    横排书在 `RunContext.raw_page` 入口整页顺时针转了 90°（三模式方案 §三），
    列图与格坐标都在读序空间——**但字块必须是正的**：Step5 之后（库匹配、
    OCR、字形库、人裁审查页）全都假设 `char_patch` 是端正的字。
    方案 §三 的落地表第三行写的就是这件事，2026-09-15 补上。

    没有它的后果不是难看：OCR 把躺着的「曹」读成「量」「聯」「海」，
    字形库存进去的也是躺着的字，跨书永远配不上。
    """
    if patch is None or getattr(patch, "size", 0) == 0:
        return patch
    if getattr(ctx.book, "writing_mode", "vertical-rl") != "horizontal-tb":
        return patch
    return np.rot90(patch, 1).copy()      # 入口转了 -1（顺时针），这里转回来


#: 抬头位（slot < 1）里「矮而满宽」的紧框是版框线，不是字（2026-09-25）。
#: 雙邊版框的外框线落在列窗里，Step3 给它开了一个抬头格，Step4 就把那条线当字框收了进来，
#: 一路送进识别。vol02 全书 29 个抬头位字框里 12 个是这种线（高 12–35px、宽 0.6 列以上），
#: 真抬头字（御/聖/易/厚…）高全在 97px 以上。门槛取 0.4 格高：抬头位出现「一」这类扁字
#: 在这套书里不存在（抬头是给御/聖/皇/天这些字的）。
FRAME_BAR_MAX_H = 0.4
FRAME_BAR_MIN_W = 0.6


FRAME_BAR_TOP = 0.15
"""首格（slot 1）也收框线（2026-09-26，用户定）：上边框线落在列首第一格里（vol02 p58c4、p113c9），
同样是矮而满宽，但首格可能真有扁字，所以多一条——紧框贴着格顶（≤ 这么多格高）。「一」作首字时
居中，不贴顶。四册全书按这三条筛只中 vol02 这 2 格，全是框线。"""


INNER_INK_THRESHOLD = 128
"""拟内框线用的墨阈值（同 extractor.BINARY_THRESHOLD_PATCH）。"""
INNER_CUT_MARGIN = 1
"""内框线朝字那边的边沿再往里多抹这么多行（线心、线厚是整页中位数，单列差一两像素）。"""


def _col_y_for_page_y(mapper: ColumnMapper, x: float, y_guess: float, line) -> float:
    """列图第 x 列上，原图 y 正好落在内框线字侧边沿的那个列图 y（射影近似线性，牛顿三步）。"""
    y = float(y_guess)
    for _ in range(3):
        xt, yp = mapper.to_page_tl(x, y)          # 原图左上原点
        _xt2, yp2 = mapper.to_page_tl(x, y + 1.0)
        dy = yp2 - yp
        if abs(dy) < 1e-6:
            break
        target = float(line.text_edge(xt))
        y += (target - yp) / dy
    return y


INNER_CROSS_RUN = 3
"""inner_frame_keep_cross：线带字侧边沿外（字那边）连着这么多行都是墨，才算笔画压线而来。线本身的毛边在拟合边沿外至多一两行。"""


INNER_CROSS_TALL = 10
"""inner_frame_cross_max_w 开（>0）时，压线列还要往字那边连着这么多行墨（≥ INNER_MAX_THICK＋INNER_CROSS_RUN）才算笔画：
整页拟合的线位落到单列上会偏几行，偏高时线本身就有几行在字侧边沿外，3 行判据在线的断段上也成立，
留下一截与字不相连的线头，字块往下伸到线（史記 06:61:5:21「旅」、07:8:1:21「令」、10:106:4:21「一」，SJ 第 13 轮）。"""


def _cross_cols(ink: np.ndarray, yc: np.ndarray, side: str, max_w_frac: float) -> np.ndarray:
    """keep_cross 要留墨的列：字侧边沿外连 INNER_CROSS_RUN 行墨。`max_w_frac` > 0 时再要连 INNER_CROSS_TALL 行
    （笔画，不是线的毛边），且连成的段不宽于 `max_w_frac` 列宽（竖画、点、钩，不是平躺在线上的字底一横）；≤0 是 #1139 的旧判据。"""
    h, w = ink.shape[:2]
    run = INNER_CROSS_RUN if max_w_frac <= 0 else INNER_CROSS_TALL
    hit = np.zeros(w, dtype=bool)
    for x in range(w):
        if side == "bottom":
            y0 = max(0, int(np.ceil(yc[x])) - INNER_CUT_MARGIN)
            hit[x] = run <= y0 < h and bool(ink[y0 - run:y0, x].all())
        else:
            y1 = min(h, int(np.floor(yc[x])) + INNER_CUT_MARGIN + 1)
            hit[x] = 0 < y1 and y1 + run <= h and bool(ink[y1:y1 + run, x].all())
    if max_w_frac <= 0:
        return hit
    max_w = max(1, int(round(max_w_frac * w)))
    x = 0
    while x < w:
        if not hit[x]:
            x += 1
            continue
        e = x
        while e < w and hit[e]:
            e += 1
        if e - x > max_w:
            hit[x:e] = False
        x = e
    return hit


LINE_EDGE_SPAN = 12
"""inner_frame_cross_stop：压线段两侧各往外看这么多个不压线的像素列量线沿。"""


def _local_line_edge(ink: np.ndarray, yc: np.ndarray, cross: np.ndarray, x0: int, x1: int, side: str) -> int | None:
    """压线段 [x0, x1) 处内框线的字侧沿（side＝bottom 时是线顶行、top 时是线底行）：在段两侧 LINE_EDGE_SPAN 列内
    不压线的像素列上，从拟合线位附近（±INNER_MAX_THICK）找到线的墨，再往字那边走到墨断开；取中位数。量到的不足 3 列返回 None。"""
    from ..seg.frame_line import INNER_MAX_THICK
    h, w = ink.shape[:2]
    edges = []
    for x in list(range(max(0, x0 - LINE_EDGE_SPAN), x0)) + list(range(x1, min(w, x1 + LINE_EDGE_SPAN))):
        if cross[x]:
            continue
        yf = int(round(float(yc[x])))
        hits = [y for y in range(yf - INNER_MAX_THICK, yf + INNER_MAX_THICK + 1) if 0 <= y < h and ink[y, x]]
        if not hits:
            continue
        if side == "bottom":
            y = min(hits)
            while y - 1 >= 0 and ink[y - 1, x] and yf - y < 2 * INNER_MAX_THICK:
                y -= 1
        else:
            y = max(hits)
            while y + 1 < h and ink[y + 1, x] and y - yf < 2 * INNER_MAX_THICK:
                y += 1
        edges.append(y)
    if len(edges) < 3:
        return None
    return int(np.median(edges))


def _snap_rows(ink: np.ndarray, start: np.ndarray, step: int, reach: int) -> int:
    """`cut_inner_frame` 的 inner_frame_snap：从各像素列的抹白起点 `start` 往字那边（`step`＝-1 往上、+1 往下）
    逐行看（沿拟合线的形状）。线本身的像素列 L＝起点往线外 SNAP_LINE_ROWS 行里有墨的列（虚线只有一段段）；
    这一行在 L 上有墨的占 L 的 SNAP_COV 以上、L 自己至少占列宽 SNAP_L_MIN，就算线的残边，连着几行返回几（最多 `reach`）。
    字脚压线只占 L 的一小段，字底一横不在线的虚段之间，挡在外面。"""
    h, w = ink.shape
    xs = np.arange(w)

    def _row(ys):
        ok = (ys >= 0) & (ys < h)
        row = np.zeros(w, bool)
        row[ok] = ink[ys[ok], xs[ok]]
        return row, ok
    line = np.zeros(w, bool)
    for j in range(SNAP_LINE_ROWS):
        line |= _row(start - step * j)[0]
    if line.sum() < SNAP_L_MIN * w:
        return 0
    n = 0
    for k in range(1, reach + 2):
        row, ok = _row(start + step * k)
        if ok.sum() < 0.8 * w or (row & line).sum() < SNAP_COV * line.sum():
            break
        n = k
    # 过了 reach 还没断：是压在线上的一道粗横画（字底一横），不是线的残边，一行不补
    return 0 if n > reach else n


SNAP_COV, SNAP_L_MIN, SNAP_LINE_ROWS = 0.6, 0.3, 3
"""inner_frame_snap：线的像素列 L（起点往线外 SNAP_LINE_ROWS 行有墨的列）至少占列宽 SNAP_L_MIN；残边行在 L 上有墨的占 L 至少 SNAP_COV。"""
SNAP_REACH = 0.035       # inner_frame_snap 最多往字那边多抹这么多格高（殿本 4 行；字底一横 5 行起就整段不补，vol95 p82「盛」）


def _snap_reach(p, period) -> int:
    """inner_frame_snap 开时最多补抹几行（SNAP_REACH 格高，至少 2）；关着 0。"""
    if not getattr(p, "inner_frame_snap", False) or not period:
        return 0
    return max(2, int(np.ceil(SNAP_REACH * float(period))))


def cut_inner_frame(img: np.ndarray, mapper: ColumnMapper, inner: dict, raised: bool = False,
                    keep_cross: bool = False, cross_max_w: float = 0.0, snap: int = 0,
                    cross_stop: bool = False, edges_out: dict | None = None) -> np.ndarray:
    """列图上把内框细线（`inner` 里的整页拟合）连同线外抹白：下框线字侧边沿往下、上框线字侧边沿往上。
    抬头列（`raised`）不动上框：抬头字本来就写在框外。
    `keep_cross`（inner_frame_keep_cross）：穿过线的笔画留着——字侧边沿外连着 INNER_CROSS_RUN 行墨的那一列，
    从抹白起点往线外留到这段墨断开为止（笔画连同它压着的那一截线）；连成的段宽过 `cross_max_w` 列宽的不留（字底一横）。
    `cross_stop`（inner_frame_cross_stop）：压线列改成只留到本处线的字侧沿（`_local_line_edge`），线带里那一截照抹。
    `edges_out`：给了就按边写进抹白起点的中位数（bottom＝抹白第一行，top＝抹白最后一行＋1），供紧框裁外扩用。"""
    h, w = img.shape[:2]
    out = None
    xs = np.array([0.0, (w - 1) / 2.0, w - 1.0])
    for side, line in inner.items():
        if side == "top" and raised:
            continue
        guess = h - 1.0 if side == "bottom" else 0.0
        ys = np.array([_col_y_for_page_y(mapper, float(x), guess, line) for x in xs])
        yc = np.interp(np.arange(w), xs, ys)
        if out is None:
            out = img.copy()
        ink = img < INNER_INK_THRESHOLD
        cross = _cross_cols(ink, yc, side, cross_max_w) if keep_cross else None
        if snap > 0:
            # 整页拟的线到这一列差几行、线又比中位数厚时，抹白起点落在线中间，上半截贴着字脚留下（vol95 p108「前」、p202「著」）：
            # 沿线的形状往字那边再找满宽的残边行，连着的一起抹
            st = (np.ceil(yc).astype(int) - INNER_CUT_MARGIN) if side == "bottom" else \
                (np.floor(yc).astype(int) + INNER_CUT_MARGIN)
            k = _snap_rows(ink, st, -1 if side == "bottom" else 1, snap)
            yc = yc - k if side == "bottom" else yc + k
        stop = {}
        if cross is not None and cross_stop:
            x = 0
            while x < w:
                if not cross[x]:
                    x += 1
                    continue
                e = x
                while e < w and cross[e]:
                    e += 1
                edge = _local_line_edge(ink, yc, cross, x, e, side)
                if edge is not None:
                    for xx in range(x, e):
                        stop[xx] = edge
                x = e
        starts = []
        for x in range(w):
            if side == "bottom":
                y0 = int(np.ceil(yc[x])) - INNER_CUT_MARGIN
                if y0 < h:
                    y0 = max(0, y0)
                    if x in stop:
                        y0 = max(0, stop[x])
                    elif cross is not None and cross[x]:
                        while y0 < h and ink[y0, x]:
                            y0 += 1
                    out[y0:, x] = 255
                    starts.append(y0)
            else:
                y1 = int(np.floor(yc[x])) + INNER_CUT_MARGIN + 1
                if y1 > 0:
                    y1 = min(h, y1)
                    if x in stop:
                        y1 = min(h, stop[x] + 1)
                    elif cross is not None and cross[x]:
                        while y1 > 0 and ink[y1 - 1, x]:
                            y1 -= 1
                    out[:y1, x] = 255
                    starts.append(y1)
        if edges_out is not None and starts:
            edges_out[side] = int(np.median(starts))
    return img if out is None else out


def clip_box_to_inner(bbox: tuple, patch, edges: dict, pad_only: bool = False):
    """inner_frame_cross_stop：紧框外扩（padding）不越过内框线——下框线抹白起点以下、上框线抹白终点以上的部分裁掉，
    字块同步裁掉那几行（那几行在列图上本来就抹白了）。坐标是列图坐标 (x0, y0, x1, y1)。"""
    x0, y0, x1, y1 = bbox
    top, bot = edges.get("top"), edges.get("bottom")
    if pad_only and patch is not None and getattr(patch, "size", 0) > 0:
        # 只裁 padding：不越过字块自己最外一行墨（压线笔画留着的墨不裁）
        rows = np.where((patch < INNER_INK_THRESHOLD).reshape(patch.shape[0], -1).any(axis=1))[0]
        if rows.size:
            ink_top, ink_bot = y0 + int(rows[0]), y0 + int(rows[-1]) + 1
            if top is not None:
                top = min(top, ink_top)
            if bot is not None:
                bot = max(bot, ink_bot)
    cut_top = int(round(top - y0)) if top is not None and y0 < top < y1 else 0
    cut_bot = int(round(y1 - bot)) if bot is not None and y0 < bot < y1 else 0
    if not (cut_top or cut_bot):
        return bbox, patch
    if patch is not None and getattr(patch, "size", 0) > 0:
        hgt = patch.shape[0]
        patch = patch[min(cut_top, hgt - 1):max(min(cut_top, hgt - 1) + 1, hgt - cut_bot)]
    return (x0, y0 + cut_top, x1, y1 - cut_bot), patch


RESTORE_LINE_COV = 0.7
"""restore_trimmed_ends：补回前在拟合线位附近（±INNER_MAX_THICK）找本列的线——行墨占文字带这么多以上的行算线，
补回只从它之下开始。整页拟合的线位落到单列上会差几行（vol95 p170 c8 线比拟合低 5 行），不重找就把线补回来。
字顶横画的行墨占文字带 ≤0.5（「考」「言」）。"""


def restore_trimmed_ends(img: np.ndarray, raw: np.ndarray, wrec, inner: dict, mapper: ColumnMapper) -> np.ndarray:
    """inner_frame_only：Step2 削掉的列首／列尾行（`trim_top`/`trim_bottom`）在文字带里从去噪列图 `column_raw` 补回来。

    整页拟出了内框细线，线和线外随后由 `cut_inner_frame` 抹白；Step2 按单列投影削框，把贴着框的字顶横画
    当成框条整段削掉（e 档「薄高墨 → 低平底」：「考」「言」「素」的顶横后面是几笔细竖）。
    d 档（空白后一条薄线）削的是干净的线，不补：磨损成虚线的线行墨不到 RESTORE_LINE_COV，补回来就是一串框渣（vol18 p24 c8）。
    补的范围从本列的线（`RESTORE_LINE_COV`）之下起。抬头列不补上端（不抹上框）。文字带外照旧白（Step2 抹界行的口径）。"""
    from ..seg.frame_line import INNER_MAX_THICK
    if raw is None or raw.shape != img.shape or not wrec.band:
        return img
    b0, b1 = (int(v) for v in wrec.band)
    if b1 - b0 < 4:
        return img
    raised = bool(wrec.raised or wrec.head_raise_inner_y)
    h, w = img.shape[:2]
    out = img
    for side, trim in (("top", wrec.trim_top), ("bottom", wrec.trim_bottom)):
        px = int(trim.px) if trim is not None else 0
        if side not in inner or px <= 0 or (side == "top" and raised) or str(trim.case)[:1] == "d":
            continue
        guess = h - 1.0 if side == "bottom" else 0.0
        ys = [_col_y_for_page_y(mapper, float(x), guess, inner[side]) for x in (0.0, (w - 1) / 2.0, w - 1.0)]
        r_img = raw if side == "top" else raw[::-1]
        edge = max(ys) if side == "top" else (h - 1.0) - min(ys)       # 离这一端的行数
        px = min(px, h)
        cov = (r_img[:px, b0:b1] < INNER_INK_THRESHOLD).mean(axis=1)
        win = min(px, int(np.ceil(edge)) + INNER_MAX_THICK + 2)
        hit = np.nonzero(cov[:max(0, win)] >= RESTORE_LINE_COV)[0]
        start = int(hit[-1]) + 2 if hit.size else 0
        if start >= px:
            continue
        if out is img:
            out = img.copy()
        rows = slice(start, px) if side == "top" else slice(h - px, h - start)
        out[rows, b0:b1] = np.minimum(out[rows, b0:b1], raw[rows, b0:b1])
    return out


# ── 列首／列尾字框贴内框线重收（end_frame_refit）──────────────────────────
#: 列首／列尾字框按原图贴内框线重收（cell_shrink `end_frame_refit`，CV2 2026-11-30）。
#:
#: 殿本列端字的三种框错（cut-frame 0.4.1，Sheldon 11-29 人审坏 7 格、重画框确认）：
#:
#: 1. **字脚被 2a 削框连带削掉**（10:8「儲」、25:6「幾」、25:8「尾」、32:4「書」）：字脚贴着内框细线，column_warp 按单列投影削框
#:    （`trim_bottom`）把字脚和线一起削了，列图上字底少一截，紧框切笔。
#: 2. **外扩留白压过内框线**（87:4「瑢」、129:2「傳」）：字底离线只有几像素，紧框外扩 `padding_ratio`×格高，框底伸进线里。
#: 3. **列窗顶切掉字头的点**（85:8「主」）：整页没拟出上内框线，列窗从「主」的长横起，上面的点落在列窗外。
#:
#: 做法都在原图（读序空间，`ctx.raw_page`）上：在本格四边形（`quad_page`）的列宽里，从字的那一端往外找内框线
#: （整行墨占列宽 ≥ `END_LINE_COV`、连着 ≥ `END_LINE_MIN_ROWS` 行）；字身到线之间的墨，连着字身的（字脚）或离线有空、
#: 落在字宽里的小块（点）补进来；框外扩后不越过线。找不到线、或没什么可补也不越线，就不动这一格。
#: 纯函数，不读产物；坐标：入参出参的框都是 `[x0, y0, x1, y1]`，x 右上原点（同 `CharRec.bbox_page`）。
END_INK_T = 128
END_LINE_COV = 0.85        # 线行：墨占本格列宽的比例（字底长横占 0.6–0.8，殿本内框细线 0.9 以上）
END_DOT_LINE_COV = 0.25   # 虚线行：墨占列宽下限（另要两头有墨、断成几段）
END_EDGE_FRAC = 0.08      # 「列宽两头」各取这么宽
END_DOT_RUNS = 3          # 虚线行至少断成这么多段
END_FRINGE_COV = 0.5      # 线行往字那边连着的毛边行（墨占列宽 ≥ 这个）算线
END_BLANK_COV = 0.02      # 字与线之间的空行
END_TOUCH_EXT = 2         # 字脚压到线上：框下沿到线沿再进这么多行（人画框的口径）
END_CLIP_MIN = 3          # 框越过字与线之间的空行这么多像素以上才收（1–2px 是贴线框，不动）
END_CLIP_LOOSE = 0.001    # 要收掉的那截（空行到线之间、原框宽里）墨像素 ≥ 格高² 的这个比例就不收：框里罩着离群的墨（史記 42:99:2「年」头上那一点，金标算进框）
END_LINE_MIN_ROWS = 3      # 线至少这么多行连着（≥0.5 列宽的行算连着）
END_REACH = 0.45           # 从字身端往外找线，最远这么多格高（列尾）
END_REACH_HEAD = 0.6       # 列首：上内框线磨没了的页，要找到外框（殿本 85:8 内线只剩几点）
END_GROW_MIN = 6           # 字身往线那边多出这么多像素才算有字脚／点要补（脉经列首 5px 的是自己的笔画毛边）
END_DOT_MAX_AREA = 0.03    # 离开字身的小块（点）面积上限：格高² 的这个比例
END_DOT_MIN_AREA = 0.003   # 点的面积下限（格高² 的比例）：再小的是磨剩的框线碎点
END_DOT_NEAR = 0.25        # 点离字身最远这么多格高
END_DOT_ASPECT = 1.5      # 点的宽不超过高的这么多倍
END_DOT_LINE_GAP = 3       # 点离线至少这么多行（贴线的是框渣）
END_SIDE_MARGIN = 0.1      # 补进来的墨，x 只认字身左右再外扩这么多格高以内


def _end_line_rows(ink: np.ndarray) -> np.ndarray:
    """每行像不像框线：墨占列宽 ≥ `END_LINE_COV`（实线），或 ≥ `END_DOT_LINE_COV` 且列宽两头（各 `END_EDGE_FRAC`）都有墨、
    墨断成 ≥ `END_DOT_RUNS` 段（磨成虚线的内框细线；字的横画到不了列宽两头）。"""
    h, w = ink.shape
    cov = ink.mean(axis=1)
    e = max(1, int(round(w * END_EDGE_FRAC)))
    both = ink[:, :e].any(axis=1) & ink[:, w - e:].any(axis=1)
    runs = (np.diff(ink.astype(np.int8), axis=1) == 1).sum(axis=1) + ink[:, 0]
    return (cov >= END_LINE_COV) | ((cov >= END_DOT_LINE_COV) & both & (runs >= END_DOT_RUNS))


def _end_line_edge(ink: np.ndarray, start: int, stop: int, step: int) -> int | None:
    """从 `start` 行往 `step` 方向扫到 `stop`（不含），第一条线（实线或虚线）的字侧边沿行号；没有返回 None。"""
    h = ink.shape[0]
    cov = ink.mean(axis=1)
    like = _end_line_rows(ink)
    y = start
    while (y < stop if step > 0 else y > stop):
        if 0 <= y < h and like[y]:
            run, k = 0, y
            while 0 <= k < h and (like[k] or cov[k] >= END_FRINGE_COV):
                run, k = run + 1, k + step
            if run >= END_LINE_MIN_ROWS:
                while 0 <= y - step < h and (like[y - step] or cov[y - step] >= END_FRINGE_COV):   # 线的毛边（半行墨）也算线
                    y -= step
                return y
        y += step
    return None


def _end_grow_x(mask, ry0: int, rx0: int, y_from, y_to, bx0: float, bx1: float, grew: bool) -> tuple[float, float]:
    """补进来的那一截（字脚、点）伸出原框左右的，框跟着放宽（「尾」的末钩）。"""
    if not grew:
        return bx0, bx1
    a = 0 if y_from is None else max(0, y_from - ry0)
    b = mask.shape[0] if y_to is None else max(0, y_to - ry0 + 1)
    xs = np.nonzero(mask[a:b].any(axis=0))[0]
    if xs.size == 0:
        return bx0, bx1
    return min(bx0, float(rx0 + xs.min())), max(bx1, float(rx0 + xs.max()))


def _end_loose_ink(ink_cols: np.ndarray, y0: int, y1: int, x0: float, x1: float, cx0: int, line: int, tail: bool) -> int:
    """`ink_cols` 第 y0..y1-1 行、原图 x0..x1 那段（空行与线之间要收掉的那截）里离群的墨像素数：
    碰到这截靠线那一沿、或离线沿 `END_DOT_LINE_GAP` 行以内的连通块是线的毛边／框渣，不算。"""
    import cv2
    if y1 <= y0:
        return 0
    lo, hi = max(0, int(x0) - cx0), max(0, int(x1) - cx0 + 1)
    band = ink_cols[max(0, y0):y1, lo:hi].astype(np.uint8)
    if not band.any():
        return 0
    n, _, st, _ = cv2.connectedComponentsWithStats(band, connectivity=8)
    by, h = max(0, y0), band.shape[0]
    near = (lambda y, bh: y + bh >= h or by + y + bh - 1 >= line - 1 - END_DOT_LINE_GAP) if tail else \
        (lambda y, bh: y <= 0 or by + y <= line + 1 + END_DOT_LINE_GAP)
    return int(sum(a for _, y, _, bh, a in st[1:] if not near(y, bh)))


def refit_end_box(gray: np.ndarray, quad_tr, box_tr, end: str, period: float, pad: int):
    """→ (新框 tr, 新字块, 原因) 或 None（不动）。`end`：head／tail。"""
    import cv2
    H, W = gray.shape[:2]
    qx = [W - 1 - float(p[0]) for p in quad_tr]
    qy = [float(p[1]) for p in quad_tr]
    cx0, cx1 = int(np.ceil(min(qx))) + 2, int(np.floor(max(qx))) - 2
    if cx1 - cx0 < 8:
        return None
    bx0, by0, bx1, by1 = W - 1 - float(box_tr[2]), float(box_tr[1]), W - 1 - float(box_tr[0]), float(box_tr[3])
    # 字身（去掉外扩）：外扩比框还大时就用原框
    kx0, kx1 = (bx0 + pad, bx1 - pad) if bx1 - bx0 > 2 * pad + 4 else (bx0, bx1)
    ky0, ky1 = (by0 + pad, by1 - pad) if by1 - by0 > 2 * pad + 4 else (by0, by1)
    reach = int(round((END_REACH if end == "tail" else END_REACH_HEAD) * period))
    tail = end == "tail"
    ink_cols = gray[:, cx0:cx1 + 1] < END_INK_T
    if tail:
        line = _end_line_edge(ink_cols, int(ky1) - 3, min(H, int(ky1) + reach), 1)
    else:
        line = _end_line_edge(ink_cols, int(ky0) + 3, max(-1, int(ky0) - reach), -1)
    if line is None:
        return None
    # 区域：本格四边形的列宽 × 字身对侧（格的那一端）到线
    ry0 = max(0, int(min(qy)) if tail else line + 1)
    ry1 = min(H, line if tail else int(max(qy)) + 1)
    if ry1 - ry0 < 8:
        return None
    sm = END_SIDE_MARGIN * period
    rx0, rx1 = max(cx0, int(kx0 - sm)), min(cx1 + 1, int(kx1 + sm) + 1)
    ink = (gray[ry0:ry1, rx0:rx1] < END_INK_T).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    core = np.zeros_like(ink, bool)
    core[max(0, int(ky0) - ry0):max(0, int(ky1) - ry0 + 1), max(0, int(kx0) - rx0):max(0, int(kx1) - rx0 + 1)] = True
    keep = np.zeros(n, bool)
    hit = np.unique(lab[core & (ink > 0)])
    keep[hit[hit > 0]] = True
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a > END_DOT_MAX_AREA * period * period:
            keep[i] = keep[i] and h <= 1.3 * period
            continue
        if keep[i]:
            continue
        # 字身与线之间、落在字宽里、不贴线的小块（「主」的点）
        gy0, gy1 = ry0 + y, ry0 + y + h - 1
        between = (gy0 > ky1 and gy1 < line - END_DOT_LINE_GAP) if tail else (gy1 < ky0 and gy0 > line + END_DOT_LINE_GAP)
        near = (gy0 - ky1 if tail else ky0 - gy1) <= END_DOT_NEAR * period
        xc = rx0 + x + w / 2.0
        if not (between and near and a >= END_DOT_MIN_AREA * period * period and kx0 <= xc <= kx1):
            continue
        if w > END_DOT_ASPECT * h:          # 横的短划：磨成虚线的框线
            continue
        # 同一高度、字宽以外还有墨：是一排虚线／框渣里的一段，不是字的点
        band = ink_cols[gy0:gy1 + 1]
        lo, hi = max(0, int(kx0) - cx0), min(band.shape[1], int(kx1) - cx0 + 1)
        if band[:, :lo].any() or band[:, hi:].any():
            continue
        keep[i] = True
    mask = keep[lab]
    if not mask.any():
        return None
    ys, xs = np.nonzero(mask)
    iy0, iy1 = ry0 + int(ys.min()), ry0 + int(ys.max())
    # 原框里的墨（同一批连通块）到哪：原框自己的留白照旧留，只把字脚／点那一截补上
    inb = mask[max(0, int(by0) - ry0):max(0, int(by1) - ry0 + 1), max(0, int(bx0) - rx0):max(0, int(bx1) - rx0 + 1)]
    oys = np.nonzero(inb.any(axis=1))[0]
    if oys.size == 0:
        return None
    oy0, oy1 = max(ry0, int(by0)) + int(oys.min()), max(ry0, int(by0)) + int(oys.max())
    why = []
    cov = ink_cols.mean(axis=1)
    if tail:
        grew = iy1 - oy1 >= END_GROW_MIN
        if grew:
            ny1 = line - 1 + END_TOUCH_EXT if iy1 >= line - 2 else min(iy1 + max(0.0, by1 - oy1), line - 1)
            why.append("feet")
        else:
            gap = next((y for y in range(oy1 + 1, line) if cov[y] <= END_BLANK_COV), None)
            near = gap is None or _end_loose_ink(ink_cols, gap + 1, min(int(by1), line - 1) + 1, bx0, bx1, cx0, line, True) < END_CLIP_LOOSE * period * period
            ny1 = gap if near and gap is not None and by1 - gap >= END_CLIP_MIN else by1
            if ny1 < by1:
                why.append("clip")
        new = (*_end_grow_x(mask, ry0, rx0, oy1 + 1, None, bx0, bx1, grew), ny1)
        new = (new[0], by0, new[1], new[2])
    else:
        grew = oy0 - iy0 >= END_GROW_MIN
        if grew:
            ny0 = line + 1 - END_TOUCH_EXT if iy0 <= line + 2 else max(iy0 - max(0.0, oy0 - by0), line + 1)
            why.append("head")
        else:
            gap = next((y for y in range(oy0 - 1, line, -1) if cov[y] <= END_BLANK_COV), None)
            near = gap is None or _end_loose_ink(ink_cols, max(int(by0), line + 1), gap, bx0, bx1, cx0, line, False) < END_CLIP_LOOSE * period * period
            ny0 = gap if near and gap is not None and gap - by0 >= END_CLIP_MIN else by0
            if ny0 > by0:
                why.append("clip")
        x0n, x1n = _end_grow_x(mask, ry0, rx0, None, oy0 - 1, bx0, bx1, grew)
        new = (x0n, ny0, x1n, by1)
    if not why:
        return None
    nx0, ny0, nx1, ny1 = (int(round(v)) for v in new)
    nx0, ny0, nx1, ny1 = max(0, nx0), max(0, ny0), min(W - 1, nx1), min(H - 1, ny1)
    patch = np.full((ny1 - ny0 + 1, nx1 - nx0 + 1), 255, np.uint8)
    full = np.zeros((H, W), bool)
    full[ry0:ry1, rx0:rx1] = mask
    sub = full[ny0:ny1 + 1, nx0:nx1 + 1]
    patch[sub] = gray[ny0:ny1 + 1, nx0:nx1 + 1][sub]
    box = (float(W - 1 - nx1), float(ny0), float(W - 1 - nx0), float(ny1))
    return box, patch, "+".join(why)


END_REFIT_FLAG = "end_refit:"


def _apply_end_refit(ctx: RunContext, page: int, cells: PageCells, out: list, padding_ratio: float) -> None:
    """每列首、尾那个字（不含夹注半格、抬头格）按 `refit_end_box` 重收框，就地改 `out`。职名列也收（殿本 87:4、129:2 都是职名列）。"""
    gray = None
    for cc_out in out:
        cc = cells.column(cc_out.col)
        if cc is None or not cc_out.ok:
            continue
        chars = [r for r in cc_out.chars if r.cell_type == "char" and not r.sub and r.patch_key and r.bbox_page]
        if not chars:
            continue
        ends = [("head", chars[0]), ("tail", chars[-1])] if len(chars) > 1 else [("head", chars[0]), ("tail", chars[0])]
        per = float(cc.period or cells.period or 0)
        if per <= 0:
            continue
        pad = int(round(per * padding_ratio))
        for end, r in ends:
            cell = next((c for c in cc.cells if c.slot == r.slot and not c.sub), None)
            if cell is None or not cell.quad_page or cell.raised or (end == "head" and (r.slot or 0) < 1):
                continue
            if "seal_region" in r.flags:     # 印章压着的格：印文碎点会被当成字头的点（史記 42:2:6「唐」）
                continue
            if gray is None:
                gray = ctx.raw_page(page)
            got = refit_end_box(gray, cell.quad_page, r.bbox_page, end, per, pad)
            if got is None:
                continue
            box, patch, why = got
            ctx.cache.put(ctx.book.id, "char_patch", r.patch_key, _upright(ctx, patch))
            r.bbox_page = tuple(round(v, 2) for v in box)
            r.width, r.height = float(box[2] - box[0]), float(box[3] - box[1])
            r.flags = list(r.flags) + [f"{END_REFIT_FLAG}{why}"]


#: 「矮而满宽」里再认笔画（2026-12-29，字貫报列首「一」「冖」丢字；扫 34 书现行包 243 格逐格看图）：
#: 版框线是平的、通栏、粗细匀；扁字是手写笔画。认出是字的不收。只认「是字」的证据，认不出的照旧当框线。
GLYPH_MAX_W = 0.85     # 框宽 / 列宽：再宽就是通栏线
GLYPH_MIN_COV = 0.9    # 框内有墨的列占比：点状框渣不算
GLYPH_MAX_FILL = 0.45  # 框内墨占比：实心粗条不算
GLYPH_RISE = 0.03      # 笔画中线右上斜的斜率（楷体横画；列图已拉直，框线 |斜率| < 0.02）
GLYPH_FLAT_W = 0.68    # 平横：框更窄、且够粗、右端有顿笔、两侧没有线接出去
GLYPH_FLAT_T = 0.055   # 平横中段墨厚 / 格高
GLYPH_KNOT = 1.5       # 右端最厚处 / 中段墨厚
GLYPH_HOOK = 1.5       # 两端都比中段往下垂这么多倍中段墨厚（冖）


FRAME_SLIVER_H, FRAME_SLIVER_W, FRAME_SLIVER_TOP = 0.1, 0.9, 0.2   # 高 / 格高、宽 / 列宽、离格顶 / 格高


def _is_flat_glyph(img, bbox, cc) -> bool:
    """`img`（列图）在 `bbox` 里的墨是不是一笔扁字，而不是版框线。"""
    if img is None:
        return False
    x0, y0, x1, y1 = (int(round(v)) for v in bbox)
    x0, y0 = max(x0, 0), max(y0, 0)
    gray = img if img.ndim == 2 else img[..., 0]
    ink = gray[y0:y1, x0:x1] < 128
    col_w = cc.content_x[1] - cc.content_x[0]
    if ink.size == 0 or x1 - x0 > GLYPH_MAX_W * col_w or ink.mean() > GLYPH_MAX_FILL:
        return False
    thick = ink.sum(axis=0)
    xs = np.flatnonzero(thick)
    if len(xs) < 12 or len(xs) < GLYPH_MIN_COV * (x1 - x0):
        return False
    yc = (np.arange(ink.shape[0])[:, None] * ink).sum(axis=0)[xs] / thick[xs]
    n, step = len(xs), max(1, len(xs) // 60)
    slope = float(np.median([(yc[j] - yc[i]) / (xs[j] - xs[i])          # Theil–Sen：不被两端顿笔带偏
                             for i in range(0, n, step) for j in range(i + n // 3, n, step)]))
    if slope <= -GLYPH_RISE:
        return True
    lo, span = int(xs[0]), int(xs[-1] - xs[0] + 1)
    part = lambda a, b: slice(lo + int(a * span), lo + int(b * span))
    mid = thick[part(0.3, 0.7)]
    t = float(np.median(mid[mid > 0])) if (mid > 0).any() else 0.0
    if t <= 0:
        return False
    low = ink.shape[0] - 1 - np.argmax(ink[::-1], axis=0)               # 每列最低墨点
    base = float(np.median(low[part(0.3, 0.7)][mid > 0]))
    ends = [low[part(a, b)][thick[part(a, b)] > 0] for a, b in ((0.0, 0.2), (0.8, 1.0))]
    if all(len(e) and e.max() - base >= GLYPH_HOOK * t for e in ends):
        return True
    if x1 - x0 > GLYPH_FLAT_W * col_w or t < GLYPH_FLAT_T * cc.period or thick[part(0.7, 1.0)].max() < GLYPH_KNOT * t:
        return False
    reach = int(round(0.08 * col_w))
    for a, b in ((x0 - reach, x0 - 2), (x1 + 2, x1 + reach)):            # 两侧有线接出去 → 框线的一截
        side = gray[y0:y1, max(a, 0):max(b, 0)] < 128
        if side.size and side.any(axis=0).mean() >= 0.5:
            return False
    return True


def _is_raised_frame_bar(slot, cell_type: str, bbox, cc, img=None) -> bool:
    if cell_type != "char" or slot is None or slot > 1 or not cc.period or not cc.content_x:
        return False
    h, w = bbox[3] - bbox[1], bbox[2] - bbox[0]
    col_w = cc.content_x[1] - cc.content_x[0]
    if not (h < FRAME_BAR_MAX_H * cc.period and w >= FRAME_BAR_MIN_W * col_w):
        return False
    # 列顶一丝（几像素高、通栏）：上框线的残边。夹注右行的首格（1a）没有不带 sub 的格，下面的贴顶判据看不到它
    if slot == 1 and h < FRAME_SLIVER_H * cc.period and w >= FRAME_SLIVER_W * col_w:
        top = min((c.y0 for c in cc.cells if c.slot == 1), default=None)
        if top is not None and bbox[1] - top <= FRAME_SLIVER_TOP * cc.period:
            return True
    if slot == 1:
        cell = next((c for c in cc.cells if c.slot == 1 and not c.sub), None)
        if cell is None or bbox[1] - cell.y0 > FRAME_BAR_TOP * cc.period:
            return False
    return not _is_flat_glyph(img, bbox, cc)



def inner_frame_lines(ctx: RunContext, page: int, cells: PageCells, wins: PageWindows, p: CellShrinkParams) -> dict:
    """整页拟上下两道内框细线（原图坐标，seg.frame_line）：{"bottom": InnerFrameLine, "top": …}，拟不出的那边不给。"""
    from ..seg.frame_line import fit_inner_frame_line, inner_thick_limit, localize_inner_line
    cols = [w for w in wins.columns if not (w.raised or w.head_raise_inner_y)]
    periods = [cc.period for cc in cells.columns if cc.ok and cc.period]
    if len(cols) < 3 or not periods:
        return {}
    gray = ctx.raw_page(page)
    if gray.ndim == 3:
        gray = gray[..., 0] if gray.shape[2] == 1 else np.asarray(gray.mean(axis=2), dtype=gray.dtype)
    page_w = gray.shape[1]
    ink = gray < INNER_INK_THRESHOLD
    xs = [page_w - 1 - v for w in wins.columns for v in (w.left_line.x_at_top, w.right_line.x_at_top)]   # 右上原点 → 左上
    x0, x1 = int(max(0, min(xs))), int(min(page_w, max(xs)))
    cell_h = float(np.median(periods))
    out = {}
    for side, key in (("bottom", "border_bottom_y"), ("top", "border_top_y")):
        hint = float(np.median([getattr(w, key) for w in cols]))
        local = bool(p.inner_frame_local)  # type: ignore[attr-defined]
        kw = {"max_thick": inner_thick_limit(cell_h)} if local else {}
        line = fit_inner_frame_line(ink, x0, x1, hint, cell_h, side=side,
                                    profile_fallback=bool(p.inner_frame_profile),  # type: ignore[attr-defined]
                                    profile_fit2=bool(p.inner_frame_fit2),  # type: ignore[attr-defined]
                                    **({**kw, "seed_fallback": True} if local else {}))
        if line is not None and local:
            line = localize_inner_line(ink, line, cell_h, **kw)
            if line.via == "seed":      # 种子线没贴上真线，不用
                line = None
        if line is not None:
            out[side] = line
    return out

def page_frame_lines(ctx: RunContext, page: int, cells: PageCells, p: CellShrinkParams, col_image_fn) -> dict:
    """全页的框线线位（列图坐标）和线厚：各列框线离版框一样远，拿全页的实线定线位，淡线按线位认
    （extractor.page_frame_line_offsets）；同时求页级跨列共识版框带（stroke_owner.page_frame_offsets，≥3 列一致）
    供 D-P2 列端扁横判定用。"""
    from ..clustering.extractor import page_frame_line_offsets
    from ..seg.stroke_owner import page_frame_offsets, resolve_frame_bands
    cols = [cc for cc in cells.columns if cc.ok and "roster" not in cc.flags and cc.content_x]
    if not cols:
        return {}
    cell_h = float(np.median([cc.period for cc in cols]))
    imgs = {cc.col: col_image_fn(ctx, column_key(page, cc.col), p) for cc in cols}
    out = {}
    # 页级跨列共识版框带（阶段 1 D-P2，≥3 列一致）：只有真正落入共识版框带的列端扁横才判空，其余留框打 tail_junk_suspect
    top_bands, bot_offsets = page_frame_offsets(
        [imgs[cc.col] for cc in cols], period=cell_h, content_xs=[cc.content_x for cc in cols])
    if top_bands or bot_offsets:
        out["page_frame_bands"] = {
            cc.col: resolve_frame_bands(top_bands, bot_offsets, int(imgs[cc.col].shape[0]))
            for cc in cols
        }
    for key, bottom in (("frame_lines_bottom", True), ("frame_lines_top", False)):
        edge = {cc.col: cc.border_bottom if bottom else cc.border_top for cc in cols}
        offs = page_frame_line_offsets(
            [(imgs[cc.col], *cc.content_x, edge[cc.col]) for cc in cols if edge[cc.col] is not None],
            cell_h, bottom=bottom)
        lim = p.frame_line_max_off * cell_h  # type: ignore[attr-defined]
        if lim > 0:
            # 列首：border_top=0 是列裁切已把上框排除，列图里没有框线，认出来的全是字头
            offs = [(d, th) for d, th in offs if d <= lim and (bottom or any(edge[cc.col] > 0.5 for cc in cols))]
        out[key] = {cc.col: [(edge[cc.col] - d if bottom else edge[cc.col] + d, th) for d, th in offs]
                    for cc in cols if edge[cc.col] is not None}
        if p.jiazhu_strip_rules:  # type: ignore[attr-defined]
            # 夹注半格的框线线位（`extractor.strip_jiazhu_half_line`）：写本内框细线在两行之间断开，按半格宽认；
            # 列图不含上框（border_top=0）也认——只收离版框 JZ_HALF_LINE_REACH 格高以内的，字头不会全页对齐在那么近
            from ..clustering.extractor import JZ_HALF_LINE_PAGE_MIN, JZ_HALF_LINE_REACH, JZ_HALF_LINE_SPAN
            half = [(d, th) for d, th in page_frame_line_offsets(
                [(imgs[cc.col], *cc.content_x, edge[cc.col]) for cc in cols if edge[cc.col] is not None],
                cell_h, bottom=bottom, span_frac=JZ_HALF_LINE_SPAN, min_cols=JZ_HALF_LINE_PAGE_MIN)
                if d <= JZ_HALF_LINE_REACH * cell_h]
            out[key.replace("frame_lines", "frame_half_lines")] = {
                cc.col: [(edge[cc.col] - d if bottom else edge[cc.col] + d, th) for d, th in half]
                for cc in cols if edge[cc.col] is not None}
    p = p
    only = bool(p.inner_frame_cut and p.inner_frame_only)  # type: ignore[attr-defined]
    if p.inner_frame_cut and (p.inner_frame_only or p.inner_frame_local):  # type: ignore[attr-defined]
        # 整页拟出内框细线的边（cut_inner_frame 已抹白）：extractor 列端不再逐格剥框线行；抬头列不抹上框，上框照旧
        wins: PageWindows = merged_windows(ctx, page)
        inner = inner_frame_lines(ctx, page, cells, wins, p)
        if only:
            out["debris_thin_only"] = {cc.col: True for cc in cells.columns}    # 没拟出内线的一端：框渣也只剥薄片
        # inner_frame_local（不开 inner_frame_only）：列端照旧逐格剥框线，但只认贴着整页内线的线行（inner_reach_edges）
        ekey = "inner_edges" if only else "inner_reach_edges"
        if inner:
            out[ekey] = {}
            if only:
                out["inner_sides"] = {}
            for cc in cells.columns:
                wrec = wins.column(cc.col)
                if wrec is None:        # 没有列窗就没抹线（_column_chars 同条件）
                    continue
                raised = bool(wrec.raised or wrec.head_raise_inner_y)
                sides = [s for s in inner if not (s == "top" and raised)]
                if only:
                    out["inner_sides"][cc.col] = sides
                # 线字侧边沿在列图里的 y（列宽上取最靠字的那端）：extractor 列端剥框渣只剥贴着它的
                img = imgs.get(cc.col)
                if img is None:
                    img = col_image_fn(ctx, column_key(page, cc.col), p)
                mapper = ColumnMapper.of(wins.page_size[0], wrec)
                w = img.shape[1]
                edges = {}
                for side in sides:
                    guess = img.shape[0] - 1.0 if side == "bottom" else 0.0
                    ys = [_col_y_for_page_y(mapper, float(x), guess, inner[side]) for x in (0.0, (w - 1) / 2.0, w - 1.0)]
                    edges[side] = float(min(ys) if side == "bottom" else max(ys))
                out[ekey][cc.col] = edges
    return out

def frame_stage(ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, p: CellShrinkParams,
                strip_outside: bool = True) -> list:
    """整列找框抹线＋逐格 frame_strip 兜底（正文链与人钉列共用）。`strip_outside=False`（人钉列）：框外格不跑逐格 frame_strip，
    只对框内的框首框尾格跑兜底——人钉列以前完全不过这一段，不能顺带改别格的墨。"""
    in_frame_idx: set[int] = set()
    if p.frame_detect is not None:
        in_frame_idx = apply_frame_detect(ctx, page, img, cc, pairs, p.frame_detect)
    if p.frame_strip is not None:
        # 框内格已按轮廓抹线，跳过逐格 frame_strip（避免伤字）；只框首、框尾那格（框帽、框底常落在字中、没进轮廓掩膜）再跑一遍兜底
        def _end_cell(inst):
            f = getattr(inst, "in_frame", None)
            if p.frame_detect is None or p.frame_detect.exact_poly_erase:
                return False
            return p.frame_detect.end_fallback and bool(f) and f["kind"] == "shuming" and f["pos"] in (0, f["n"] - 1)
        def _strip(inst, pt):
            if pt is None or (id(inst) in in_frame_idx and not _end_cell(inst)):
                return pt
            if not strip_outside and id(inst) not in in_frame_idx:
                return pt
            out = frame_strip(pt, p.frame_strip)
            if id(inst) in in_frame_idx and p.frame_detect.fallback_keep_center > 0 and out is not pt:
                # 框首框尾兜底只管字块边缘一圈（框帽、框底、斜角）：中间区域兜底抹掉的是字笔画（方、其、官、魚…），按轮廓抹完的样子还回去
                h, w = pt.shape[:2]
                c = p.frame_detect.fallback_keep_center
                box = np.zeros(pt.shape[:2], bool)
                box[int(c * h):int(round((1 - c) * h)), int(c * w):int(round((1 - c) * w))] = True
                back = box & (pt < 128) & (out >= 128)
                if back.any():
                    out = out.copy()
                    out[back] = pt[back]
            return out
        pairs = [(inst, _strip(inst, pt)) for inst, pt in pairs]
    return pairs


def apply_frame_detect(ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, fp: FrameDetectParams) -> set[int]:
    """整列找框：框内格的字块按轮廓抹框线并给 `inst.in_frame` 记标记；返回已处理格（`id(inst)`）的集合，供跳过逐格 frame_strip。"""
    h, w = img.shape[:2]
    jiazhu_pos = {c.pos for c in cc.cells if c.kind.startswith("jiazhu")}   # a／b／solo（單行小注）
    live = [(inst, pt) for inst, pt in pairs if pt is not None and getattr(pt, "size", 0) > 0]
    y_lo = float(cc.border_top or 0.0)
    y_hi = float(cc.border_bottom if cc.border_bottom is not None else h - 1)
    # 在整页灰度原图按列拉直映射重建的灰度列图（左右各多 pad，带上界行）上找框；列图本身是二值、没有界行，浅灰细框线成虚线
    wide = None
    mapper = None            # 列图坐标 → 页面（右上原点），给框几何 `poly`／`circ` 用
    pad = int(round(0.12 * w))
    try:
        wins = merged_windows(ctx, page)
        wrec = wins.column(cc.col)
        if wrec is not None:
            mapper = ColumnMapper.of(wins.page_size[0], wrec)
            wide = wide_gray_column(ctx.luma_page(page), mapper, w, h, pad)
    except Exception:  # noqa: BLE001 —— 原图／映射取不到就退回列图
        wide = None
    open_segs = _open_segments(pairs) if (fp.seam_open and fp.open_recall) else None
    if wide is not None:
        det = detect_column(wide, float(pad), float(pad + w), y_lo, y_hi, fp, open_segs)
        pad_cut = pad
        if det.kill is not None:
            det.kill = det.kill[:, pad:pad + w]
            det.frames = [dataclasses.replace(f, x0=f.x0 - pad, x1=f.x1 - pad) for f in det.frames]
            det.circles = [dataclasses.replace(c, cx=c.cx - pad) for c in det.circles]
    else:
        pad_cut = None
        det = detect_column(img, 0.0, float(w), y_lo, y_hi, fp, open_segs)
    if det.kill is None:
        return set()

    def center(inst):
        b = inst.bbox
        return (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0

    # 框内须全是夹注格（字头大字、版框边空框不收）
    groups: list[tuple[str, int, list, np.ndarray, dict]] = []

    def _geom(pts: list[tuple[float, float]]) -> list[list[float]] | None:
        if mapper is None:
            return None
        try:
            return [[round(float(a), 1), round(float(b), 1)] for a, b in (mapper.to_page_tr(x, y) for x, y in pts)]
        except Exception:  # noqa: BLE001 —— 映射不到就不带几何，只丢校对页抹框线这一项
            return None

    # group＝列内第几框：首遍＋二遍的老框先按（y0,x0）排、号不变（seam_open／recall_dash 关时同号）；补找开口片与虚线框（新增的）接在后面用新号，不挤老号
    for gi, fi in enumerate(sorted(range(len(det.frames)), key=lambda i: (bool(det.frames[i].open_rec or det.frames[i].dash), det.frames[i].y0, det.frames[i].x0))):
        f = det.frames[fi]
        members = [inst for inst, _ in pairs if f.contains(*center(inst))]
        if f.dash and not f.strong_1c and len(members) < 2:
            continue      # 虚线放宽找出的单格框，目视约七成是假框（字笔画拼的），不收（strong_1c 八边齐全强八角框除外）
        if members and all((int(i.idx) + 1) in jiazhu_pos for i in members):
            extra: dict = {}
            poly = _geom([(float(x), float(y)) for x, y in f.outline()]) if fp.geometry else None
            if poly:
                extra["poly"] = poly
            if f.weak:
                extra["weak"] = True
            if f.dash:
                extra["dash"] = True
            if f.open_rec:
                extra["orec"] = f.open_rec
            if fp.seam_open and f.ends is not None:
                if f.ends[0]:
                    extra["top_open"] = True
                if f.ends[1]:
                    extra["bottom_open"] = True
            groups.append(("shuming", gi, sorted(members, key=lambda i: (center(i)[1], center(i)[0])), det.frame_kills[fi][:, pad_cut:pad_cut + w] if pad_cut is not None else det.frame_kills[fi], extra))
    for gi, ci in enumerate(sorted(range(len(det.circles)), key=lambda i: (det.circles[i].cy, det.circles[i].cx))):
        c = det.circles[ci]
        members = [inst for inst, _ in pairs if c.contains(*center(inst))]
        if c.rec and (len(members) != 1 or (int(members[0].idx) + 1) in jiazhu_pos):
            members = []                  # circle_recall 找到的圈只收「框住恰一个大字格」的（夹注小字、多格上的多是噪点）
        if members:
            cg = _geom([(float(c.cx), float(c.cy)), (float(c.cx) + float(c.r), float(c.cy))]) if fp.geometry else None
            groups.append(("circle", gi, sorted(members, key=lambda i: center(i)[1]), det.circle_kills[ci][:, pad_cut:pad_cut + w] if pad_cut is not None else det.circle_kills[ci],
                           {"circ": [cg[0][0], cg[0][1], round(float(c.r), 1)]} if cg else {}))
    if not groups:
        return set()
    done: set[int] = set()
    by_inst = {id(inst): k for k, (inst, _) in enumerate(pairs)}
    for kind, gi, members, gkill, extra in groups:
        for pos, inst in enumerate(members):
            if id(inst) in done:
                continue
            inst.in_frame = {"kind": kind, "group": gi, "pos": pos, "n": len(members), **extra}      # type: ignore[attr-defined]
            done.add(id(inst))
            k = by_inst[id(inst)]
            pt = pairs[k][1]
            if pt is not None and getattr(pt, "size", 0) > 0:
                x0, y0, x1, y1 = (int(round(v)) for v in inst.bbox)
                pairs[k] = (inst, erase_patch(pt, gkill, (x0, y0), fp.fringe_grow))
                if fp.ring_read and kind == "circle" and len(members) == 1:
                    rr = read_ring(pairs[k][1], fp.ring_min_score, fp.ring_allow_tens)       # 圈内读字：封闭词表，含十＋个位数叠写
                    if rr is not None:
                        inst.in_frame["ring"] = {"text": rr.text, "value": rr.value, "score": rr.score, "margin": rr.margin, "alts": [list(a) for a in rr.alts]}   # type: ignore[attr-defined]
                        if rr.split is not None:
                            inst.in_frame["ring"]["split"] = rr.split       # type: ignore[attr-defined]
    return done
