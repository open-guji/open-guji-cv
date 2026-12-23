"""横条「是不是字画」的共用判据（CV2 12-23，CV3 提议两步共用）。

字块清边（`normalize.remove_edge_specks`）和列端框渣剥离（`extractor.strip_frame_debris`）都要回答同一个问题：
贴着格边、与字身分离的一条薄横条，是版框／界行的残段，还是字自己的横画（「二」「三」的下横、「言」的顶横）。
形状上能分开的信息是**横条与字身在 x 方向的重叠**：字画落在字身的横向范围里、长度与字身相当；
框渣要么是短划／点（远短于字身），要么是贯穿整格宽的线（长过字身或碰到图块两边）。

只看形状，不看位置；位置（格界外侧带、与字身的缝）由调用方判。纯函数，不读产物，没有开关。
"""
from __future__ import annotations

STROKE_BAR_OVERLAP = 0.7    # 横条落在字身 x 范围内的比例 ≥ 此值
STROKE_BAR_W_LO = 0.4       # 横条宽 ≥ 字身宽的这么多倍（更短的是点／短划）
STROKE_BAR_W_HI = 2.0       # 横条宽 ≤ 字身宽的这么多倍（更长的是贯穿的线）
STROKE_BAR_FULL = 0.9       # 横条宽 ≥ 图块宽的这么多 → 贯穿整格的线
STROKE_BAR_H_MIN = 0.04     # 高 ≥ 此值（× 格高）才有笔画粗度；更薄的发丝线是渣


def x_overlap_ratio(x: int, w: int, main_x0: int, main_x1: int) -> float:
    """横条 [x, x+w) 落在字身 [main_x0, main_x1) 横向范围里的比例（0–1，按横条宽算）。"""
    if w <= 0:
        return 0.0
    return max(0, min(x + w, main_x1) - max(x, main_x0)) / w


def is_stroke_bar(x: int, w: int, h: int, main_x0: int, main_x1: int, cell_h: float, patch_w: int) -> bool:
    """这条与字身分离的横条像不像字自己的一笔：有粗度、与字身 x 重叠大、宽度与字身相当、没贯穿整个图块。"""
    mw = max(1, main_x1 - main_x0)
    return (h >= STROKE_BAR_H_MIN * cell_h
            and x_overlap_ratio(x, w, main_x0, main_x1) >= STROKE_BAR_OVERLAP
            and STROKE_BAR_W_LO * mw <= w <= STROKE_BAR_W_HI * mw
            and w < STROKE_BAR_FULL * patch_w)
