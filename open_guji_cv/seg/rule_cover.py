"""竖线底下到底有没有印出来的细线（`border_detect` 核人钉界行用，CV2 2027-01-01）。

人钉界行（`vline_overrides`）是按当时的页图量的绝对 x；页图后来重拆、左右边切掉一条，钉的线就整页偏出去
（汉书 01:61：旧图宽 1884、新图宽 1763，八列全从字中间劈开，没有任何检查报错）。这里量每条线底下的细线覆盖率：
人钉的大多没有线、自动探到的大多有线，就说明钉子对不上这张图了。淡到看不见界行的书两边都低，不会判成过期。
"""

from __future__ import annotations

import numpy as np

#: 判据一改就加一：只让写了 `vline_overrides` 的书的 border_detect 判过期（本模块不进 code_deps）
VLINE_OVERRIDE_REV = 1

HALF = 4          # 线两侧各看几 px 算「线底下」
NONE_MAX = 0.15   # 覆盖率低于它＝这条线底下没有细线
STALE_MISS = 0.6  # 人钉线里「没有线」的占比至少到这么多
AUTO_MIN = 0.5    # 自动探到的线覆盖率均值至少到这么多，才有资格替换


def thin_rules(gray: np.ndarray, pitch: float, ink_threshold: int = 128) -> np.ndarray:
    """细长竖墨的 0/1 图：竖向连续 ≥ 0.4 列距，去掉横宽 ≥ 0.07 列距的粗框条。"""
    import cv2
    ink = (gray < ink_threshold).astype(np.uint8)
    k = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(25, int(0.4 * pitch)), 1), np.uint8))
    fat = cv2.morphologyEx(k, cv2.MORPH_OPEN, np.ones((1, max(7, int(0.07 * pitch))), np.uint8))
    k[cv2.dilate(fat, np.ones((1, 5), np.uint8)) > 0] = 0
    return k


def rule_cover(rules: np.ndarray, verticals: list, y0: float, y1: float) -> list[float]:
    """每条线（新坐标 `VLine`）在 [y0, y1] 内、左右 `HALF` px 有细线的行占比。"""
    h, w = rules.shape[:2]
    ys = np.arange(int(max(0, y0)), int(min(h, y1)), 3)
    if not len(ys):
        return [0.0] * len(verticals)
    out = []
    for v in verticals:
        xs = (w - 1) - v.x_at(ys.astype(float))
        hit = np.zeros(len(ys), bool)
        for d in range(-HALF, HALF + 1):
            x = np.rint(xs + d).astype(int)
            ok = (x >= 0) & (x < w)
            hit[ok] |= rules[ys[ok], x[ok]] > 0
        out.append(float(hit.mean()))
    return out


def override_is_stale(gray: np.ndarray, auto: list, pinned: list, y0: float, y1: float,
                      ink_threshold: int = 128) -> tuple[bool, float, float]:
    """人钉的线对不上这张页图了没有。返回 (是否过期, 人钉线覆盖率均值, 自动线覆盖率均值)。条数不同一律不判。"""
    if len(auto) != len(pinned) or len(auto) < 4:
        return False, 0.0, 0.0
    ym = (y0 + y1) / 2.0
    pitch = float(np.median(np.abs(np.diff([v.x_at(ym) for v in auto]))))
    if pitch < 40:
        return False, 0.0, 0.0
    rules = thin_rules(gray, pitch, ink_threshold)
    a, p = rule_cover(rules, auto, y0, y1), rule_cover(rules, pinned, y0, y1)
    stale = float(np.mean([c < NONE_MAX for c in p])) >= STALE_MISS and float(np.mean(a)) >= AUTO_MIN
    return stale, float(np.mean(p)), float(np.mean(a))
