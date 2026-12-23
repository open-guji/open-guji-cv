"""切列后的「疑似中缝切偏」信号（2026-12-22 CV0，GUJI-806）。

整开原图拆半叶时中缝没落在版心上（文渊阁开书 mk_splits 取版框中点），半叶里就会出现：
版心条整条进了列网格、一侧网格外还剩一列宽、边列被假线劈成两半、边列宽出一截。
本模块只看 border_detect 认出的竖线（产物 x，右上原点；只用宽度，不分左右），不看墨，
返回命中的信号名；命中任一核心信号就算「疑似中缝切偏」，由调用方挂旗、停页、退回拆页。

验证（汉书 53 册旧页表＋三国志 7 册现页表，管线 detect_borders 认线）：
问题半叶 122 个检出 113（93%），正常半叶 400 个误报 10（2.5%），另 21 个列数 <7 或列宽乱的表页不判。
拆页本身的检查见 ai-team 全书整理/二十四史/文渊阁开书工具/check_splits.py（看原图版心，准）；
本信号是切列后的第二道，接不到原图时也能用。
"""
from __future__ import annotations

FLAG = "split_offset_suspect"

BANXIN_WIN = (0.55, 0.85)   # 版心条宽约 0.7 列宽
HALF_COL = (0.25, 0.65)     # 被假线劈开的半列
HALF_PAIR = (0.6, 1.2)      # 两个半列合起来约一列
STRIP_WIDE = 0.7            # 网格外余宽 ≥ 这么多列宽＝外面还有一整列
EDGE_WIDE = 1.35            # 边列宽出一截（正文列＋版心）
MERGED = 1.8                # 并窗（只作旁证；单独出现多是漏界行，col_wide_unsplit 管）
BENIGN_EDGE = 0.42          # 正常半叶：贴图边的半条版心常被认成一窄窗，且外侧几乎没余宽
BENIGN_STRIP = 0.1
MIN_COLS = 7                # 列数太少（表页、题签页）不判
IRREGULAR = 3               # 列宽偏离中位 >25% 的窗 ≥ 这么多：版面不规则，不判


def split_offset_signals(xs: list[float], width: float) -> list[str] | None:
    """xs：一页的竖线 x（任一原点，升序或降序都行）；width：页图宽。

    返回命中的信号说明（空表＝没问题）；版面不规则、判不了时返回 None。"""
    xs = sorted(float(x) for x in xs)
    n = len(xs) - 1
    if n < MIN_COLS:
        return None
    raw = [b - a for a, b in zip(xs, xs[1:])]
    pitch = sorted(raw)[n // 2]
    if pitch <= 0:
        return None
    w = [x / pitch for x in raw]
    if sum(abs(x - 1) > 0.25 for x in w) >= IRREGULAR:
        return None
    strip = [xs[0] / pitch, (width - xs[-1]) / pitch]
    out = []
    if any(BANXIN_WIN[0] <= w[i] <= BANXIN_WIN[1] for i in (0, 1, n - 2, n - 1)):
        out.append("版心窄窗进了列网格")
    for i in (0, n - 2):
        if (HALF_COL[0] <= w[i] <= HALF_COL[1] and HALF_COL[0] <= w[i + 1] <= HALF_COL[1]
                and HALF_PAIR[0] <= w[i] + w[i + 1] <= HALF_PAIR[1]):
            out.append("边上一列被劈成两半")
            break
    if w[0] >= EDGE_WIDE or w[-1] >= EDGE_WIDE:
        out.append("边列过宽")

    def benign(side: int) -> bool:
        return (w[0] if side == 0 else w[-1]) < BENIGN_EDGE and strip[side] < BENIGN_STRIP

    if any(strip[s] >= STRIP_WIDE and not benign(1 - s) for s in (0, 1)):
        out.append("网格外还有一列宽")
    if out and any(x > MERGED for x in w[:2] + w[-2:]):
        out.append("边上并窗")
    return out


def split_offset_flag(xs: list[float], width: float) -> str | None:
    """命中就返回一条页旗文字（`split_offset_suspect：…`），否则 None。"""
    sig = split_offset_signals(xs, width)
    if not sig:
        return None
    return f"{FLAG}：疑似中缝切偏（{'、'.join(sig)}），请先查拆页（check_splits），别按错位硬切"
