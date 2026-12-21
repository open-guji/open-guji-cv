"""字块里的版框线残渣（T3 带框线，CV2 2026-12-17，用户 12-16 定「在 char_patch 层切掉框线」）。

只改交给识字的字块图（`char_patch`），格框、`bbox_page`、切分产物都不动；缺省关，书层／组层 `cell_shrink.patch_line_erase` 开。

量过的事实（三国志 14、后汉书 18／25 各 ~550 个列端格，v0.11.17/18 包）：seg_screen 的 Fend（列端格内贴边 12 行里有一行墨覆盖 ≥45% 格宽）
绝大多数是字自己的横笔（立、皇、無、等…），真正带版框线进字块的格 ≈0.3–0.4%，而且多是字块上下边几个像素的碎屑／短线，不是整条线。
所以这里只擦「与字身不连通、贴在字块上／下边的扁平细条」，**连着字笔画的一概不动**（宁可留着残渣，不伤笔画）：
- 连通块（8 连通）整块落在字块上边 `edge` 内或下边 `edge` 内（块的外接框贴着字块那一边，到边 ≤ `touch` 行）；
- 块高 ≤ `thick`×字块高（至少 3 行放宽）、宽 ≥ `min_w`×字块宽、扁（宽/高 ≥ `aspect`）；
- 不是字身（面积 < `body`×最大块），且与字身最近距离 ≥ 1 行（连着就是笔画／连笔，不擦）；
- 一个字块里整张只有这种条时（没有字身）不擦——「一」「二」整块是横。
- **整块墨本身是个圈（○ 圈号、断成几段的圈）不擦**（`keep_ring`，缺省开；WYG 12-20 复盘）：圈断成上下弧时，上弧是「脱开、贴上边、扁而细」的条，
  按上面的规则会被当版框线抹掉，剩下半个圈被认成「宋」之类（汉书 21、29 册地理志 ○ 实测放行→待审甚至错字）。
"""
from __future__ import annotations

import numpy as np
from pydantic import BaseModel


class PatchLineEraseParams(BaseModel):
    ink: int = 128
    edge: float = 0.2
    """块的外接框落在字块上／下边这么高（×字块高）以内才算贴边。"""
    touch: int = 3
    """块外接框离字块那一边至多这么多行（碎屑常在边上留 1–2 行白）。"""
    thick: float = 0.08
    """块高上限（×字块高，至少 3 行）。"""
    min_w: float = 0.12
    """块宽下限（×字块宽）：更短的是点，留给 speck_clean。"""
    aspect: float = 2.5
    body: float = 0.2
    """面积 ≥ 此比例×最大块的算字身，不擦。"""
    thin: float = 0.7
    """块的最大内切半径 ≥ 此比例×字身笔画半径（字身墨到白底距离的 75 分位）就不擦：与字笔画一样粗的是字自己脱开的笔画
    （彊、醫、豊里脱开的横），版框残线、邻字笔尖碎屑比笔画细。0＝不看粗细。"""
    gap: float = 2.0
    """与字身最近距离（px）至少这么远才擦（隔着 ≥1 行白）；更近的是连笔。"""
    keep_ring: bool = True
    """整块墨是圈（○）就一点不擦。关掉＝旧行为（会把断开的上／下弧当版框线抹掉）。"""
    ring_aspect: tuple[float, float] = (0.6, 1.7)
    """圈的外接框宽／高范围（○ 近圆；偏扁偏长的不是圈）。"""
    ring_band: float = 0.8
    """圈上墨（椭圆半径比 ρ∈[0.6,1.1]）至少占全部墨这么多。"""
    ring_hole: float = 0.04
    """圈心（ρ<0.4）的墨至多占全部墨这么多（日、口、田、回心里有横竖，不算圈）。"""


def is_ring_like(ink: np.ndarray, p: PatchLineEraseParams) -> bool:
    """整块墨（bool／0-1，已二值）是不是一个圈：外接框近圆，墨几乎都落在椭圆环带上，圈心空。断成几段的圈也算。"""
    ys, xs = np.nonzero(ink)
    if ys.size < 12:
        return False
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    h, w = y1 - y0, x1 - x0
    if h < 6 or w < 6 or not (p.ring_aspect[0] <= w / h <= p.ring_aspect[1]):
        return False
    cy, cx = (y0 + y1) / 2.0, (x0 + x1) / 2.0
    rho = np.hypot((ys + 0.5 - cy) / (h / 2.0), (xs + 0.5 - cx) / (w / 2.0))
    n = float(ys.size)
    return float(((rho >= 0.6) & (rho <= 1.1)).sum()) / n >= p.ring_band and float((rho < 0.4).sum()) / n <= p.ring_hole


def patch_line_mask(gray: np.ndarray, p: PatchLineEraseParams) -> np.ndarray:
    """字块（灰度，白底）→ 要抹白的版框线残渣像素（bool）。"""
    import cv2
    out = np.zeros(gray.shape[:2], bool)
    if gray is None or gray.size == 0 or gray.ndim != 2:
        return out
    h, w = gray.shape
    ink = (gray < p.ink).astype(np.uint8)
    if p.keep_ring and is_ring_like(ink, p):
        return out                        # 整块是圈（○）：断开的上／下弧不是版框线
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n <= 2:
        return out                        # 没有字身以外的块：整块是字（含「一」）
    amax = int(st[1:, 4].max())
    body = {i for i in range(1, n) if st[i, 4] >= p.body * amax}
    bm = np.isin(lab, list(body))
    dist = cv2.distanceTransform((~bm).astype(np.uint8), cv2.DIST_L2, 3)
    thick = max(3.0, p.thick * h)
    rad = cv2.distanceTransform(ink, cv2.DIST_L2, 3) if p.thin > 0 else None
    r_body = float(np.percentile(rad[bm], 75)) if rad is not None else 0.0
    for i in range(1, n):
        if i in body:
            continue
        x, y, bw, bh = (int(v) for v in st[i, :4])
        if bh > thick or bw < p.min_w * w or bw < p.aspect * bh:
            continue
        top = y <= p.touch and y + bh <= p.edge * h
        bot = (h - (y + bh)) <= p.touch and y >= (1 - p.edge) * h
        if not (top or bot):
            continue
        m = lab[y:y + bh, x:x + bw] == i
        if float(dist[y:y + bh, x:x + bw][m].min()) < p.gap:
            continue                      # 贴着字身：是笔画或连笔，不擦
        if rad is not None and float(rad[y:y + bh, x:x + bw][m].max()) >= p.thin * r_body:
            continue                      # 与笔画一样粗：是字脱开的笔画
        out[y:y + bh, x:x + bw] |= m
    return out


def patch_line_erase(gray: np.ndarray, p: PatchLineEraseParams) -> np.ndarray:
    """`patch_line_mask` 的像素抹白（255）；没有要擦的原样返回（同一对象）。"""
    if gray is None or getattr(gray, "size", 0) == 0:
        return gray
    m = patch_line_mask(gray, p)
    if not m.any():
        return gray
    out = gray.copy()
    out[m] = 255
    return out
