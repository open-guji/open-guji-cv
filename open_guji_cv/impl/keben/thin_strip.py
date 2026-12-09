"""笔画分离字被切成细条的后处理（`row_segment.thin_strip_fix`，缺省关）。

「二」「三」这类字的几道横画之间的空隙（16–18px）比字与字之间的空隙（12px）还宽，格线落在笔画间隙、不是字间隙：
一格只含前一两笔（高不到半个字距），下一格含最后一笔加后一个字。只挪格线、不增减格：

1. 同列正文字格（kind=char、无 sub）按格高取中位数 `med`；
2. 相邻两格（格号连着、缝不超过半个字高；上 a、下 b）里有一格矮于 `thin_frac×med`，才试；
3. 在 a 顶到 b 底的范围内找「整行几乎无墨」的空行段（候选落缝），换到别的缝上之后
   - 矮格抬到 ≥ `MIN_FRAC×med`，另一格也 ≥ `MIN_FRAC×med`；
   - 两格高与 med 的偏差之和比原来降到原来的 `GAIN` 倍以内
   才挪；多个候选取偏差和最小的。

只挪 y，两格 x 取并集（细条的 x 窄，挪后字宽不够，下游 cell_shrink 按框内墨收）。不碰人钉格、`blank`、雙行小注半格。
"""
from __future__ import annotations

import statistics

import numpy as np

#: 判据一改就加一：只让开了 `thin_strip_fix` 的书判过期（模块不进 code_deps，同 big_head_rev）。
THIN_STRIP_REV = 1
THIN_FRAC = 0.43     # 矮格门槛：< 0.43×列内字格高中位数（汉书 01 四例：笔画细条 0.14–0.41，真「二」0.46 不动）
MIN_FRAC = 0.4       # 挪后两格都不得矮于 0.4×med（真「二」只有字高的一半多）
GAIN = 0.85          # 偏差和要降到原来的 0.85 倍以内
BLANK_FRAC = 0.015   # 空行：行内墨点数 ≤ 此比例×宽（至少 1）
MIN_RUN = 3          # 空行段至少这么多行


def _runs(blank: np.ndarray):
    """bool 数组里连续 True 的 [lo, hi)。"""
    out, i, n = [], 0, len(blank)
    while i < n:
        if blank[i]:
            j = i
            while j < n and blank[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def shift_boundaries(cells, img, ink_threshold: int = 128, thin_frac: float = THIN_FRAC):
    """返回 (新格表 [(下标, y0, y1, x0, x1)] 的改动, 日志)。cells：按 y 排序的正文字格对象（有 y0 y1 x0 x1 slot）。

    纯函数：不改入参。img：列图（灰度）。"""
    body = sorted(cells, key=lambda c: c.y0)
    hs = [c.y1 - c.y0 for c in body]
    if len(body) < 3 or img is None:
        return {}, []
    med = statistics.median(hs)
    new: dict[int, list[float]] = {}     # slot → [y0, y1, x0, x1]
    log: list[str] = []
    H, W = img.shape[:2]
    used: set[int] = set()
    for k in range(len(body) - 1):
        a, b = body[k], body[k + 1]
        if a.slot in used or b.slot in used:
            continue
        ha, hb = a.y1 - a.y0, b.y1 - b.y0
        if b.slot != a.slot + 1 or b.y0 - a.y1 > 0.5 * med:
            continue                         # 中间隔着空格／跳号：不是同一个字的笔画
        if min(ha, hb) >= thin_frac * med:
            continue
        x0, x1 = min(a.x0, b.x0), max(a.x1, b.x1)
        ya, yb = int(round(a.y0)), int(round(b.y1))
        if ya < 0 or yb > H or yb - ya < 8:
            continue
        xa, xb = max(0, int(round(x0))), min(W, int(round(x1)))
        if xb - xa < 8:
            continue
        ink = (img[ya:yb, xa:xb] < ink_threshold).sum(axis=1)
        blank = ink <= max(1, BLANK_FRAC * (xb - xa))
        old = abs(ha - med) + abs(hb - med)
        best = None
        for lo, hi in _runs(blank):
            if hi - lo < MIN_RUN or lo == 0 or hi == len(blank):
                continue
            ca, cb = ya + lo, ya + hi            # 上格收到 ca，下格从 cb 起
            if abs(ca - a.y1) <= 3 and abs(cb - b.y0) <= 3:
                continue                         # 就是现在这条缝
            na, nb = ca - a.y0, b.y1 - cb
            if na < MIN_FRAC * med or nb < MIN_FRAC * med:
                continue
            score = abs(na - med) + abs(nb - med)
            if score < GAIN * old and (best is None or score < best[0]):
                best = (score, ca, cb)
        if best is None:
            continue
        _, ca, cb = best
        new[a.slot] = [a.y0, float(ca), x0, x1]
        new[b.slot] = [float(cb), b.y1, b.x0, b.x1]
        used.update((a.slot, b.slot))
        log.append(f"thin_strip_fix：slot {a.slot}｜{b.slot} 缝 {a.y1:.0f}/{b.y0:.0f} → {ca}/{cb}（高 {ha:.0f}/{hb:.0f} → {ca - a.y0:.0f}/{b.y1 - cb:.0f}，列中位 {med:.0f}）")
    return new, log
