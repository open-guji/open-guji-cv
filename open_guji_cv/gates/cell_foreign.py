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
左右沿切在字里（`side_clip`，CV2 2026-12-03，ZM 报的殿本 43 册 p1 第 9 列）：卷首大印把竖线拟合带偏，列窗斜了，下 6 格只框住
字的右半边。上面几条量的都是框**里**带进了什么，这种「框外还留着半个字」的看不出。量法：框的左／右沿上，框里框外同一行都贴着
沿有墨（笔画被沿切断）的那些行，顺着框外的连通块数墨，÷框内墨。往外只看半个框宽。下面几样不是「留在外面的半个字」，先扣掉
（12-04 按 Book 扫史記 42 册、全唐文 60 册、脉经册 1 的 81 格命中逐格看图改的：真截半 30 格，其余 51 格是这几样）：
竖线（界行、版框：那一列在框上方、下方各半格高的窗里都有六成以上的行有墨；列首尾的格看本格这一段六成以上有墨且往一头接着走；
斜的、断续的细线另由 `_thin_lines` 按「细而长」认）到线为止；横线行（上下版框、栏线被吃进框里，从左右沿穿出去：框里这一行
八成以上是墨、框外两侧也是）不算被沿切断的笔画；落在别的字框里的墨（同列别的格、邻列的格）是别的字的；框外连着的是实心大块
（鱼尾、版框角，方窗里墨占七成以上）整侧不算；朝着同列另一个框的那一侧不量（雙行小注左右两行本来就挨着）。阈值 0.3。
出口闸里人钉的格（框是人定的、不收缩）、大印下的格（印文碎墨到处压沿）不量。殿本 16 册 11-28 旧包与脉经第 2 册的数字见
`CutGateParams.side_clip_min`。
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

MIN_AREA = 30
_ST8 = np.ones((3, 3), bool)
#: `side_clip` 的量法常数：贴沿探多宽（页宽的百分比，至少 2px）、往框外看多宽（×框宽）、竖线判据（框上方、下方各半格高的
#: 窗里，这一列有墨的行占比都 ≥ `SIDE_LINE_FRAC`：线上下都接着往外走，字的笔画不会；列首尾的格线到版框就断，改看本格这一段
#: 有墨的行占比 ≥ `SIDE_LINE_MID` 且至少往一头接着走）。横线行＝框里、框外两侧这一行的墨占比都 ≥ `SIDE_HLINE_FRAC`（0.6 时
#: 雙行小注里字的长横连着邻行的墨也会算进去，殿本 35:165:8「內閣中書方」那一列因此少一格、掉了列旗），框外一侧只看到第一条
#: 墨占比 ≥ `SIDE_LINE_COL` 的竖列为止（首末列的格，横线到竖版框就完了）
SIDE_PROBE_PCT = 0.16
SIDE_REACH = 0.5
SIDE_LINE_FRAC = 0.6
SIDE_LINE_MID = 0.6
SIDE_LINE_COL = 0.85
SIDE_HLINE_FRAC = 0.8
#: 细竖线（`_thin_lines`）：横向最宽多少算细（页宽的百分比）、竖向断口补多长（×框高）、连起来至少多长才算线（×框高）
SIDE_LINE_THICK_PCT = 0.25
SIDE_LINE_RUN = 0.1
SIDE_LINE_GAP = 0.25
SIDE_LINE_LEN = 1.5
#: 朝着同列另一个框的那一侧不量：两框上下重叠 ≥ 它×矮的那个框高才算「另一个框在这一侧」
SIDE_SIBLING_OVERLAP = 0.3
#: 框外连着的那片墨里有实心大块（边长＝页宽这个百分比的方窗里墨占比 ≥ `SIDE_BLOCK_FILL`；抖动成网点的黑块腐蚀不剩，所以看
#: 占比不看腐蚀）→ 是鱼尾、版框角、墨块，不是字，这一侧记 0。笔画粗的字方窗里最多五六成
SIDE_BLOCK_PCT = 1.6
SIDE_BLOCK_FILL = 0.7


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


def seam_band_rows(gray: np.ndarray, thr: int, y_lo: float, y_hi: float, frac: float = 0.7, pad: int = 1,
                   margin_pct: float = 4.0, low: float = 0.3, gap: int = 8) -> np.ndarray | None:
    """整页横向通栏黑带的行掩码（长度＝页高；`seam_band_erase`）：行上 `margin_pct`% 到 `100-margin_pct`% 这一段墨占比 ≥ `frac`，
    且行在 [y_lo, y_hi]（所有字框的上下范围）之内——版框上下横线在这个范围之外不动。前后各扩 `pad` 行。没有返回 None。"""
    H, W = gray.shape
    a, b = int(W * margin_pct / 100.0), int(W * (1 - margin_pct / 100.0))
    if b - a < 8:
        return None
    y0, y1 = max(0, int(y_lo)), min(H, int(y_hi))
    if y1 - y0 < 2:
        return None
    frac_row = (gray[y0:y1, a:b] < thr).mean(1)
    seed = frac_row >= frac
    if not seed.any():
        return None
    # 滞回：缝常是几条粗细不一的带夹着残缺行（中缝处断开、只有五六成），把与种子行相隔 ≤ gap 行、墨占比 ≥ low 的行并进来
    # （文字行本身很少有连成一片 ≥ low 的横向墨，且必须靠着一条 ≥ frac 的通栏行才收）
    cand = frac_row >= low
    hit = seed.copy()
    n = len(frac_row)
    for i in np.nonzero(seed)[0]:
        for step in (-1, 1):
            j, miss = i + step, 0
            while 0 <= j < n and miss <= gap:
                if cand[j]:
                    hit[j] = True
                    miss = 0
                else:
                    miss += 1
                j += step
    if pad > 0:
        k = np.ones(2 * pad + 1, np.uint8)
        hit = np.convolve(hit.astype(np.uint8), k, "same") > 0
    out = np.zeros(H, bool)
    out[y0:y1] = hit
    return out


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


def edge_ink(gray: np.ndarray, box, ring: int, thr: int = 128) -> tuple[float, float]:
    """框上沿外、下沿外各 `ring` px 宽的条带（宽同框）里的墨占比 (上, 下)；页顶／页底外的一侧记 0。
    字被框边切开时，被切掉的那截笔画紧贴着框沿，条带里墨多（QTW 12-11 随机抽样看图：框偏／大字只框一部分 21 格，上下沿 ≥0.12 抓 16 格）。"""
    x0, y0, x1, y1 = box
    H, W = gray.shape[:2]
    xa, xb = max(0, x0), min(W, x1)
    if xb <= xa:
        return 0.0, 0.0
    ink = gray < thr
    up = float(ink[max(0, y0 - ring):y0, xa:xb].mean()) if y0 > 0 and y0 - ring < y0 else 0.0
    dn = float(ink[y1:min(H, y1 + ring), xa:xb].mean()) if y1 < H else 0.0
    return up, dn


def ring_ink(gray: np.ndarray, box, ring: int, thr: int = 128) -> float:
    """框外一圈（宽 `ring` px，贴着框的四边外侧）里墨点占环面积的比例（出页面的部分不算）。`cell_aspect_ring` 用。"""
    x0, y0, x1, y1 = box
    H, W = gray.shape[:2]
    a0, b0, a1, b1 = max(0, x0 - ring), max(0, y0 - ring), min(W, x1 + ring), min(H, y1 + ring)
    if a1 <= a0 or b1 <= b0:
        return 0.0
    ink = gray[b0:b1, a0:a1] < thr
    m = np.ones(ink.shape, bool)
    ix0, iy0, ix1, iy1 = max(a0, x0) - a0, max(b0, y0) - b0, min(a1, x1) - a0, min(b1, y1) - b0
    if ix1 > ix0 and iy1 > iy0:
        m[iy0:iy1, ix0:ix1] = False
    n = int(m.sum())
    return float((ink & m).sum()) / n if n else 0.0


def ring_connected_ink(gray: np.ndarray, box, ring: int, thr: int = 128, erase: np.ndarray | None = None) -> int:
    """框外一圈（宽 `ring` px）里**与框内笔画连通**的墨点数（8 连通，按原图连；`erase`＝已被折线抹掉的框内像素，不算框内笔画）。
    框里的字被框边切断、或字与邻字／栏线粘着时，笔画会穿过框边伸进圈里，这个数大；邻字、栏线只是挨着框、没碰到本框笔画的，圈里有墨也不计（0）。
    `cut_gate.quality_hold_ring_min` 用：质量模型拦下的格，圈里没有连通墨＝框完整套住了自己的连通块，不是越框。"""
    x0, y0, x1, y1 = box
    H, W = gray.shape[:2]
    a0, b0, a1, b1 = max(0, x0 - ring), max(0, y0 - ring), min(W, x1 + ring), min(H, y1 + ring)
    if a1 <= a0 or b1 <= b0:
        return 0
    ink = gray[b0:b1, a0:a1] < thr
    inside = np.zeros(ink.shape, bool)
    ix0, iy0, ix1, iy1 = max(a0, x0) - a0, max(b0, y0) - b0, min(a1, x1) - a0, min(b1, y1) - b0
    if ix1 <= ix0 or iy1 <= iy0:
        return 0
    inside[iy0:iy1, ix0:ix1] = True
    core = ink & inside
    if erase is not None and erase.shape == (y1 - y0, x1 - x0) and x0 >= a0 and y0 >= b0:
        core[iy0:iy1, ix0:ix1] &= ~erase[: iy1 - iy0, : ix1 - ix0]
    if not core.any():
        return 0
    lab, _ = ndimage.label(ink, _ST8)
    ids = np.unique(lab[core])
    ids = ids[ids > 0]
    return int((np.isin(lab, ids) & ~inside).sum())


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


def _thin_lines(gray: np.ndarray, win, sgn: int, thr: int, thin: int, gap: int) -> np.ndarray:
    """框外那一条（`win`＝页坐标 x0,y0,x1,y1；返回同高同宽、已按 `sgn` 翻成「第 0 列贴框沿」）里属于细竖线的像素。
    细竖线＝横向不超过 `thin` 宽的墨，竖向补上 `gap` 以内的断口后，连成一条比本格高 `SIDE_LINE_LEN` 倍还长的：界行、细版框
    （斜的、断续的、被字的笔画搭上的都算）。字的竖笔再长也不出本格多少，够不到这个长度。"""
    H = gray.shape[0]
    lo, y0, hi, y1 = win
    h = y1 - y0
    ext = int(SIDE_LINE_LEN * h)
    ya, yb = max(0, y0 - ext), min(H, y1 + ext)
    ink = gray[ya:yb, lo:hi] < thr
    if sgn < 0:
        ink = ink[:, ::-1]
    narrow = ink & ~ndimage.binary_opening(ink, np.ones((1, thin + 1), bool))
    narrow = ndimage.binary_opening(narrow, np.ones((max(3, int(SIDE_LINE_RUN * h)), 1), bool))   # 只留竖着走的（横笔的边、笔尖不要）
    pad = np.pad(narrow, ((gap, gap), (0, 0)))
    joined = ndimage.binary_closing(pad, np.ones((gap, 1), bool))[gap:-gap]
    lab, n = ndimage.label(joined, _ST8)
    out = np.zeros_like(ink)
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        if sl is not None and sl[0].stop - sl[0].start >= SIDE_LINE_LEN * h:
            out |= lab == k
    if out.any():
        out = ndimage.binary_dilation(out, np.ones((1, 3), bool)) & ink
    return out[y0 - ya:y1 - ya]


def side_clip(gray: np.ndarray, box, col_boxes, own_i: int, thr: int = 128, others=None) -> tuple[float, float]:
    """一格左、右沿被切在字里的程度（模块头「左右沿切在字里」）：框外与压在沿上的笔画连成一块的墨 ÷ 框内墨，左右各一个数。
    `box`、`col_boxes` 是左上原点整数框；`own_i` 是本格在 `col_boxes` 里的下标；`others`＝本页别的列的字框（落在别的框里的墨
    是别的字的，不算本格留在外面的半个字；不给就只扣本列别的格）。沿上没有被切断的笔画＝0。"""
    H, W = gray.shape
    x0, y0, x1, y1 = box
    x0, x1, y0, y1 = max(0, x0), min(W, x1), max(0, y0), min(H, y1)
    w, h = x1 - x0, y1 - y0
    if w < 2 or h < 2:
        return 0.0, 0.0
    inbox = gray[y0:y1, x0:x1] < thr
    own = int(inbox.sum())
    if own < MIN_AREA:
        return 0.0, 0.0
    probe = max(2, int(round(SIDE_PROBE_PCT / 100.0 * W)))
    reach = max(probe + 1, int(SIDE_REACH * w))
    thin = max(3, int(round(SIDE_LINE_THICK_PCT / 100.0 * W)))
    gap = max(3, int(round(SIDE_LINE_GAP * h))) | 1
    cx = 0.5 * (x0 + x1)
    ya, yb = max(0, y0 - h // 2), min(H, y1 + h // 2)
    kb = max(3, int(round(SIDE_BLOCK_PCT / 100.0 * W)) | 1)
    # 横线行：框里这一行八成以上是墨、框外左右两边也都是（上下版框、栏线被吃进框里，线从左右沿穿出去）。这些行不算「笔画被沿切断」。
    # 框外一侧只看到竖版框为止（首末列的格，横线到竖框就完了），竖框贴着框沿的那一侧不看
    def fill(a):
        return ndimage.maximum_filter1d(a, 3, axis=0).mean(1)

    def outside(a):
        v = np.nonzero(a.mean(0) >= SIDE_LINE_COL)[0] if a.shape[1] else np.zeros(0, int)
        a = a[:, :int(v[0])] if v.size else a
        return fill(a) if a.shape[1] >= probe else np.ones(h)

    lo_l, hi_r = max(0, x0 - reach), min(W, x1 + reach)
    hrow = ((fill(inbox) >= SIDE_HLINE_FRAC) & (outside((gray[y0:y1, lo_l:x0] < thr)[:, ::-1]) >= SIDE_HLINE_FRAC)
            & (outside(gray[y0:y1, x1:hi_r] < thr) >= SIDE_HLINE_FRAC))
    if hrow.any():
        hrow = ndimage.binary_dilation(hrow, iterations=2)
    rest = [b for j, b in enumerate(col_boxes) if j != own_i] + list(others or [])
    out = []
    for sgn in (-1, 1):
        sib = False
        for j, (a0, b0, a1, b1) in enumerate(col_boxes):
            if j == own_i or (0.5 * (a0 + a1) - cx) * sgn <= 0:
                continue
            if min(y1, b1) - max(y0, b0) >= SIDE_SIBLING_OVERLAP * max(1, min(h, b1 - b0)):
                sib = True
                break
        lo, hi = (max(0, x0 - reach), x0) if sgn < 0 else (x1, min(W, x1 + reach))
        if sib or hi - lo <= probe:
            out.append(0.0)
            continue
        # 框外那一条，统一成「第 0 列贴着框沿、往外数」
        tall = gray[ya:yb, lo:hi] < thr
        if sgn < 0:
            tall = tall[:, ::-1]
        strip = tall[y0 - ya:y1 - ya].copy()
        # 竖线一：框上方、下方的窗里都接着走；或者本格这一段几乎通高、又至少往一头接着走（列首尾的格，线到版框就断了）
        up, dn = tall[:y0 - ya], tall[y1 - ya:]
        fu = up.mean(0) if up.shape[0] >= 2 else np.zeros(tall.shape[1])
        fd = dn.mean(0) if dn.shape[0] >= 2 else np.zeros(tall.shape[1])
        through = (fu >= SIDE_LINE_FRAC) | (fd >= SIDE_LINE_FRAC)
        line = np.nonzero(((fu >= SIDE_LINE_FRAC) & (fd >= SIDE_LINE_FRAC)) | ((strip.mean(0) >= SIDE_LINE_MID) & through))[0]
        if line.size:
            strip = strip[:, :int(line[0])]
        if strip.shape[1] <= probe:
            out.append(0.0)
            continue
        strip[hrow] = False
        strip &= ~_thin_lines(gray, (lo, y0, hi, y1), sgn, thr, thin, gap)[:, :strip.shape[1]]
        for a0, b0, a1, b1 in rest:                       # 别的字框里的墨是别的字的
            r0, r1 = max(b0, y0) - y0, min(b1, y1) - y0
            c0, c1 = (x0 - a1, x0 - a0) if sgn < 0 else (a0 - x1, a1 - x1)
            c0, c1 = max(0, c0), min(strip.shape[1], c1)
            if r1 > r0 and c1 > c0:
                strip[r0:r1, c0:c1] = False
        inner = inbox[:, :probe] if sgn < 0 else inbox[:, w - probe:]
        cross = inner.any(1) & strip[:, :probe].any(1) & ~hrow
        if not cross.any():
            out.append(0.0)
            continue
        lab, n = ndimage.label(strip, _ST8)
        ids = np.unique(lab[:, :probe][cross])
        ids = ids[ids > 0]
        ext = np.isin(lab, ids) if ids.size else None
        # 实心大块（鱼尾、版框角；抖动成网点的黑块腐蚀不剩，改看方窗里的墨占比）
        if ext is None or ndimage.uniform_filter(ext.astype(np.float32), kb, mode="constant").max() >= SIDE_BLOCK_FILL:
            out.append(0.0)
            continue
        out.append(float(ext.sum()) / own)
    return out[0], out[1]
