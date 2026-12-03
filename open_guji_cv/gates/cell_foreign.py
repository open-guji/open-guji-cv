"""字框外来墨自检（出口闸格级旗）：字框里有没有带进上下邻字的墨、版框线／界行／污渍。

CV2 2026-11-30（Sheldon 定：进 cut_gate 做 guardrail、缺省开；只记旗不拦）。
只用原图（读序空间）＋本列各字的紧框（`char_index.bbox_page`），不看切线——写本长笔常越过切线，按切线归属墨几乎每格都报。

判据（每格 2–5 ms，纯 numpy＋scipy.ndimage）：
- 框周围开窗（上下各一格距、左右各 0.6 字宽），二值（黑白图 128；灰度扫描取页级 Otsu×0.8 与 128 的小者），
  8 连通，扔掉面积 <30 的墨点。
- **外来墨**：框里每块墨，在本框里的像素不到一半就算外来。伸进来不深（≤0.4 字高）的：余下多落在邻字框里记 `nb`
  （邻字笔画），否则记 `out`（版框、界行、污渍）；伸得深的＝与邻字粘成一块，只算本框与邻字框重叠处那部分。
  分数＝外来像素／框内墨。
- **横线**：框上下各 1/4 内某行，框内墨占比与框左右外侧 0.3 字宽都 ≥0.6 → 线穿出框两边；`hl_rows`＝从离框边最近的
  那行起框里连着几行是线（1–3 行多是字贴线，≥3 行在朱楓林集多是真带框）。

标定（人审 186 张，四书 cut-bench 现行切法，ai-team `domain/CV/A22/字框怀疑分-2026-11-30/`）：
nb≥0.1 史記 17/25、全唐文 8/11 真带邻字，朱楓林集、脉经只 2/13、5/25；out≥0.03 朱 6/10、脉经 6/10；
hl_rows≥3 朱 9/14。全册旗率约 1–1.5% 格。切错后半个邻字整块落进格里的看不出（归 2d 判据）。

按字块归属量的 `nb_blob`（`blob_foreign`，CV2 2026-12-01，影子量、不进拦截）：`nb` 按矩形量，上下字笔画交错时矩形必然
套进邻字的墨，字块图其实干净（史記 cut-lattice 冻结页 nb≥0.1 的 146 格里字块真带入只 61 格）。`nb_blob` 把各字块图贴回
列图得每格自己的墨，列图连通块里本格只占小半、其余归邻格的那部分（伸进本格不深）算带入，÷本格墨。

按折线抹墨（`seam_erase`，CV2 2026-12-01）：带折线的格，`cell_shrink` 已按缝把另一侧的墨抹白再收紧框，`bbox_page` 只是抹完
后的外接矩形，交给识字的字块里没有那部分墨。原图上照矩形量会把已经抠掉的邻字再算成带入（史記 42、脉经 1 现行切法约四成的格
带折线；测试册人标 191 格里 67 格被缝抹掉 ≥50px，其中按矩形判「大错」的多数看实际字块是干净或小残留）。`foreign_ink` 的
`erase` 掩码把缝另一侧的像素划到框外（连通块照原图连，所以折线没抠干净留在字块里的残笔仍算邻字墨）；出口闸里是
`CutGateParams.seam_mask`（缺省关）。四本测试册无人钉切法上 `cell_foreign_ink` 旗：史記 42 158→62、脉经 1 43→23、朱 1 13→7、
全唐文 053 11→10；不再报的 126 格里折线线程按字块归属量的残笔 nbp≥0.1 只有 3 格。

不成笔画的墨（`thick_ratio`，CV2 2026-12-02，QTW 报的「空白格记成字」）：框里的墨用边长＝页宽 `pct`% 的方核腐蚀一遍，
剩下的÷原来的＝粗笔占比。刻本的字笔画有宽度，腐蚀后总留得下一截；藏书印的残墨（二值后成碎点）、纸折痕、细污点一点不剩。
全唐文 031–060 无人钉切法 15128 格（核 5px）：钉子证实不是字的 27 格里 25 格 ≤0.002，其余 ≤0.005 的 23 格全在印章压住的列；
墨淡笔细的真字最低 0.0098（052:111 第 8 列一串）。脉经 2、汉书 02／26、史記 42 共 30403 格（核 3px）真字最低 0.17，
≤0.005 只有脉经 3 格，都是折痕。阈值 0.005；框里没墨也算（比值 0）。
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

MIN_AREA = 30
_ST8 = np.ones((3, 3), bool)


def seam_erase(bbox_col, cell_x0: float, seam_top, seam_bottom, box) -> np.ndarray | None:
    """带折线的格 → 页图框 `box`（左上原点整数框）里「缝另一侧」的布尔掩码（形状＝框高×框宽）；没缝或缝抹不到框里返回 None。

    折线是列图坐标（每个 x 一个 y，下标从格左界 `cell_x0` 起，见 `seg/seam.py`）；`bbox_col` 是字框在列图里的位置，与
    `cell_shrink._apply_seam` 抹字块图用的是同一套坐标。列图框到页图框按线性缩放对应（列图是原图的直立裁片，不翻转）。"""
    if (seam_top is None and seam_bottom is None) or not bbox_col:
        return None
    from ..seg.seam import mask_outside
    bx0, by0, bx1, by1 = (int(round(float(v))) for v in bbox_col)
    if bx1 - bx0 < 2 or by1 - by0 < 2:
        return None
    m = mask_outside(np.zeros((by1 - by0, bx1 - bx0), np.uint8), None if seam_top is None else np.asarray(seam_top),
                     None if seam_bottom is None else np.asarray(seam_bottom), y0=by0, x0=bx0 - int(round(float(cell_x0)))) > 0
    h, w = int(box[3] - box[1]), int(box[2] - box[0])
    if not m.any() or h <= 0 or w <= 0:
        return None
    yi = np.minimum(m.shape[0] - 1, ((np.arange(h) + 0.5) * m.shape[0] / h).astype(int))
    xi = np.minimum(m.shape[1] - 1, ((np.arange(w) + 0.5) * m.shape[1] / w).astype(int))
    return m[yi][:, xi]


def page_threshold(gray: np.ndarray, base: int = 128, k: float = 0.8) -> int:
    """二值门槛：原图本是黑白就用 128；灰度／彩色扫描取页级 Otsu×k 与 128 的小者（纸色深、有污渍时 128 会把底色连成大块）。"""
    if np.unique(gray[::8, ::8]).size <= 4:
        return base
    hist = np.bincount(gray[::4, ::4].ravel(), minlength=256).astype(float)
    p = hist / hist.sum()
    w = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    sb = (mu[-1] * w - mu) ** 2 / np.maximum(w * (1 - w), 1e-12)
    return int(min(base, k * int(np.argmax(sb))))


def stroke_kernel(width: int, pct: float) -> int:
    """粗笔核的边长（px）：页宽的 `pct`%，取奇数，至少 3。"""
    return max(3, int(round(pct / 100.0 * width)) | 1)


def thick_ratio(gray: np.ndarray, box, k: int, thr: int = 128, erase: np.ndarray | None = None) -> float:
    """框里粗笔占比：墨经 k×k 方核腐蚀后剩下的像素÷腐蚀前的（模块头「不成笔画的墨」）。框里没墨＝0。
    `erase`（`seam_erase`）：已被折线抹掉的像素不算。框边按有墨算（笔画贴着框边不因为出框被蚀掉）。"""
    x0, y0, x1, y1 = box
    a = gray[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] < thr
    if erase is not None and erase.shape == a.shape:
        a = a & ~erase
    tot = int(a.sum())
    if tot == 0:
        return 0.0
    return float(ndimage.binary_erosion(a, np.ones((k, k), bool), border_value=1).sum()) / tot


def to_tl(box, width: int) -> tuple[int, int, int, int]:
    """`bbox_page`（raw_page_px@top-right，x 从右往左量）→ 左上原点整数框 [x0, y0, x1, y1)。"""
    x0, y0, x1, y1 = box
    a, b = width - 1 - x1, width - 1 - x0
    return int(np.floor(a)), int(np.floor(y0)), int(np.ceil(b)) + 1, int(np.ceil(y1)) + 1


def _owner_map(shape, boxes, off) -> np.ndarray:
    m = np.zeros(shape, np.int32)
    oy, ox = off
    for k, (x0, y0, x1, y1) in enumerate(boxes, 1):
        a0, a1 = max(0, y0 - oy), min(shape[0], y1 - oy)
        b0, b1 = max(0, x0 - ox), min(shape[1], x1 - ox)
        if a1 > a0 and b1 > b0:
            sub = m[a0:a1, b0:b1]
            sub[sub == 0] = k
    return m


def foreign_ink(gray: np.ndarray, box, col_boxes, own_i: int, period: float | None, thr: int = 128,
                erase: np.ndarray | None = None) -> dict:
    """一格的外来墨与横线分。`box`、`col_boxes` 是左上原点整数框；`own_i` 是本格在 `col_boxes` 里的下标。
    `erase`（`seam_erase`）：框内已被折线抹掉的像素，不算在框里（连通块仍照原图连，残笔连着邻字主体照样算外来）。
    返回 {nb, out, hline, hl_rows, ink, own_h}；own_h＝扣掉外来墨后本字墨的行跨度÷框高（扁字被撑高的框很小）。"""
    H, W = gray.shape
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    p = period or h
    wy0, wy1 = max(0, y0 - int(p)), min(H, y1 + int(p))
    wx0, wx1 = max(0, x0 - int(0.6 * w)), min(W, x1 + int(0.6 * w))
    res = {"nb": 0.0, "out": 0.0, "hline": 0.0, "hl_rows": 0, "ink": 0, "own_h": 1.0}
    if wy1 - wy0 < 2 or wx1 - wx0 < 2 or x1 <= x0 or y1 <= y0:
        return res
    win = gray[wy0:wy1, wx0:wx1] < thr
    lab, n = ndimage.label(win, _ST8)
    if n:
        areas = np.bincount(lab.ravel(), minlength=n + 1)
        small = areas < MIN_AREA
        small[0] = False
        win = win & ~small[lab]
        lab[small[lab]] = 0
    others = [b if k != own_i else (0, 0, 0, 0) for k, b in enumerate(col_boxes)]
    owner = _owner_map(win.shape, others, (wy0, wx0))
    by0, by1, bx0, bx1 = y0 - wy0, y1 - wy0, x0 - wx0, x1 - wx0
    inbox = lab[by0:by1, bx0:bx1]
    if erase is not None and erase.shape == inbox.shape:
        # 抹掉的像素不算在框里，但连通块照原图连：折线没抠干净留下的残笔仍连着邻字主体，照样算外来
        # （先抹再连通的话残笔成了框里的孤块，会被当成本字的墨）
        inbox = np.where(erase, 0, inbox)
    h, w = inbox.shape
    if h == 0 or w == 0:
        return res
    tot = int((inbox > 0).sum())
    res["ink"] = tot
    if tot == 0:
        return res
    K = len(col_boxes) + 1
    comb = np.bincount((lab.astype(np.int64) * K + owner).ravel(), minlength=(n + 1) * K).reshape(n + 1, K)
    inpx = np.bincount(inbox.ravel(), minlength=n + 1)
    area = comb.sum(1)
    obox = owner[by0:by1, bx0:bx1]
    nb = out = 0
    own = np.zeros(h, bool)          # 本字墨（扣掉外来墨）占了哪几行：own_h
    for i in np.nonzero(inpx)[0]:
        if i == 0:
            continue
        cm = inbox == i
        if inpx[i] / max(1, area[i]) >= 0.5:
            own |= cm.any(1)
            continue
        rr = np.nonzero(cm.any(1))[0]
        depth = min(rr.max() + 1, h - rr.min())
        if depth > 0.4 * h:
            nb += int((cm & (obox > 0)).sum())
            own |= (cm & (obox == 0)).any(1)
        elif comb[i, 1:].sum() > comb[i, 0]:
            nb += int(inpx[i])
        else:
            out += int(inpx[i])
    res["nb"] = nb / tot
    res["out"] = out / tot
    rows = np.nonzero(own)[0]
    res["own_h"] = float((rows.max() - rows.min() + 1) / h) if rows.size else 0.0
    # 横线
    mw = max(2, int(0.3 * w))
    L = win[by0:by1, max(0, bx0 - mw):bx0]
    R = win[by0:by1, bx1:bx1 + mw]
    inrow = (inbox > 0).mean(1)
    lo = L.mean(1) if L.shape[1] else None
    ro = R.mean(1) if R.shape[1] else None
    if lo is None and ro is None:
        return res
    side = lo if ro is None else ro if lo is None else np.minimum(lo, ro)
    hl_all = np.minimum(inrow, side)
    eb = max(1, h // 4)
    res["hline"] = float(max(hl_all[:eb].max(), hl_all[h - eb:].max()))
    isl = hl_all >= 0.6
    best = 0
    for rng, step in ((range(0, eb), 1), (range(h - 1, h - 1 - eb, -1), -1)):
        near = next((j for j in rng if isl[j]), None)
        if near is None:
            continue
        k, j = 0, near
        while 0 <= j < h and isl[j]:
            k += 1
            j += step
        best = max(best, k)
    res["hl_rows"] = best
    return res


def blob_foreign(col_gray: np.ndarray, cells: list[tuple[tuple[int, int], np.ndarray]], thr: int = 128) -> list[float]:
    """按字块归属量邻字墨。`cells`＝本列各字的（字块图贴回列图的左上角 (x0, y0)，字块灰度图），列内从上到下。
    返回每格的 nb_blob＝本格字块里「所在连通块大半归别的格」的墨÷本格墨（伸进本格深过 0.4 字块高的＝两字粘成一块，不算）。"""
    H, W = col_gray.shape
    ink = col_gray < thr
    lab, n = ndimage.label(ink, _ST8)
    areas = np.bincount(lab.ravel(), minlength=n + 1)
    owner = np.zeros((H, W), np.int32)
    geo = []
    for k, ((x0, y0), patch) in enumerate(cells, 1):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        hh, ww = max(0, min(patch.shape[0], H - y0)), max(0, min(patch.shape[1], W - x0))
        if hh and ww:
            sub = owner[y0:y0 + hh, x0:x0 + ww]
            sub[(patch[:hh, :ww] < thr) & ink[y0:y0 + hh, x0:x0 + ww] & (sub == 0)] = k
        geo.append((x0, y0, hh, ww))
    K = len(cells) + 1
    comb = np.bincount((lab.astype(np.int64) * K + owner).ravel(), minlength=(n + 1) * K).reshape(n + 1, K)
    out = []
    for k, (x0, y0, hh, ww) in enumerate(geo, 1):
        tot = int(comb[1:, k].sum())
        if not tot:
            out.append(0.0)
            continue
        own = owner[y0:y0 + hh, x0:x0 + ww] == k
        sl = lab[y0:y0 + hh, x0:x0 + ww]
        nb = 0
        for i in np.nonzero(comb[:, k])[0]:
            if i == 0 or areas[i] < MIN_AREA:
                continue
            mine = int(comb[i, k])
            if mine >= 0.5 * areas[i] or int(comb[i, 1:].sum()) - mine <= mine:
                continue
            rr = np.nonzero((own & (sl == i)).any(1))[0]
            if min(rr.max() + 1, hh - rr.min()) <= 0.4 * hh:
                nb += mine
        out.append(nb / tot)
    return out
