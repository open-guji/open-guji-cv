"""列端的一块扁墨是不是「二」「三」的一横（2026-12-29，CV2）。

两处用：2c 列端抹版框（`impl.keben.column.trim_ends`：要抹的行里有字的横就留下）、2d 首末格吸收格外墨（`seg.end_absorb`：格外紧挨着字的横就并进来）。
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

#: 列端定好要抹的那几行里，有一块墨其实是首字／末字的一横（「二」「三」的顶横底横）就留下（`char_bar_kept`，2026-12-29）。
#: 看连通块的形状，不看行投影：框线残段是一排好几截、偏在一边或通栏，字的横是孤零零一块、居中，紧挨着还有一道横压在同一位置。
#: 尺度都按文字带宽的比例记。真书核对：三史 104 页 807 列图里改了 12 个端口，看图全是「二三」的横（后漢書 04:25:1、20:191:1、三國志 09:27:5 等）。
CHAR_BAR_W = (0.12, 0.72)
CHAR_BAR_H = (0.035, 0.20)
CHAR_BAR_FLAT = 0.5        # 高／宽不超过这么多
CHAR_BAR_FILL = 0.28       # 墨占外接框（长横略斜，占得少）
CHAR_BAR_GAP = 0.20        # 与里面那道横之间的空白
CHAR_BAR_LAP = 0.75        # 两道横左右叠着短的那道的这么多
CHAR_BAR_OFF = 0.18        # 中心偏离整行（夹注：半行）中线至多这么多
CHAR_BAR_SPECK = 12        # 像素数不到这么多的是麻点，不看


def char_bar_kept(ink: np.ndarray, px: int) -> int:
    """`ink` 文字带内的墨掩码（从端点往里排行），`px` 已定要抹掉的行数 → 该抹的行数（留下字的横，横以外的照抹）。"""
    bw = ink.shape[1]
    if px <= 0 or bw < 8:
        return px
    lab, _ = ndimage.label(ink[:px + int(0.8 * bw)], np.ones((3, 3), int))
    size = np.bincount(lab.ravel())
    boxes = [(sl[0].start, sl[0].stop, sl[1].start, sl[1].stop, int(size[k]))
             for k, sl in enumerate(ndimage.find_objects(lab), 1) if size[k] >= CHAR_BAR_SPECK]

    def bar(c) -> bool:
        h, w = c[1] - c[0], c[3] - c[2]
        return (CHAR_BAR_W[0] * bw <= w <= CHAR_BAR_W[1] * bw and CHAR_BAR_H[0] * bw <= h <= CHAR_BAR_H[1] * bw
                and h <= CHAR_BAR_FLAT * w and c[4] >= CHAR_BAR_FILL * h * w)

    def top_of_char(c, x0: int, x1: int) -> bool:
        if not x0 <= (c[2] + c[3]) / 2 < x1 or abs((c[2] + c[3]) / 2 - (x0 + x1) / 2) > CHAR_BAR_OFF * (x1 - x0):
            return False
        here = [d for d in boxes if d is not c and min(d[3], x1) > max(d[2], x0)]
        if any(min(d[1], c[1]) > max(d[0], c[0]) for d in here):
            return False                                  # 同一排还有别的墨：框线磨成了几截，或是字的部件
        if any(min(d[1], c[1]) > max(d[0], c[0]) and d[1] - d[0] <= min(CHAR_BAR_H[1] * bw, CHAR_BAR_FLAT * (d[3] - d[2])) for d in boxes if d is not c):
            return False                                  # 另半行同一排也是一截扁墨：断成左右两截的框线（殿本 vol02 105:2 下端双线）
        inner = min((d for d in here if d[0] >= c[1] and min(d[3], x1) - max(d[2], x0) > 0.05 * bw), default=None)
        if inner is None or not bar(inner) or inner[0] - c[1] > CHAR_BAR_GAP * bw:
            return False
        return min(c[3], inner[3]) - max(c[2], inner[2]) >= CHAR_BAR_LAP * min(c[3] - c[2], inner[3] - inner[2])

    half = bw // 2
    kept = [c[0] for c in boxes if c[1] <= px + 3 and bar(c)
            and any(top_of_char(c, *x) for x in ((0, bw), (0, half), (half, bw)))]
    return max(0, min(kept) - 1) if kept else px
