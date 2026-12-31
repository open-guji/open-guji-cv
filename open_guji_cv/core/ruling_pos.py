# -*- coding: utf-8 -*-
"""裁定位置核对纯函数（PATCH E 基础，CV4 2026-12-25）。

复用 `guji_manager.uid.match` 的几何常量（无 manager 环境下用同值兜底，契约单测校验全等）：
- ``POS_IOU_MIN`` = 0.5   （一对一下限）
- ``IOU_SAME``    = 0.85  （框几乎没动）
- ``POS_CONTAIN`` = 0.6   （拆并判定）

本模块放在 `core/` 且不改 `feedback/bindings.py` 的 `_algo_hash()`，供后续 `GUJI_RULING_POS_GATE=1`
灰度和离线扫描直接调用。
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

try:
    from guji_manager.uid.match import CONTAIN as POS_CONTAIN, IOU_MIN as POS_IOU_MIN, IOU_SAME as IOU_SAME
except ImportError:
    POS_IOU_MIN = 0.5
    IOU_SAME = 0.85
    POS_CONTAIN = 0.6


def _norm_box(b: Sequence[float] | None) -> tuple[float, float, float, float] | None:
    if not b or len(b) != 4:
        return None
    x0, y0, x1, y1 = (float(v) for v in b)
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def _area(b: tuple[float, float, float, float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return ix * iy


def _iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    inter = _inter(a, b)
    u = _area(a) + _area(b) - inter
    return inter / u if u > 0 else 0.0


def _inside(inner: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> float:
    ia = _area(inner)
    return _inter(inner, outer) / ia if ia > 0 else 0.0


def pos_check(anchor_box: Sequence[float] | None, cur_idx: Mapping[str, Any]) -> tuple[str, str | None, float]:
    """严口径核对「裁定框 `anchor_box`」vs「现格框索引 `cur_idx`（`{格号: (bbox, ...)}` 或 `{格号: bbox}`）」。

    返回 ``(status, best_key, best_iou)``，其中 `status` ∈ ``{"same", "drift", "split_merge", "mismatch", "none"}``：
    - 无有效 `anchor_box` → ``("none", None, 0.0)``
    - 一拆多或多并一（`≥2` 格满足 containment ≥ `POS_CONTAIN`）→ ``("split_merge", best_key, best_iou)``
    - 唯一命中且 `best_iou ≥ IOU_SAME` → ``("same", best_key, best_iou)``
    - 唯一命中且 `POS_IOU_MIN ≤ best_iou < IOU_SAME` → ``("drift", best_key, best_iou)``
    - 其余（无命中或多格竞争 `≥ POS_IOU_MIN`）→ ``("mismatch", best_key, best_iou)``
    """
    ab = _norm_box(anchor_box)
    if ab is None:
        return ("none", None, 0.0)
    ax0, ay0, ax1, ay1 = ab
    a_area = (ax1 - ax0) * (ay1 - ay0)
    scored: list[tuple[float, str]] = []
    n_new_in_old = 0
    n_old_in_new = 0
    for k, val in cur_idx.items():
        raw_b = val[0] if isinstance(val, (tuple, list)) and val and isinstance(val[0], (tuple, list)) else val
        if not raw_b or len(raw_b) != 4:
            continue
        bx0 = float(raw_b[0])
        by0 = float(raw_b[1])
        bx1 = float(raw_b[2])
        by1 = float(raw_b[3])
        if bx1 <= bx0 or by1 <= by0:
            continue
        if bx1 <= ax0 or ax1 <= bx0 or by1 <= ay0 or ay1 <= by0:
            continue
        ix = (ax1 if ax1 < bx1 else bx1) - (ax0 if ax0 > bx0 else bx0)
        iy = (ay1 if ay1 < by1 else by1) - (ay0 if ay0 > by0 else by0)
        inter = ix * iy
        b_area = (bx1 - bx0) * (by1 - by0)
        union = a_area + b_area - inter
        iou = inter / union if union > 0 else 0.0
        scored.append((iou, str(k)))
        if b_area > 0 and (inter / b_area) >= POS_CONTAIN:
            n_new_in_old += 1
        if a_area > 0 and (inter / a_area) >= POS_CONTAIN:
            n_old_in_new += 1
    if not scored:
        return ("mismatch", None, 0.0)
    scored.sort(key=lambda t: (-t[0], t[1]))
    best_iou, best_key = scored[0]
    if n_new_in_old >= 2 or n_old_in_new >= 2:
        return ("split_merge", best_key, round(best_iou, 4))
    second_iou = scored[1][0] if len(scored) > 1 else 0.0
    if best_iou >= POS_IOU_MIN and second_iou < POS_IOU_MIN:
        status = "same" if best_iou >= IOU_SAME else "drift"
        return (status, best_key, round(best_iou, 4))
    return ("mismatch", best_key if best_iou > 0 else None, round(best_iou, 4))
