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
v5（2026-12-07，KX 接手）：`pair_runs` 兜底放宽——瘦高一笔的字头（丨 亅 丫 卜 丩）、字整个落在一格里另一格整宽空白（一 二 亠），
只在 ≤6 格的短串整宽格里放宽，挡住界行折痕、偏一侧的单行夹注、上下叠的小字。书仓 988mhdsvsz `经验/金标/` 的 v03 金标（外部切分配准，
中心落格算对）：v4 并 391、对 361；v5 并 406、对 372，准 92%。
v10（2026-12-31，SCADA「框错」康熙 05 册 80 格）：`thick_pairs` 按笔画粗细再兜一道——上下两部分中间有白缝的字头（㫐、㫟、翜、冫、亓）
没有一块墨跨中缝，前面两道都认不出；小注笔画宽 ≤0.047 格高、字头中位 0.075，相邻两格都是粗笔就是一个字头。
收尾两件：`tidy_halves` 去掉只剩界行残段的空半格、把压在单行小字上的缝挪回来；`claim_head_gaps` 把字头框与邻格之间没人要的墨分掉。
"""
from __future__ import annotations

import math

import numpy as np

#: 判据（`detect_heads`、`assign_heads`）一改就升这个号：开了 `row_segment.big_head` 的书进参数指纹、判过期，没开的书不受影响。
BIG_HEAD_REV = 10


# ── v2（2026-12-07，KX 整册对账：v1 两两配对 76%、原型 88%）：先在整列找大字，再对到格 ──────────────────────
# 判据来自 KX 的原型 `head_detect_cc`（书仓 988mhdsvsz `tools/head_proto/`，v03 看图核过）：
# 笔画连通块横跨中缝（左缘 <45% 窗宽、右缘 >55%，宽 ≥15px、面积 ≥60、高 ≤2.2 格高）纵向连成段，断成上下两截的并；
# 段高 ≥0.9 格高；横向开运算（1×11，抹书名括线）后中缝 35–65% 有白缝通到底的是括线连起来的两行小注，丢；字身宽不到窗宽 55% 的是居中小字，丢。


def detect_heads(ink: np.ndarray, x_lo: int, x_hi: int, y_lo: int, y_hi: int, period: float, *,
                 min_w_frac: float = 0.55, max_cc_rows: float = 2.2, row_w_frac: float = 0.5, max_aspect: float = 1.6,
                 tall_frac: float = 1.15) -> list[tuple[int, int]]:
    """整列二值墨里的大字纵向区间 [(a, b)]（列图 y，b 含）。`ink`＝True 为墨；窗 [x_lo,x_hi)×[y_lo,y_hi)（呼叫方已避开上下版框）。"""
    import cv2

    if y_hi - y_lo < 3 * period or x_hi - x_lo < 60:
        return []
    sub = np.ascontiguousarray(ink[y_lo:y_hi, x_lo:x_hi].astype(np.uint8))
    h, w = sub.shape
    n, _lab, st, _ = cv2.connectedComponentsWithStats(sub, connectivity=8)
    hit = np.zeros(h, bool)
    tall: list[tuple[int, int, int, int]] = []
    comps: list[tuple[int, int, int, int]] = []
    for i in range(1, n):
        cx, cy, cw, ch, area = st[i]
        if cw < 15 or area < 60:                 # 细竖线（书名括线）、噪点
            continue
        comps.append((cx, cy, cw, ch))
        if ch < 14 and cw > 0.7 * w:             # 横贯的细横线（版框、界行残段）
            continue
        if cx < 0.45 * w and cx + cw > 0.55 * w:
            if ch > max_cc_rows * period:        # 太高的是括线连成的框
                continue
            hit[cy:cy + ch] = True
        elif tall_frac * period <= ch <= max_cc_rows * period and cw >= 0.2 * w:
            tall.append((cx, cy, cw, ch))
    # v7（KX 12-09 sheldon：大字占位近似正方形、高度有范围）：中缝处有细白缝、左右两半各成一块的大字（丽、門），
    # 没有一块墨横跨中缝；认法：中缝左右各有一块比小注字高得多（≥ tall_frac 格高）的墨、上下重叠 ≥60%、中间缝 ≤ 0.12 窗宽
    for i, (ax, ay, aw, ah) in enumerate(tall):
        for bx, by, bw, bh in tall[i + 1:]:
            (lx, ly, lw, lh), (rx, ry, rw, rh) = sorted([(ax, ay, aw, ah), (bx, by, bw, bh)])
            ov = min(ly + lh, ry + rh) - max(ly, ry)
            if (lx + lw / 2 < 0.5 * w < rx + rw / 2 and ov >= 0.6 * min(lh, rh)
                    and rx - (lx + lw) <= 0.12 * w):
                y0_, y1_ = min(ly, ry), max(ly + lh, ry + rh)
                for _ in range(2):              # 同一个字上下挨着的笔画（丽的顶横）：缝 ≤0.15 格高、横向落在两半之间的块并进来
                    for qx, qy, qw, qh in comps:
                        if qx >= lx - 0.06 * w and qx + qw <= rx + rw + 0.06 * w and (0 <= y0_ - (qy + qh) <= 0.15 * period
                                                                          or 0 <= qy - y1_ <= 0.15 * period):
                            y0_, y1_ = min(y0_, qy), max(y1_, qy + qh)
                if y1_ - y0_ <= max_cc_rows * period:
                    hit[y0_:y1_] = True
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
    # v8（KX 12-09，殿本 v03 p37 第 3 列三点字头）：居中的矮段（上面一点）下面紧挨着左右各一块、合起来跨中缝的墨（下两点），
    # 没有一块横跨中缝、不进 hit；把这段向下延到这些块，合起来不超过 1.6 格高。只改探测，对格时仍要求全是整宽 char 格（夹注 a/b 不并）
    dotted: set[int] = set()                     # v8 延过的段（记段起点）
    for seg in merged:
        a, b = seg
        if b - a >= 0.9 * period:
            continue
        below = [(qx, qy, qw, qh) for qx, qy, qw, qh in comps if 0 < qy - b <= 0.3 * period]
        if not below:
            continue
        lo_x, hi_x = min(q[0] for q in below), max(q[0] + q[2] for q in below)
        bot = max(q[1] + q[3] for q in below)
        if lo_x < 0.45 * w and hi_x > 0.55 * w and bot - a <= 1.6 * period and not any(
                a0 > b and a0 < bot for a0, _b0 in merged):
            seg[1] = bot - 1
            dotted.add(a)
    closed = cv2.morphologyEx(sub, cv2.MORPH_CLOSE, np.ones((1, 17), np.uint8))       # v7：中缝 ≤16px 的细白缝（丽、門）补上再量
    opened = cv2.morphologyEx(closed, cv2.MORPH_OPEN, np.ones((1, 11), np.uint8))
    out: list[tuple[int, int]] = []
    for a, b in merged:
        a0_ = a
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
        def _wide(x: int, y: int) -> bool:
            if spread[x:y + 1].max() >= row_w_frac:
                return True
            # v7：斜笔大字（乀）每行都窄，但整块占位够大（高 ≥0.9 格、外接宽 ≥0.5 窗宽）也算
            cols_ = np.flatnonzero(rs[x:y + 1].any(axis=0))
            return y - x + 1 >= 0.9 * period and len(cols_) > 0 and cols_[-1] - cols_[0] + 1 >= 0.5 * w
        keep = [(x, y) for x, y in blocks if _wide(x, y)]
        # v7：大字头上紧挨着的居中小点（亠 的点）：块很矮（<0.6 格）、居中、离保留块 ≤0.3 格，并进来
        while keep:
            i_ = blocks.index(keep[0])
            if i_ == 0:
                break
            x, y = blocks[i_ - 1]
            cols_ = np.flatnonzero(rs[x:y + 1].any(axis=0))
            mid = (cols_[0] + cols_[-1]) / 2 + lo_c if len(cols_) else 0
            if y - x + 1 < 0.6 * period and keep[0][0] - y <= 0.3 * period and abs(mid - w / 2) <= 0.1 * w:
                keep.insert(0, (x, y))
            else:
                break
        if not keep:
            continue
        a, b = a + keep[0][0], a + keep[-1][1]
        if b - a < period * 0.9:
            continue
        xs_ = np.flatnonzero(sub[a:b + 1, int(w * 0.15):int(w * 0.85)].any(axis=0))
        if len(xs_) == 0 or (b - a + 1) > max_aspect * (xs_[-1] - xs_[0] + 1):   # 大字近似方；又高又窄的是上下叠的小字（整页小字的括线框页）
            continue
        prof = opened[a:b + 1].sum(axis=0)
        c_lo, c_hi = (0.45, 0.55) if a0_ in dotted else (0.35, 0.65)   # v8 三点字头：下两点之间中缝本来空，只看上点盖住的正中
        if prof[int(w * c_lo):int(w * c_hi)].min() == 0:
            continue
        ci = np.flatnonzero(prof > 0)
        if len(ci) == 0 or (ci[-1] - ci[0]) < min_w_frac * w:
            continue
        out.append((y_lo + a, y_lo + b))
    return out


def assign_heads(heads: list[tuple[int, int]], spans: list[tuple[float, float, bool]], period: float, *,
                 min_overlap: float = 0.5, center_tol: float = 0.25, max_cells: int = 3, pad: int = 3,
                 seam_ink=None, seam_min: float = 0.5) -> list[tuple[list[int], int, int]]:
    """把大字区间对到格上。`spans`＝全列非空白格自上而下的 (y0, y1, 是否可并)（可并＝整宽 char 格）。

    一个大字：与它纵向重叠 ≥ `min_overlap`×格高、或格中心落在 [a−`center_tol`×格高, b+`center_tol`×格高] 里的格归它
    （字头不落小字格网，常有一格只被压住一半）；这些格必须全是可并格、连着、2…`max_cells` 个，否则放弃（多半是小注误报）。
    返回 [(格下标表, 新 y0, 新 y1)]：新区间按墨边定（上下各留 `pad`px），不锁小字格网，但不越出这些格的并集上下各半格；
    被压到的邻格让位由呼叫方做。

    v9（KX 12-09，殿本 v04 p139 第 3 列「㑷」）：大字上半落在被分成夹注 a/b 的格位里（字头不落小字格网，上一格位是小注
    尾巴），a/b 两半都是不可并格，整个大字被放弃、劈成三块。给了 `seam_ink(y0, y1)`（这段行里列中缝 ±5% 宽有墨的行占比）时，
    同一格位的 a/b 半格算可并，只要大字与它们重叠那段的中缝有墨行 ≥`seam_min`——真夹注两行之间是白缝，大字笔画横穿中缝。
    `spans` 第 3 项写 None 的格＝夹注半格（软不可并），写 False 的仍硬不可并。"""
    out: list[tuple[list[int], int, int]] = []
    used: set[int] = set()
    for a, b in heads:
        idx = [i for i, (y0, y1, _ok) in enumerate(spans)
               if min(b, y1) - max(a, y0) >= min_overlap * (y1 - y0)
               or a - center_tol * period <= (y0 + y1) / 2 <= b + center_tol * period]
        if len(idx) < 2 or len(idx) > max_cells or idx != list(range(idx[0], idx[-1] + 1)):
            continue
        def _ok(i):
            y0, y1, ok = spans[i]
            if ok:
                return True
            return ok is None and seam_ink is not None and seam_ink(max(a, y0), min(b, y1)) >= seam_min
        if any(i in used or not _ok(i) for i in idx):
            continue
        if seam_ink is not None and all(spans[i][2] is None for i in idx):
            continue                      # 全是夹注半格、没有一个整宽字格：不认（防小注误报）
        lo, hi = spans[idx[0]][0] - 0.5 * period, spans[idx[-1]][1] + 0.5 * period
        used.update(idx)
        out.append((idx, int(round(max(a - pad, lo))), int(round(min(b + pad, hi)))))
    return out


def _pair_box(ink, spans, i, j, x_lo, x_hi, period, min_w_frac, max_aspect, max_rows, min_ink, pad, blank=frozenset(), relax=True):
    """格 i、j（相邻）并起来是不是一个大字：是返回 (|ln 高宽比|, 新 y0, 新 y1)，否则 None。
    墨只取跨过两格中缝的那一块（上下 ≥4 行全白就断开），紧贴的夹注小字（「古」「文」）不算进大字的高。

    v5（2026-12-07，KX 金标 v03 漏判）：①跨中缝的又高又细的字（丨、亅、乀）：块高 ≥1.3 格高时不要求墨宽；②一头是整宽空白格、
    字整个落在另一格里（一、二、亠、云）：中缝没墨也收，但字身宽要 ≥0.55 窗宽、高 ≤1.6 格高。"""
    (a0, a1, _), (_b0, b1, _) = spans[i], spans[j]
    if b1 - a0 > max_rows * period:
        return None
    w = x_hi - x_lo
    lo_c, hi_c = x_lo + int(w * 0.15), x_lo + int(w * 0.85)
    y0, y1 = int(a0), int(b1)
    reg = ink[y0:y1, lo_c:hi_c]
    rows = reg.any(axis=1)
    if not rows.any():
        return None
    mid = int(a1) - y0
    one_blank = relax and (i in blank) != (j in blank)
    if not rows[max(0, mid - 6):mid + 6].any():
        if not one_blank:
            return None                              # 中缝附近一点墨也没有、两格都有字：两个独立的字
        ys = np.flatnonzero(rows)                    # 字整个在有字的那一格里
        top, bot = int(ys[0]), int(ys[-1])
        blk = reg[top:bot + 1]
        xs = np.flatnonzero(blk.any(axis=0))
        ew, eh = xs[-1] - xs[0] + 1, bot - top + 1
        cx = (lo_c - x_lo + (xs[0] + xs[-1]) / 2) / w
        if ew < 0.55 * w or eh > 1.6 * period or eh < 8 or blk.sum() < min_ink or not 0.35 <= cx <= 0.65:
            return None
        full = ink[y0 + top:y0 + bot + 1, x_lo:x_hi].any(axis=0)
        if full.mean() > 0.9:
            return None                              # 横贯整列的是版框、界行横线，不是字
        c = y0 + (top + bot) / 2                     # 大字框按墨居中、占两格高
        lo, hi = max(a0, c - period), min(b1, c + period)
        return abs(math.log(max(eh, 1) / ew)), int(lo), int(hi)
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
    if not blk.any():
        return None
    cut = max(0, min(len(blk), mid - top))
    if not one_blank and (blk[:cut].sum() < min_ink or blk[cut:].sum() < min_ink):
        return None
    xs = np.flatnonzero(blk.any(axis=0))
    ew, eh = xs[-1] - xs[0] + 1, bot - top + 1
    if eh < 0.9 * period:
        return None
    box = (abs(math.log(eh / ew)), int(max(a0 - 0.5 * period, y0 + top - pad)), int(min(b1 + 0.5 * period, y0 + bot + pad)))
    if not one_blank and ew >= min_w_frac * w and eh <= max_aspect * ew:
        return box                                   # v4 判据就收的，照收
    if not relax:
        return None                                  # 长串整宽格（单行小字列）只用 v4 的判据
    # ── v5 放宽（只在短串整宽格里）：瘦高字头（丨 亅 丫 卜 丩）、一头空白格的字头；以下几条挡住放宽带进来的误报 ──
    if ew < min_w_frac * w and (eh < 1.3 * period or ew < 0.1 * w):
        return None                                  # 窄且不够高：上下叠的小字；细到 0.1 窗宽以下的是界行、折痕竖线
    if ew >= min_w_frac * w and eh > 2.2 * ew:
        return None                                  # 高宽比放到 2.2 为止
    cx = (lo_c - x_lo + (xs[0] + xs[-1]) / 2) / w
    if not 0.35 <= cx <= 0.65:
        return None                                  # 墨块偏在一边的是单行夹注（另一行空着），大字居中
    widths = np.array([np.flatnonzero(r_)[-1] - np.flatnonzero(r_)[0] + 1 if r_.any() else 0 for r_ in blk])
    cnt = blk.sum(axis=1)
    if np.median(widths[widths > 0]) < 14 or np.median(cnt[cnt > 0]) < 10:
        return None                                  # 一根线：界行、折痕（2–8px；带个墨点也算）
    if not one_blank:
        h0, h1 = int(blk[:cut].sum()), int(blk[cut:].sum())
        if min(h0, h1) < 0.2 * max(h0, h1):
            return None                              # 墨几乎全在一格里，另一格只是邻字伸过来的一点
    k0, k1 = max(0, cut - int(0.35 * period)), min(len(widths), cut + int(0.35 * period))
    if (widths[k0:k1] == 0).any():
        return None                                  # 中缝上下 0.35 格高内有白行：上下叠的两个字
    if ew >= min_w_frac * w and widths[k0:k1].min() < 0.2 * np.median(widths[widths > 0]):
        return None                                  # 中缝处细腰（只连着一笔）：上下叠的两个小字碰在一起
    return box


def pair_runs(ink: np.ndarray, spans: list[tuple[float, float, bool]], used: set[int], x_lo: int, x_hi: int, period: float, *,
              min_w_frac: float = 0.4, max_aspect: float = 1.6, max_rows: float = 2.5, min_ink: int = 150,
              pad: int = 3, blank: frozenset = frozenset(), relax_run: int = 6) -> list[tuple[list[int], int, int]]:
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
            if k in blank and k + 1 in blank:
                continue
            if (k == 0 and k in blank) or (k + 1 == n - 1 and k + 1 in blank):
                continue                             # 列端的空白格（版框横线、列尾留白）不拿来配大字：字头后面总跟着注文
            r = _pair_box(ink, spans, k, k + 1, x_lo, x_hi, period, min_w_frac, max_aspect, max_rows, min_ink, pad, blank,
                          relax=(j - i + 1) <= relax_run)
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


#: 笔画宽÷格高 ≥ 此值＝字头大字的笔画（康熙 05 册：小字 99% ≤0.047；字头 5% 分位 0.044、中位 0.075）
THICK_STROKE = 0.065


def is_thick(patch: np.ndarray, period: float, strip_rules, stroke_width) -> bool:
    """这块墨图（True＝墨）是不是字头大字的粗笔画。版框横线先去掉；墨太矮的不算。
    `strip_rules`／`stroke_width`＝`jiazhu_split` 的同名量法，由调用方传进来（seg 层不能反过来引 impl）。"""
    b = strip_rules(patch.astype(np.uint8)).astype(bool)
    ys = np.flatnonzero(b.any(axis=1))
    if ys.size == 0 or ys[-1] - ys[0] + 1 < 0.2 * period:
        return False
    w = stroke_width(np.where(b, 0, 255).astype(np.uint8), 128)
    return w is not None and w >= THICK_STROKE * period


def thick_pairs(ink: np.ndarray, rows: list[tuple[float, float, str]], x_lo: int, x_hi: int, period: float,
                strip_rules, stroke_width, *, max_rows: float = 2.4, pad: int = 3) -> list[tuple[list[int], int, int]]:
    """前几道没认出的字头：`rows`＝自上而下每个格位的 (y0, y1, 状态)，状态 "ink"／"blank"／"used"（已并进大字）。

    恰好相邻两个格位都是粗笔画 → 并；格位里原来切成夹注半格、單行小注的（削的上半、冫的点）也算，粗细按整格位量。
    只有一格粗笔、墨又连着伸进下一个空白格位 ≥0.12 格高的，也并（字脚落在列末那一格，厃的长撇）。
    三格以上连着粗笔说不清谁跟谁，留给人看。返回 [(格位下标表, 新 y0, 新 y1)]。"""
    def _patch(i):
        return ink[int(rows[i][0]):int(rows[i][1]), x_lo:x_hi]

    n = len(rows)
    thick = [rows[i][2] == "ink" and rows[i][1] - rows[i][0] <= 1.5 * period and is_thick(_patch(i), period, strip_rules, stroke_width) for i in range(n)]
    out: list[tuple[list[int], int, int]] = []
    i = 0
    while i < n:
        if not thick[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and thick[j + 1] and abs(rows[j + 1][0] - rows[j][1]) <= 0.1 * period:
            j += 1
        idx = None
        if j == i + 1:
            idx = [i, j]
        elif j == i and i + 1 < n and rows[i + 1][2] == "blank":
            nxt = strip_rules(_patch(i + 1).astype(np.uint8)).any(axis=1)
            run = int(np.argmin(nxt)) if not nxt.all() else len(nxt)
            if run >= 0.12 * period:
                idx = [i, i + 1]
        if idx is not None:
            y0, y1 = int(rows[idx[0]][0]), int(rows[idx[1]][1])
            ys = np.flatnonzero(strip_rules(ink[y0:y1, x_lo:x_hi].astype(np.uint8)).any(axis=1))
            if ys.size and y1 - y0 <= max_rows * period + 1:
                out.append((idx, max(y0, y0 + int(ys[0]) - pad), min(y1, y0 + int(ys[-1]) + 1 + pad)))
        i = j + 1
    return out


#: 夹注半格正中（左 20% 到右 25% 之间）的墨不到这么多＝空半格，只有界行、书名框的残段（康熙 05 册 41 页 1.6 万个半格：
#: 空的 15 个全是 0，真字最少 92）
HALF_CORE_INK = 12
SEAM_OFF = 0.12       # 缝离本列中位缝超过这么多列宽，才查它是不是压在单独一行的小字上


def half_core_ink(ink: np.ndarray, x0: float, x1: float, y0: float, y1: float) -> int:
    w = x1 - x0
    return int(ink[int(y0):int(y1), int(x0 + 0.20 * w):int(x0 + 0.75 * w)].sum())


def tidy_halves(cells: list, ink: np.ndarray, x_lo: float, x_hi: float) -> list:
    """夹注两半里有一半是空的：去掉空的那半；缝压在只有一行的小字上（翳、者被劈开）时，先把缝挪回本列中位缝。返回新表（没改的格原对象）。"""
    import dataclasses

    by: dict[int, dict[str, object]] = {}
    for c in cells:
        if c.sub in ("a", "b") and c.gap_center is not None:
            by.setdefault(int(c.slot), {})[c.sub] = c
    pairs = {s: d for s, d in by.items() if len(d) == 2}
    if not pairs:
        return cells
    xm = float(np.median([d["a"].gap_center for d in pairs.values()]))
    swap: dict[int, object] = {}
    for d in pairs.values():
        a, b = d["a"], d["b"]
        core = {k: half_core_ink(ink, c.x0, c.x1, c.y0, c.y1) for k, c in d.items()}
        if len(pairs) >= 4 and abs(a.gap_center - xm) > SEAM_OFF * (x_hi - x_lo):
            y0, y1 = min(a.y0, b.y0), max(a.y1, b.y1)
            at_med = {"a": half_core_ink(ink, xm, x_hi, y0, y1), "b": half_core_ink(ink, x_lo, xm, y0, y1)}
            empty = min(at_med, key=at_med.get)
            if at_med[empty] < HALF_CORE_INK <= max(at_med.values()):
                swap[id(d[empty])] = None
                keep = b if empty == "a" else a
                swap[id(keep)] = dataclasses.replace(keep, x0=x_lo if keep is b else xm, x1=xm if keep is b else x_hi, gap_center=xm)
                continue
        if min(core.values()) < HALF_CORE_INK <= max(core.values()):
            swap[id(d[min(core, key=core.get)])] = None
    if not swap:
        return cells
    return [swap.get(id(c), c) for c in cells if swap.get(id(c), c) is not None]


def _reach(rows: np.ndarray, slack: int = 1) -> int:
    """从头数连着有墨的行数（容 `slack` 行白）；头一行就没墨＝0。"""
    end = miss = 0
    for k, v in enumerate(rows):
        if v:
            end, miss = k + 1, 0
        else:
            miss += 1
            if miss > slack or k == 0:
                break
    return end


def claim_head_gaps(cells: list, heads: set[int], ink: np.ndarray, period: float, *, pad: int = 2) -> list:
    """字头框按墨收过边，它与上下邻格之间常空出一条没人要的带：带里连着邻格的墨归邻格（荒、又的字脚），
    剩下离字头近的宽横归字头（元、囟断开的头一横，圈注的上弧）。`heads`＝字头格的 id 表。返回新表（没改的格原对象）。"""
    import cv2
    import dataclasses

    live = [c for c in cells if c.kind != "blank"]
    swap: dict[int, object] = {}
    for h0 in [c for c in live if id(c) in heads]:
        h = swap.get(id(h0), h0)
        w = h.x1 - h.x0
        ups = [c for c in live if c is not h0 and c.y1 <= h0.y0 + 1 and h0.y0 - c.y1 <= 1.2 * period]
        edge = max((c.y1 for c in ups), default=h0.y0 - 0.6 * period)
        new_edge = edge
        for c in ups:
            if c.y1 < edge - 0.3 * period or h.y0 - c.y1 < 3:
                continue
            cur = swap.get(id(c), c)
            a, b = int(cur.x0) + 3, int(cur.x1) - 3
            y = int(round(cur.y1))
            if not ink[max(0, y - 2):y, a:b].any():
                continue
            n = _reach(ink[y:int(h.y0), a:b].any(axis=1))
            if 0 < n <= 0.45 * period:
                y1 = float(min(h.y0, y + n + pad))
                swap[id(c)] = dataclasses.replace(cur, y1=y1, seam_bottom=None)
                new_edge = max(new_edge, y1)
        t, u = int(max(0, new_edge)), int(h.y0)
        if u - t >= 3 and ink[u:u + 2, int(h.x0) + 3:int(h.x1) - 3].any():       # 连着字头往上长的（圈注的上弧）
            n = _reach(ink[t:u, int(h.x0) + 3:int(h.x1) - 3].any(axis=1)[::-1])
            if 0 < n <= 0.45 * period and h.y1 - (u - n) <= 2.4 * period:
                h = dataclasses.replace(h, y0=float(max(t, u - n - pad)), seam_top=None)
                u = int(h.y0)
        if u - t >= 4:
            sub = np.ascontiguousarray(ink[t:u, int(h.x0) + 3:int(h.x1) - 3].astype(np.uint8))
            k, _l, st, _c = cv2.connectedComponentsWithStats(sub, connectivity=8)
            # 平均厚度 ≥0.055 格高才是笔画；列首的版框细线只有 0.03
            tops = [int(st[i][1]) for i in range(1, k) if 0.3 * w <= st[i][2] <= 0.9 * w and st[i][4] >= 0.055 * period * st[i][2]]
            if tops and h.y1 - (t + min(tops)) <= 2.4 * period:
                h = dataclasses.replace(h, y0=float(max(t, t + min(tops) - pad)), seam_top=None)
        downs = [c for c in live if c is not h0 and c.y0 >= h0.y1 - 1 and c.y0 - h0.y1 <= period]
        lim = int(min((c.y0 for c in downs), default=min(ink.shape[0], h.y1 + 0.3 * period)))
        y = int(round(h.y1))
        if lim - y >= 3 and ink[max(0, y - 2):y, int(h.x0) + 3:int(h.x1) - 3].any():
            n = _reach(ink[y:lim, int(h.x0) + 3:int(h.x1) - 3].any(axis=1))
            if n and h.y1 + n - h.y0 <= 2.4 * period:
                h = dataclasses.replace(h, y1=float(min(lim, y + n + pad)), seam_bottom=None)
        if h is not h0:
            swap[id(h0)] = h
    return [swap.get(id(c), c) for c in cells] if swap else cells
