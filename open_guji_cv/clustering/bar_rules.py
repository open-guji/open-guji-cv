"""横条「是不是字画」的共用判据（CV2 12-23，CV3 提议两步共用；12-23 按 CV3 第一轮数据改三处）。

字块清边（`normalize.remove_edge_specks`）和列端框渣剥离（`extractor.strip_frame_debris`）都要回答同一个问题：
贴着格边、与字身分离的一条薄横条，是版框／界行的残段，还是字自己的横画（「二」「三」的下横、「言」「不」「百」的顶横）。
形状上能分开的信息是**横条与字身在 x 方向的重叠**：字画落在字身的横向范围里；框渣要么是短划／点（远短于字身），
要么是贯穿整格、左右两头都碰到图块边的线。

只看形状，不看位置；位置（格界外侧带、与字身的缝）由调用方判。纯函数，不读产物，没有开关。
粗度下限 `h_min` 两处需要不同值（列端框渣 0.04、清边 0.02），由调用处传固定常量，不做配置。
"""
from __future__ import annotations

STROKE_BAR_OVERLAP = 0.7    # 横条与字身 x 范围的重叠 ≥ 此值（分母取横条宽与字身宽的较小者）
STROKE_BAR_W_LO = 0.4       # 横条宽 ≥ 字身宽的这么多倍（更短的是点／短划）
STROKE_BAR_W_HI = 2.0       # 横条宽 ≤ 字身宽的这么多倍
STROKE_BAR_H_MIN = 0.04     # 缺省粗度下限（× 格高）；更薄的发丝线是渣
BROKEN_RULE_PIECES = 3      # 框线磨断：同一道横条断成这么多截以上，且粗细匀
BROKEN_RULE_EVEN = 1.5      # 粗细匀：各像素列墨高的 95 分位 ≤ 中位数的这么多倍（毛笔横画收笔有鼓包，实测断开的字画 ≥3）
_TOUCH = 1                  # 「碰到图块边」容差（px）


def x_overlap_ratio(x: int, w: int, main_x0: int, main_x1: int) -> float:
    """横条 [x, x+w) 与字身 [main_x0, main_x1) 的横向重叠（0–1）；分母取两者宽度的较小者：
    顶横比字身宽时，按横条宽算会只有 0.5–0.74，其实字身整个被它盖住。"""
    mw = max(1, main_x1 - main_x0)
    if w <= 0:
        return 0.0
    return max(0, min(x + w, main_x1) - max(x, main_x0)) / min(w, mw)


def is_stroke_bar(x: int, w: int, h: int, main_x0: int, main_x1: int, cell_h: float, patch_w: int,
                  h_min: float = STROKE_BAR_H_MIN) -> bool:
    """这条与字身分离的横条像不像字自己的一笔：有粗度、与字身 x 重叠大、宽度与字身相当、没有左右两头都碰到图块边（贯穿）。"""
    mw = max(1, main_x1 - main_x0)
    through = x <= _TOUCH and x + w >= patch_w - _TOUCH
    return (h >= h_min * cell_h
            and x_overlap_ratio(x, w, main_x0, main_x1) >= STROKE_BAR_OVERLAP
            and STROKE_BAR_W_LO * mw <= w <= STROKE_BAR_W_HI * mw
            and not through)


def is_broken_rule(piece_widths, col_heights, patch_w: int, min_piece_w: float = 0.03) -> bool:
    """同一道横条断成好几截、粗细又匀：磨断的框线，不是字画。`is_stroke_bar` 只看一截，写本内框线断开后
    最宽一截常有大半个字宽、也有粗度，单看一截会当成字画，调用方手里有整道横条时先问这个。
    piece_widths 是各截宽（px），col_heights 是有墨各像素列的墨高（px）。"""
    if sum(w >= min_piece_w * patch_w for w in piece_widths) < BROKEN_RULE_PIECES or not len(col_heights):
        return False
    hs = sorted(col_heights)
    return hs[min(len(hs) - 1, int(0.95 * len(hs)))] <= BROKEN_RULE_EVEN * hs[len(hs) // 2]
