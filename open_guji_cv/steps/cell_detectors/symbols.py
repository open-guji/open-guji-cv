# -*- coding: utf-8 -*-
"""纯二值墨圈特征函数（4c `cell_state`）：零 `r.admit`／`seed_admit`／`admit_score` 依赖。"""
from __future__ import annotations

_CIRCLE_ASPECT = (0.70, 1.45)      # 墨外框宽高比
_CIRCLE_BAND = 0.30                # 环带 [r(1-BAND), r(1+BAND)]
_CIRCLE_MIN_INK = 150              # 墨点数下限
_CIRCLE_MIN_SIDE = 20              # 字块短边下限（像素）
_CIRCLE_SECTORS = 36               # 环带角度分格数
_CIRCLE_CORNER_MAX = 0.03          # 方圆判据②：墨在外框四角（归一化半径 >1.15）的占比上限


def _round95(ys, xs) -> float:
    """墨点协方差白化（消掉椭圆）后，外缘（p95）半径 / 中位半径：圈≈1.0–1.24，方形口≥1.277（史記 28 个方形口、300 个放行 ○ 实测，12-09）。"""
    import numpy as np
    p = np.c_[xs - xs.mean(), ys - ys.mean()].astype(float)
    w, v = np.linalg.eigh(np.cov(p.T))
    if w.min() <= 1e-9:
        return 9.0
    q = p @ (v @ np.diag(w ** -0.5) @ v.T).T
    d = np.hypot(q[:, 0], q[:, 1])
    return float(np.percentile(d, 95) / max(float(np.median(d)), 1e-9))


def _corner_frac(ys, xs) -> float:
    """墨点落在墨外框四角（外框归一化后到中心距离 >1.15）的比例：圆圈≈0，方框的角有墨。"""
    import numpy as np
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    u = (xs - (x0 + x1) / 2) / max((x1 - x0) / 2, 1)
    v = (ys - (y0 + y1) / 2) / max((y1 - y0) / 2, 1)
    return float((np.hypot(u, v) > 1.15).mean())


def circle_shape(ink, *, in_band_min: float = 0.90, center_max: float = 0.02,
                 ring_cov: float = 0.97, broken_cov: float = 0.72, round_max: float = 0.0) -> tuple[str, dict]:
    """格内二值墨（True=墨，二维 numpy）→ ("ring" 闭合圈 | "broken_ring" 断口圈 | "other", 特征)。只用几何，不看字形库、不看整理本字。

    ①墨外框宽高比 0.70–1.45；②以墨质心为圆心、墨到圆心的平均半径 r 为准，环带 [0.7r,1.3r] 内的墨占全部墨 ≥ `in_band_min`（圈外无别的字或大块噪点）；
    ③圆心附近（< 0.45r）墨占比 ≤ `center_max`（空心）；④环带内 36 个角格有墨的占比 cov：≥ `ring_cov` ring，≥ `broken_cov` broken_ring。
    `round_max`>0（方圆判据）时：闭合圈要白化外缘半径比 < round_max；断口圈仍须 in_band≥0.90、center≤0.02（放宽粗圈只给闭合圈），
    且墨外框四角没有墨（同闭合圈的 `corner` 门槛；开口的「凵」「𠙴」底边两角有墨，康熙 05 曾放成 ○，CV4 2027-01-01）。"""
    import numpy as np
    h, w = ink.shape
    f: dict = {"w": int(w), "h": int(h)}
    tot = int(ink.sum())
    if min(h, w) < _CIRCLE_MIN_SIDE or tot < _CIRCLE_MIN_INK:
        return "other", f
    ys, xs = np.nonzero(ink)
    asp = (xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1)
    f["aspect"] = round(float(asp), 3)
    cy, cx = ys.mean(), xs.mean()
    d = np.hypot(ys - cy, xs - cx)
    r = float(d.mean())
    f["r"] = round(r, 1)
    sel = (d >= r * (1 - _CIRCLE_BAND)) & (d <= r * (1 + _CIRCLE_BAND))
    in_band = float(sel.mean())
    center = float((d < r * 0.45).mean())
    ang = (np.arctan2(ys - cy, xs - cx) + np.pi) / (2 * np.pi)
    cov = len(set((ang[sel] * _CIRCLE_SECTORS).astype(int).tolist())) / _CIRCLE_SECTORS
    f.update(in_band=round(in_band, 3), center=round(center, 3), cov=round(cov, 3))
    if not (_CIRCLE_ASPECT[0] <= asp <= _CIRCLE_ASPECT[1]) or in_band < in_band_min or center > center_max:
        return "other", f
    if cov >= ring_cov:
        if round_max > 0:
            f["round95"] = round(_round95(ys, xs), 3)
            f["corner"] = round(_corner_frac(ys, xs), 3)
            if f["round95"] >= round_max or f["corner"] > _CIRCLE_CORNER_MAX:
                return "other", f
        return "ring", f
    if cov >= broken_cov:
        if round_max > 0:
            f["corner"] = round(_corner_frac(ys, xs), 3)
            if in_band < 0.90 or center > 0.02 or f["corner"] > _CIRCLE_CORNER_MAX:
                return "other", f
        return "broken_ring", f
    return "other", f


def _patch_ink(img):
    """字块灰度图 → 二值墨（True=墨）；暗底的块反相。"""
    import numpy as np
    g = np.asarray(img)
    if g.ndim == 3:
        g = g[..., :3].mean(axis=2)
    ink = g < 128
    return ~ink if ink.mean() > 0.5 else ink
