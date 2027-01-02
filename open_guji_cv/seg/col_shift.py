"""图和整理本错开一列：切字前先看整页，格位表的列号对不对得上图（`row_segment` 配好页之后、逐列切之前用）。

逐列本按「半叶第几列」配格位：第 c 列图配第 c 列文。拆页时裁掉或多带了一列，整页就都配上隔壁列的格位，
隔壁列的夹注位置套到正文上，两行小字并成一格（漢書 13:17、三國志 06:131）。人可以在页钉位里写 `row_offset` 挪回来，
可页图一重拆，旧的偏移又成了错的（漢書 23:5–7，2027-01-01）。所以不信死数，每次都看图核一遍。

看法：每列按格数等分，量每格「有没有墨」「是不是两行小字」，和挪 −1／0／+1 列的格位各比一次。只在三条都成立时才挪：
挪了之后整页对得上、比不挪好一截、好几列都赞成而几乎没有列反对。整页都是满行正文时各种挪法一样好，看不出来，不动。

不进 `row_segment.code_deps`：改判据升 `seg.arbiter.ARBITER_REV`，各书从 `row_segment` 起过期。
"""
from __future__ import annotations

import numpy as np

FLAG = "layout_col_shift"

MIN_COLS = 5          # 两种挪法都有格位可比的列至少这么多
MIN_MEAN = 0.75       # 挪了之后平均这么多格对得上
MIN_GAIN = 0.10       # 比现在的平均好这么多
COL_GAIN = 0.15       # 一列里差这么多才算它表了态
MIN_FOR = 3           # 至少这么多列赞成
FOR_RATIO = 4         # 赞成的列至少是反对的这么多倍

INK = 0.02            # 格里墨占比过这个数算有字
GAP_INK, SIDE_INK = 0.02, 0.04    # 两行小字：正中一条几乎没墨、左右都有


def marks(gray: np.ndarray, x0: float, x1: float, y0: float, y1: float, n: int, ink_threshold: int = 128):
    """一列图 → (每格有没有墨, 每格像不像两行小字)；窗口太小给 None。"""
    h, w = gray.shape[:2]
    a, b, t, u = int(max(0, x0)), int(min(w, x1)), int(max(0, y0)), int(min(h, y1))
    m = b - a
    if m < 20 or n < 1 or (u - t) < 10 * n:
        return None
    ink = gray[t:u, a:b] < ink_threshold
    if ink.ndim == 3:
        ink = ink.any(axis=2)
    step = ink.shape[0] / n
    full, pair = np.zeros(n, bool), np.zeros(n, bool)
    for k in range(n):
        s = ink[int(k * step):int((k + 1) * step)]
        full[k] = s[:, int(m * .08):int(m * .92)].mean() > INK
        pair[k] = (s[:, int(m * .44):int(m * .56)].mean() < GAP_INK and s[:, int(m * .08):int(m * .42)].mean() > SIDE_INK
                   and s[:, int(m * .58):int(m * .92)].mean() > SIDE_INK)
    return full, pair


def agree(mk, row: dict) -> float:
    """这一列的图和一行格位对得上的格占比（有没有字、是不是夹注都要对）。"""
    full, pair = mk
    n = len(full)
    slots, notes = {int(s) for s in row.get("slots") or []}, {int(s) for s in row.get("notes") or []}
    return sum(bool(full[i]) == (i + 1 in slots) and bool(pair[i]) == (i + 1 in notes) for i in range(n)) / n


def differs(a: dict, b: dict, min_cols: int = MIN_FOR) -> bool:
    """两种挪法的格位至少有 `min_cols` 列不一样（一样就不必看图）。"""
    key = lambda r: (tuple(r.get("slots") or ()), tuple(r.get("notes") or ()))
    return sum(key(a[c]) != key(b[c]) for c in a.keys() & b.keys()) >= min_cols


def pick(mks: dict[int, tuple], rows: dict[int, dict[int, dict]], cur: int) -> tuple[int, str]:
    """`mks`：{列: marks}；`rows`：{挪几列: {列: 格位行}}；`cur`：现在用的那种。返回（该用的，说明）；不该动时说明为空。"""
    best = (cur, "", 0.0)
    for k, tab in rows.items():
        if k == cur:
            continue
        cols = sorted(mks.keys() & tab.keys() & rows[cur].keys())
        if len(cols) < MIN_COLS:
            continue
        new, old = [agree(mks[c], tab[c]) for c in cols], [agree(mks[c], rows[cur][c]) for c in cols]
        mn, mo = sum(new) / len(cols), sum(old) / len(cols)
        yes = sum(x >= y + COL_GAIN for x, y in zip(new, old))
        no = sum(y >= x + COL_GAIN for x, y in zip(new, old))
        if mn >= MIN_MEAN and mn - mo >= MIN_GAIN and yes >= MIN_FOR and yes >= FOR_RATIO * no and mn > best[2]:
            best = (k, f"{yes} 列赞成、{no} 列反对，对得上 {mo:.2f}→{mn:.2f}", mn)
    return best[0], best[1]
