"""刻例图是「圆圈」或「实心墨钉」而标签是字的判别（纯函数，不依赖任何步骤）。

起因（2026-12-23）：汉书字形库里圆圈○被当成「宋」入库（AI 文意多数票放行，没看图），
圆圈随后拿走识字首位。判据合并自 CV4 的 ringscan 与 CV3 的原型：

- 圈形（ring）：墨迹外框宽高比 0.8–1.4；外框中心 30–70% 区域墨占比 < 0.01；
  椭圆环（归一化半径 0.8–1.15）上的墨占外框内总墨 > 0.9；外框内墨占比 < 0.45。
  断弧、残圈同样命中。
- 实心块（block）：外框宽高比 0.7–1.4 且外框内墨占比 > 0.92。**没有标成字的真样本，
  参数未校准；调用方只告警，不拦。**

量法（12-23，五个字形库：汉书／康熙／脉经／史記／全唐文，全部有标签刻例）：标签是字而
被判圈形的只有 3 条汉书「宋」（逐张看图全是圆圈）；日 448、曰 732、口 66、回 58 条 0 误伤。

本模块没有被任何 Step 调用，不进指纹；调用方（第四步放行、入库、识字）各自决定怎么处置。
"""
from __future__ import annotations

import numpy as np

RING = "ring"
BLOCK = "block"


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    ink = gray < 128
    if ink.mean() > 0.6:          # 白字黑底
        ink = ~ink
    return ink


def classify_symbol(gray: np.ndarray) -> tuple[str | None, dict]:
    """灰度刻例图 -> ("ring" | "block" | None, 特征)。图太小或墨太少返回 (None, {})。"""
    gray = np.asarray(gray)
    if gray.ndim == 3:
        gray = gray.mean(axis=2)
    ys, xs = np.nonzero(_ink_mask(gray))
    if len(ys) < 30:
        return None, {}
    sub = _ink_mask(gray)[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = sub.shape
    if h < 12 or w < 12:
        return None, {}
    asp = w / h
    ink_frac = float(sub.mean())
    cen = float(sub[int(h * .3):int(h * .7), int(w * .3):int(w * .7)].mean())
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - (w - 1) / 2) / (w / 2)) ** 2 + ((yy - (h - 1) / 2) / (h / 2)) ** 2)
    on_ring = float(sub[(r > 0.8) & (r < 1.15)].sum() / max(int(sub.sum()), 1))
    feat = {"asp": float(asp), "cen": cen, "ink": ink_frac, "on_ring": on_ring}
    if 0.8 < asp < 1.4 and cen < 0.01 and on_ring > 0.9 and ink_frac < 0.45:
        return RING, feat
    if 0.7 < asp < 1.4 and ink_frac > 0.92:
        return BLOCK, feat
    return None, feat
