"""横条「是不是字画」的共用判据（CV2 12-23，CV3 提议两步共用；12-23 按 CV3 第一轮数据改三处）。

字块清边（`normalize.remove_edge_specks`）和列端框渣剥离（`extractor.strip_frame_debris`）都要回答同一个问题：
贴着格边、与字身分离的一条薄横条，是版框／界行的残段，还是字自己的横画（「二」「三」的下横、「言」「不」「百」的顶横）。
形状上能分开的信息是**横条与字身在 x 方向的重叠**：字画落在字身的横向范围里；框渣要么是短划／点（远短于字身），
要么是贯穿整格、左右两头都碰到图块边的线。

只看形状，不看位置；位置（格界外侧带、与字身的缝）由调用方判。纯函数，不读产物，没有开关。
粗度下限 `h_min`、宽度上限 `w_hi` 两处需要不同值（列端框渣 0.04／3.0，清边 0.02／缺省 2.0），由调用处传固定常量，不做配置。
"""
from __future__ import annotations

STROKE_BAR_OVERLAP = 0.7    # 横条与字身 x 范围的重叠 ≥ 此值（分母取横条宽与字身宽的较小者）
STROKE_BAR_W_LO = 0.4       # 横条宽 ≥ 字身宽的这么多倍（更短的是点／短划）
STROKE_BAR_W_HI = 2.0       # 横条宽 ≤ 字身宽的这么多倍
STROKE_BAR_H_MIN = 0.04     # 缺省粗度下限（× 格高）；更薄的发丝线是渣
RULE_PIECES = 3             # 框线磨断：同一道横条断成这么多截以上，且粗细匀
RULE_EVEN = 1.5             # 粗细匀：各像素列墨高的 95 分位 ≤ 中位数的这么多倍（毛笔横画收笔有鼓包，断开的字画实测 ≥3）
RULE_GAP = 0.1              # 框线与字身隔着至少这么多格高的白
RULE_BULGE = 1.4            # 两头不鼓：最宽一截头尾的最大墨高 ≤ 中位数的这么多倍（孤立横画「二」「三」「云」的收笔实测 ≥1.7）
_TOUCH = 1                  # 「碰到图块边」容差（px）


def x_overlap_ratio(x: int, w: int, main_x0: int, main_x1: int) -> float:
    """横条 [x, x+w) 与字身 [main_x0, main_x1) 的横向重叠（0–1）；分母取两者宽度的较小者：
    顶横比字身宽时，按横条宽算会只有 0.5–0.74，其实字身整个被它盖住。"""
    mw = max(1, main_x1 - main_x0)
    if w <= 0:
        return 0.0
    return max(0, min(x + w, main_x1) - max(x, main_x0)) / min(w, mw)


def is_stroke_bar(x: int, w: int, h: int, main_x0: int, main_x1: int, cell_h: float, patch_w: int,
                  h_min: float = STROKE_BAR_H_MIN, w_hi: float = STROKE_BAR_W_HI) -> bool:
    """这条与字身分离的横条像不像字自己的一笔：有粗度、与字身 x 重叠大、宽度与字身相当、没有左右两头都碰到图块边（贯穿）。"""
    mw = max(1, main_x1 - main_x0)
    through = x <= _TOUCH and x + w >= patch_w - _TOUCH
    return (h >= h_min * cell_h
            and x_overlap_ratio(x, w, main_x0, main_x1) >= STROKE_BAR_OVERLAP
            and STROKE_BAR_W_LO * mw <= w <= w_hi * mw
            and not through)


def is_even_rule(piece_widths, col_heights, main_heights, gap: float, cell_h: float, patch_w: int,
                 min_piece_w: float = 0.03) -> bool:
    """整道横条像框线而不是字画（`is_stroke_bar` 只看一截，稍粗的框线断开后最宽一截也有大半字宽、有粗度，会当成字画）：
    断成好几截且粗细匀；或与字身隔着一段白、最宽一截两头不鼓。调用方手里有整道横条时先问这个。
    piece_widths 各截宽；col_heights 有墨各像素列的墨高；main_heights 最宽一截从左到右各像素列的墨高；gap 与字身的白（px）。"""
    if not len(col_heights) or not len(main_heights):
        return False
    hs = sorted(col_heights)
    if (sum(w >= min_piece_w * patch_w for w in piece_widths) >= RULE_PIECES
            and hs[min(len(hs) - 1, int(0.95 * len(hs)))] <= RULE_EVEN * hs[len(hs) // 2]):
        return True
    m, k = sorted(main_heights)[len(main_heights) // 2], max(1, len(main_heights) // 5)
    return gap >= RULE_GAP * cell_h and max(*main_heights[:k], *main_heights[-k:]) <= RULE_BULGE * m
