"""字头大字并格：字典类刻本里「占 2 个小字行×整列宽」的大字（字头、圈注的「增」、笔画数圈字）不落在小字格网上，被等距小字格网劈成上下两半，
把它压住的相邻整宽 char 格并回一个格。

起因（2026-12-07，KX 康熙字典，GM1）：殿本康熙字典每大列注文是双行小字各 24 字，字头大字占 2 小字行×整列宽。按小字
`chars_per_line` 24、`period_prior` 92 切后注文每格一字切得准，但字头大字被劈成两半。

两步（只看图，不认识任何一套书；纯函数、不读全局状态）：
1. `detect_heads`：整列找大字——笔画连通块横跨中缝（左缘 <45% 窗宽、右缘 >55%，宽 ≥15px、面积 ≥60、高 ≤2.2 格高）纵向连成段，断成上下
   两截的并；段两头紧挨着的居中单行小字（字身宽不过窗宽 50% 的块（只看窗中间 70%），按白缝切）去掉，全段都是这样的丢；段高 ≥0.9 格高；高宽比（高/中间 70% 里的墨宽）>1.6 的丢（上下叠的小字）；横向开运算（1×11，抹书名括线）后中缝 35–65% 有白缝通到底的是括线连起来的两行小注，丢；字身宽不到窗宽
   55% 的是居中小字，丢。判据来自 KX 的原型（书仓 988mhdsvsz `tools/head_proto/head_detect_cc.py`）。
2. `assign_heads`：把大字区间对到格——压住的格（重叠 ≥ 半格或格中心在大字上下 0.25 格内）必须全是整宽 char 格、连着、2–3 个，才并。
   新格上下沿按墨定，不锁小字格网。

v1（两两配对相邻整宽格、看并起来的墨外接框，整册 v03 抽样 76%）已被替掉：它把两行小注、印章空格并成「大字」，字头不落格网时框还偏半格。
KX 对账 v03 整册 88 页：v1 并 498 个、v2 并 372 个，原型 392 个；v2 随机抽 50 个看图 49 个对。
"""
from __future__ import annotations

import math

import numpy as np

#: 判据（`detect_heads`、`assign_heads`）一改就升这个号：开了 `row_segment.big_head` 的书进参数指纹、判过期，没开的书不受影响。
BIG_HEAD_REV = 4


# ── v2（2026-12-07，KX 整册对账：v1 两两配对 76%、原型 88%）：先在整列找大字，再对到格 ──────────────────────
# 判据来自 KX 的原型 `head_detect_cc`（书仓 988mhdsvsz `tools/head_proto/`，v03 看图核过）：
# 笔画连通块横跨中缝（左缘 <45% 窗宽、右缘 >55%，宽 ≥15px、面积 ≥60、高 ≤2.2 格高）纵向连成段，断成上下两截的并；
# 段高 ≥0.9 格高；横向开运算（1×11，抹书名括线）后中缝 35–65% 有白缝通到底的是括线连起来的两行小注，丢；字身宽不到窗宽 55% 的是居中小字，丢。


def detect_heads(ink: np.ndarray, x_lo: int, x_hi: int, y_lo: int, y_hi: int, period: float, *,
                 min_w_frac: float = 0.55, max_cc_rows: float = 2.2, row_w_frac: float = 0.5, max_aspect: float = 1.6) -> list[tuple[int, int]]:
    """整列二值墨里的大字纵向区间 [(a, b)]（列图 y，b 含）。`ink`＝True 为墨；窗 [x_lo,x_hi)×[y_lo,y_hi)（呼叫方已避开上下版框）。"""
    import cv2

    if y_hi - y_lo < 3 * period or x_hi - x_lo < 60:
        return []
    sub = np.ascontiguousarray(ink[y_lo:y_hi, x_lo:x_hi].astype(np.uint8))
    h, w = sub.shape
    n, _lab, st, _ = cv2.connectedComponentsWithStats(sub, connectivity=8)
    hit = np.zeros(h, bool)
    for i in range(1, n):
        cx, cy, cw, ch, area = st[i]
        if cw < 15 or area < 60:                 # 细竖线（书名括线）、噪点
            continue
        if ch < 14 and cw > 0.7 * w:             # 横贯的细横线（版框、界行残段）
            continue
        if cx < 0.45 * w and cx + cw > 0.55 * w:
            if ch > max_cc_rows * period:        # 太高的是括线连成的框
                continue
            hit[cy:cy + ch] = True
    segs: list[list[int]] = []
    for y in np.flatnonzero(hit):
        if segs and y - segs[-1][1] <= int(period * 0.12):
            segs[-1][1] = int(y)
        else:
            segs.append([int(y), int(y)])
    merged: list[list[int]] = []
    for a, b in segs:                            # 一个大字断成上下两截：合起来不超过 2 格高就并
        if (merged and (b - merged[-1][0]) <= 2.0 * period and (merged[-1][1] - merged[-1][0]) < 1.4 * period
                and (b - a) < 1.4 * period):
            merged[-1][1] = b
        else:
            merged.append([a, b])
    opened = cv2.morphologyEx(sub, cv2.MORPH_OPEN, np.ones((1, 11), np.uint8))
    out: list[tuple[int, int]] = []
    for a, b in merged:
        # 段两头紧挨着的居中单行小字（大字下的「古」「文」）：按白缝（≥4 行全白）把段切成块，没有一行字身宽过 `row_w_frac`×窗宽的块不要；
        # 头尾去掉这样的块后才算段高。居中单行小字上下叠几个、整段都是窄块的，整段丢。
        lo_c, hi_c = int(w * 0.15), int(w * 0.85)          # 只看中间 70%：两侧的书名括线、界行残段不算
        rs = sub[a:b + 1, lo_c:hi_c]
        spread = np.array([(np.flatnonzero(r)[-1] - np.flatnonzero(r)[0]) / w if r.any() else 0.0 for r in rs])
        blank = spread == 0
        blocks: list[tuple[int, int]] = []
        i0 = None
        gap = 0
        for r_, bl in enumerate(blank):
            if not bl:
                if i0 is None:
                    i0 = r_
                gap = 0
                last = r_
            elif i0 is not None:
                gap += 1
                if gap >= 4:
                    blocks.append((i0, last))
                    i0 = None
        if i0 is not None:
            blocks.append((i0, last))
        keep = [(x, y) for x, y in blocks if spread[x:y + 1].max() >= row_w_frac]
        if not keep:
            continue
        a, b = a + keep[0][0], a + keep[-1][1]
        if b - a < period * 0.9:
            continue
        xs_ = np.flatnonzero(sub[a:b + 1, int(w * 0.15):int(w * 0.85)].any(axis=0))
        if len(xs_) == 0 or (b - a + 1) > max_aspect * (xs_[-1] - xs_[0] + 1):   # 大字近似方；又高又窄的是上下叠的小字（整页小字的括线框页）
            continue
        prof = opened[a:b + 1].sum(axis=0)
        if prof[int(w * 0.35):int(w * 0.65)].min() == 0:
            continue
        ci = np.flatnonzero(prof > 0)
        if len(ci) == 0 or (ci[-1] - ci[0]) < min_w_frac * w:
            continue
        out.append((y_lo + a, y_lo + b))
    return out


def assign_heads(heads: list[tuple[int, int]], spans: list[tuple[float, float, bool]], period: float, *,
                 min_overlap: float = 0.5, center_tol: float = 0.25, max_cells: int = 3, pad: int = 3) -> list[tuple[list[int], int, int]]:
    """把大字区间对到格上。`spans`＝全列非空白格自上而下的 (y0, y1, 是否可并)（可并＝整宽 char 格）。

    一个大字：与它纵向重叠 ≥ `min_overlap`×格高、或格中心落在 [a−`center_tol`×格高, b+`center_tol`×格高] 里的格归它
    （字头不落小字格网，常有一格只被压住一半）；这些格必须全是可并格、连着、2…`max_cells` 个，否则放弃（多半是小注误报）。
    返回 [(格下标表, 新 y0, 新 y1)]：新区间按墨边定（上下各留 `pad`px），不锁小字格网，但不越出这些格的并集上下各半格；
    被压到的邻格让位由呼叫方做。
    """
    out: list[tuple[list[int], int, int]] = []
    used: set[int] = set()
    for a, b in heads:
        idx = [i for i, (y0, y1, _ok) in enumerate(spans)
               if min(b, y1) - max(a, y0) >= min_overlap * (y1 - y0)
               or a - center_tol * period <= (y0 + y1) / 2 <= b + center_tol * period]
        if len(idx) < 2 or len(idx) > max_cells or idx != list(range(idx[0], idx[-1] + 1)):
            continue
        if any(i in used or not spans[i][2] for i in idx):
            continue
        lo, hi = spans[idx[0]][0] - 0.5 * period, spans[idx[-1]][1] + 0.5 * period
        used.update(idx)
        out.append((idx, int(round(max(a - pad, lo))), int(round(min(b + pad, hi)))))
    return out


def _pair_box(ink, spans, i, j, x_lo, x_hi, period, min_w_frac, max_aspect, max_rows, min_ink, pad):
    """格 i、j（相邻）并起来是不是一个大字：是返回 (|ln 高宽比|, 新 y0, 新 y1)，否则 None。
    墨只取跨过两格中缝的那一块（上下 ≥4 行全白就断开），紧贴的夹注小字（「古」「文」）不算进大字的高。"""
    (a0, a1, _), (b0, b1, _) = spans[i], spans[j]
    if b1 - a0 > max_rows * period:
        return None
    w = x_hi - x_lo
    lo_c, hi_c = x_lo + int(w * 0.15), x_lo + int(w * 0.85)
    y0, y1 = int(a0), int(b1)
    reg = ink[y0:y1, lo_c:hi_c]
    rows = reg.any(axis=1)
    mid = int(a1) - y0
    if not rows[max(0, mid - 6):mid + 6].any():
        return None                                  # 中缝附近一点墨也没有：两个独立的字
    top = mid
    gap = 0
    for y in range(mid, -1, -1):                      # 往上找块的上沿
        if rows[y]:
            top, gap = y, 0
        else:
            gap += 1
            if gap >= 4:
                break
    bot = mid
    gap = 0
    for y in range(mid, len(rows)):
        if rows[y]:
            bot, gap = y, 0
        else:
            gap += 1
            if gap >= 4:
                break
    blk = reg[top:bot + 1]
    cut = max(0, min(len(blk), mid - top))
    if blk[:cut].sum() < min_ink or blk[cut:].sum() < min_ink:
        return None
    xs = np.flatnonzero(blk.any(axis=0))
    ew, eh = xs[-1] - xs[0] + 1, bot - top + 1
    if ew < min_w_frac * w or eh > max_aspect * ew or eh < 0.9 * period:
        return None
    return abs(math.log(eh / ew)), int(max(a0 - 0.5 * period, y0 + top - pad)), int(min(b1 + 0.5 * period, y0 + bot + pad))


def pair_runs(ink: np.ndarray, spans: list[tuple[float, float, bool]], used: set[int], x_lo: int, x_hi: int, period: float, *,
              min_w_frac: float = 0.4, max_aspect: float = 1.6, max_rows: float = 2.5, min_ink: int = 150,
              pad: int = 3) -> list[tuple[list[int], int, int]]:
    """探测没找到、但格网已把它劈成两半的大字：连着的整宽 char 格（前后都不是可并格，或列端）一段里，相邻两格并起来像一个大字
    （都有墨、跨中缝那块墨宽 ≥ `min_w_frac`×窗宽、高/宽 ≤ `max_aspect`、总高 ≤ `max_rows` 格高）的并；段里按配对数最多、最近方挑。
    起因（2026-12-08，KX 金标 v03：真字头漏了约 20%，多是笔画少、横跨中缝墨少的字——乚、丿、一、二、亥、集、旭）：
    探测要笔画横跨中缝，这些字不满足，但字典里整宽 char 格本来就只有字头（注文是夹注半格）。
    """
    n = len(spans)
    out: list[tuple[list[int], int, int]] = []
    i = 0
    while i < n:
        if not (spans[i][2] and i not in used):
            i += 1
            continue
        j = i
        while j + 1 < n and spans[j + 1][2] and (j + 1) not in used and abs(spans[j + 1][0] - spans[j][1]) <= 3:
            j += 1
        ok = {}
        for k in range(i, j):
            r = _pair_box(ink, spans, k, k + 1, x_lo, x_hi, period, min_w_frac, max_aspect, max_rows, min_ink, pad)
            if r is not None:
                ok[k] = r
        best: dict[int, tuple[int, float]] = {i: (0, 0.0)}
        take: dict[int, bool] = {}
        for k in range(i + 1, j + 2):
            best[k] = best[k - 1]
            if k - 2 >= i and (k - 2) in ok:
                cand = (best[k - 2][0] + 1, best[k - 2][1] - ok[k - 2][0])
                if cand > best[k]:
                    best[k], take[k] = cand, True
        k = j + 1
        while k > i:
            if take.get(k):
                r = ok[k - 2]
                out.append(([k - 2, k - 1], r[1], r[2]))
                k -= 2
            else:
                k -= 1
        i = j + 1
    out.sort(key=lambda g: g[0][0])
    return out
