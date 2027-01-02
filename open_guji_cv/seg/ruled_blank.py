"""空表格页：一列里除了贯穿好几列的横格线什么都没有，却被切成一串「一」（`row_segment` 主切法之后用）。

漢書 11:175（2026-12-31，SCADA 对位串错）：整叶只有画好的横格、没有字，7 列各切出 6–8 格「一」，全页假字 53 个。
单看一列分不出「横格线」和「一」；横格线会穿过界行一直连到邻列，字的横画到本列边上就断，所以在整页图上认：

1. 只看「疑似列」：非空格墨占比都低（≤ `INK_MAX`）的列，同页至少 `MIN_COLS` 列，否则直接返回（绝大多数页到此为止）；
2. 整页图上断口补齐后，长 ≥ `RUN_COLS` 倍列宽的横段算横格线（只看版框往里 `EDGE` 格高以外的，版框线不算）；
3. 疑似列的内容窗里去掉横格线、贴边竖线以后，再没有笔画大小的墨 ⇒ 空列。

不进 `row_segment.code_deps`：改判据升 `seg.arbiter.ARBITER_REV`，各书从 `row_segment` 起过期。
"""
from __future__ import annotations

import numpy as np


#: 列旗：整列只有横格线，记空
FLAG = "ruled_blank"

INK_MAX = 0.10        # 非空格的墨占比都不过这个数才看（一条横格线约 0.02–0.05）
MIN_COLS = 3          # 同页至少这么多疑似列
MIN_LINES = 2         # 列里至少压着这么多条横格线
RUN_COLS = 1.6        # 横格线至少连续这么多倍列宽（字的横画出不了本列）
CLOSE = 0.12          # 断口 ≤ 这么多倍列宽的先补上（磨断的线、界行两侧的缝）
EDGE = 0.5            # 离版框上下沿这么多格高以内的横线是版框，不算
FRINGE = 0.06         # 横格线上下各多抹这么多倍列宽（毛边、线的斜度），左右也各延一列宽（磨断的线头）
SIDE = 0.10           # 内容窗左右各让开这么多列宽（界行）
FRAG_H = 0.12         # 横格线残段最多这么高（× 列宽）
FRAG_NEAR = 0.15      # 残段中心离某条横格线这么近（× 列宽）
STROKE = 0.004        # 剩下的最大连通墨 ≥ 列宽² 的这么多就算有字（列宽 200 约 160px）


def page_rules(ink: np.ndarray, ref_w: float) -> np.ndarray:
    """整页墨图 → 横格线掩膜（同形状 0/1）。允许整条线有一点斜：按行开运算前先竖向并 5 行。"""
    import cv2
    k = lambda w, h: cv2.getStructuringElement(cv2.MORPH_RECT, (max(1, int(w)), max(1, int(h))))
    a = cv2.dilate(ink.astype(np.uint8), k(1, 5))
    a = cv2.morphologyEx(a, cv2.MORPH_CLOSE, k(CLOSE * ref_w, 1))
    return cv2.morphologyEx(a, cv2.MORPH_OPEN, k(RUN_COLS * ref_w, 1))


def ruled_blank_cols(gray: np.ndarray, cols: list[dict], ref_w: float, period: float, ink_threshold: int = 128) -> list[int]:
    """`cols`：每列 {"col", "box": (x0, y0, x1, y1) 原图左上坐标的整列范围, "ink": [各非空格墨占比]}。返回该记空的列号。"""
    import cv2
    sus = [c for c in cols if c["ink"] and max(c["ink"]) <= INK_MAX]
    if len(sus) < MIN_COLS or ref_w <= 0 or period <= 0:
        return []
    H, W = gray.shape[:2]
    y0, y1 = max(0, int(min(c["box"][1] for c in cols))), min(H, int(max(c["box"][3] for c in cols)))
    ink = (gray[y0:y1] < ink_threshold).astype(np.uint8)
    rules = page_rules(ink, ref_w)
    wipe = 1 - cv2.dilate(rules, np.ones((2 * max(2, int(round(FRINGE * ref_w))) + 1, 2 * int(ref_w) + 1), np.uint8))
    lvl = np.flatnonzero(rules.any(axis=1))        # 全页横格线所在的行：断成几截、斜出去的残段也在这些行附近
    out, frag = [], []
    for c in sus:
        xa, ya, xb, yb = c["box"]
        w = xb - xa
        a, b = max(0, int(xa + SIDE * w)), min(W, int(xb - SIDE * w))
        t, u = max(0, int(ya - y0 + EDGE * period)), min(ink.shape[0], int(yb - y0 - EDGE * period))
        if b - a < 10 or u - t < period:
            continue
        rows = rules[t:u, a:b].mean(axis=1) >= 0.5
        n_line = int(np.count_nonzero(np.diff(np.concatenate([[0], rows.astype(np.int8)])) == 1))
        rest = ink[t:u, a:b] & wipe[t:u, a:b]
        n, _l, st, _c = cv2.connectedComponentsWithStats(rest, connectivity=8)
        big = [st[k] for k in range(1, n) if st[k][cv2.CC_STAT_AREA] >= STROKE * ref_w * ref_w]
        if n_line >= MIN_LINES and not big:
            out.append(c["col"])
        elif lvl.size and all(z[cv2.CC_STAT_HEIGHT] <= FRAG_H * ref_w and
                              np.abs(lvl - (t + z[cv2.CC_STAT_TOP] + z[cv2.CC_STAT_HEIGHT] / 2)).min() <= FRAG_NEAR * ref_w
                              for z in big):
            frag.append(c["col"])
    # 已经有 MIN_COLS 列确认是空表格，剩下只有「扁、又和横格线同高」残段的疑似列才跟着算空
    return sorted(out + frag) if len(out) >= MIN_COLS else out
