"""夹注与大字交界：大字格里其实是并排两个小字（CV 后汉书线 T3，2026-12-19）。

现象：雙行小注段（夹注）的头或尾那一行，被 row_segment 当成一个整宽的大字格（kind=char）——格里是并排两个小字（右行一个、
左行一个），夹注起点早一行或晚一行（后汉书 22:237:1「也｜玄」、04:195:1「男｜嗣」等）。cv 自带的 `jiazhu_net`（小 CNN）判这类格也是
「並排两小字」，但判完不挂上段，因为单格判据量不出缝。本模块只给**几何判据**，供检测与出钉子用，不改切分、不进 Step 指纹。

判据 R1（`pair_in_cell`）：格内墨（二值）按竖直方向投影后，横向恰好分成 2 簇，两簇各占总墨 ≥25%、各宽 ≤0.58 格宽、各高 ≥0.35 格高，
簇间白缝 ≥ `gap_min`（缺省 0.09）格宽，整格墨跨度在 `span`（缺省 0.70–0.93）格宽之间。再要求这个格**紧挨着夹注段**
（上一个或下一个非空格是 jiazhu_a／jiazhu_b；`candidates_in_column`）。

已知误报：**左右结构的大字**（北、八、輅、悌…）左右两半也是两簇、也在段头段尾。几何量不出差别（后汉书 3 例：03:53:4、03:82:8、16:149:4，
缝 0.09–0.10 与真并排小字的 0.09–0.22 重叠），所以只当候选，**必须看叠框图（叠框一律 W−x）再钉**。`strict`（缝 ≥0.12、跨度 ≤0.90）一档
后汉书 13 格全是真错，放宽档另 8 真 3 假。不判字，不看字形。

修法：钉子 `guji seg pin 册:页:列 --kind 槽=jiazhu`（槽号取钉子草稿里的 slot，不是产物的 pos）；写钉后推库、按页 `--from row_segment` 重放。
"""
from __future__ import annotations

import cv2
import numpy as np

GAP_MIN = 0.09
GAP_STRICT = 0.12
SPAN = (0.70, 0.93)
SPAN_STRICT_MAX = 0.90
JIAZHU = ("jiazhu_a", "jiazhu_b")


def binarize(gray: np.ndarray) -> np.ndarray:
    """灰度 → 墨（True＝黑）。Otsu。"""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(gray.astype(np.uint8), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return bw > 0


def _clusters(prof: np.ndarray, min_gap: int) -> list[tuple[int, int]]:
    idx = np.nonzero(prof > 0)[0]
    if len(idx) == 0:
        return []
    out, s, p = [], int(idx[0]), int(idx[0])
    for i in idx[1:]:
        if i - p > min_gap:
            out.append((s, p))
            s = int(i)
        p = int(i)
    out.append((s, p))
    return out


def _extent(a: np.ndarray) -> int:
    nz = np.nonzero(a > 0)[0]
    return int(nz.max() - nz.min() + 1) if len(nz) else 0


def pair_in_cell(ink: np.ndarray, x0: float, y0: float, x1: float, y1: float, *,
                 gap_min: float = GAP_MIN, span: tuple[float, float] = SPAN,
                 strip_divider: bool = False) -> dict | None:
    """格框（图像坐标，左上原点）里是不是并排两个小字。是 → 量值字典（`strict` 标是否过严格档），否 → None。
    `strip_divider=True` 时先抹掉满高细竖界行（col_cov≥0.72，如康熙殿本每列正中细界行），再找左右两簇白缝。"""
    sub = ink[int(y0):int(y1), int(x0):int(x1)]
    h, w = sub.shape
    if h < 20 or w < 20:
        return None
    m = int(w * 0.03)
    sub = sub[:, m:w - m]
    if strip_divider:
        col_cov = sub.mean(axis=0)
        div = col_cov >= 0.72
        if div.any():
            sub = sub.copy()
            sub[:, div] = False
    colp = sub.sum(axis=0)
    if colp.sum() == 0:
        return None
    cl = [c for c in _clusters(colp, max(2, int(w * 0.04))) if colp[c[0]:c[1] + 1].sum() >= 0.05 * colp.sum()]
    if len(cl) != 2:
        return None
    (a0, a1), (b0, b1) = cl
    wa, wb = a1 - a0 + 1, b1 - b0 + 1
    gap = (b0 - a1 - 1) / w
    tot = colp.sum()
    ia, ib = colp[a0:a1 + 1].sum() / tot, colp[b0:b1 + 1].sum() / tot
    sp = (b1 - a0 + 1) / w
    ha = _extent(sub[:, a0:a1 + 1].sum(axis=1)) / h
    hb = _extent(sub[:, b0:b1 + 1].sum(axis=1)) / h
    ok = (wa <= 0.58 * w and wb <= 0.58 * w and gap >= gap_min and ia >= .25 and ib >= .25
          and ha >= .35 and hb >= .35 and span[0] <= sp <= span[1])
    if not ok:
        return None
    return dict(wa=round(wa / w, 2), wb=round(wb / w, 2), gap=round(gap, 2), ia=round(float(ia), 2), ib=round(float(ib), 2),
                ha=round(ha, 2), hb=round(hb, 2), span=round(sp, 2),
                strict=bool(gap >= GAP_STRICT and sp <= SPAN_STRICT_MAX))


def cell_box(cell: dict, page_w: float) -> tuple[float, float, float, float]:
    """row_segment 产物格的 `quad_page`（x＝离右缘的距离）→ 图像坐标 (x0, y0, x1, y1)，叠图一律 W−x。"""
    q = cell["quad_page"]
    xs = [page_w - p[0] for p in q]
    ys = [p[1] for p in q]
    return min(xs), min(ys), max(xs), max(ys)


def near_jiazhu(cells: list[dict], i: int) -> bool:
    """`cells`（按 order 排）第 i 格的上一个或下一个**非空格**是不是夹注半格。"""
    for step in (-1, 1):
        j = i + step
        while 0 <= j < len(cells) and cells[j]["kind"] == "blank":
            j += step
        if 0 <= j < len(cells) and cells[j]["kind"] in JIAZHU:
            return True
    return False


def candidates_in_column(cells: list[dict], ink: np.ndarray, page_w: float, **kw) -> list[dict]:
    """一列的候选：kind=char、紧挨夹注段、`pair_in_cell` 过。`cells` 是产物 `columns[i]['cells']`。"""
    cs = sorted(cells, key=lambda c: c.get("order", 0))
    out = []
    for i, c in enumerate(cs):
        if c["kind"] != "char" or not near_jiazhu(cs, i):
            continue
        r = pair_in_cell(ink, *cell_box(c, page_w), **kw)
        if r:
            out.append(dict(pos=c["pos"], order=c.get("order"), **r))
    return out
