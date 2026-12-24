"""`fat_edge`（书级 `border_detect.fat_edge`，全上古文 001 p161）：页边黑边带（粗外条）的倾角由噪声定，
细界行中位倾角才可信；网格版框位置从条中心挪到内缘。"""
import numpy as np

from open_guji_cv.seg.lines import LineMatch, refit_fat_edge, to_inner_edge, fix_fat_edges

H, W = 1200, 800
BAND0, BAND1 = 100, 180        # 粗条 x 100~180（中心 140，宽 80）


def _mask(slope=0.0):
    m = np.zeros((H, W))
    for y in range(H):
        dx = int(round(slope * (y - H / 2)))
        m[y, BAND0 + dx:BAND1 + dx] = 1.0
    return m


def _thin(slope, n=4):
    return [LineMatch(position=300.0 + 100 * k, slope=slope, score=300.0, width=4.0, proj=0.0) for k in range(n)]


def test_fat_edge_with_wild_slope_uses_thin_median():
    sel = LineMatch(position=140.0, slope=-0.0172, score=58.0, width=80.0, proj=0.0)
    out = refit_fat_edge(_mask(-0.004), sel, "right", _thin(-0.004))
    assert out.slope == -0.004
    assert abs(out.position - 140.0) <= 20


def test_small_slope_gap_unchanged():
    sel = LineMatch(position=140.0, slope=-0.006, score=58.0, width=80.0, proj=0.0)
    assert refit_fat_edge(_mask(), sel, "right", _thin(-0.004)) is sel


def test_thin_edge_or_few_thin_lines_unchanged():
    thin_sel = LineMatch(position=140.0, slope=-0.0172, score=300.0, width=5.0, proj=0.0)
    assert refit_fat_edge(_mask(), thin_sel, "right", _thin(-0.004)) is thin_sel
    fat = LineMatch(position=140.0, slope=-0.0172, score=58.0, width=80.0, proj=0.0)
    assert refit_fat_edge(_mask(), fat, "right", _thin(-0.004, n=2)) is fat


def test_to_inner_edge_moves_half_width_toward_center():
    fat = LineMatch(position=140.0, slope=0.0, score=58.0, width=80.0, proj=0.0)
    assert to_inner_edge(fat, "right").position == 180.0
    assert to_inner_edge(fat, "left").position == 100.0
    thin = LineMatch(position=140.0, slope=0.0, score=300.0, width=5.0, proj=0.0)
    assert to_inner_edge(thin, "right") is thin


def test_fix_fat_edges_only_touches_ends():
    mid = _thin(-0.004, n=5)
    left = LineMatch(position=140.0, slope=-0.0172, score=58.0, width=80.0, proj=0.0)
    lines = [left] + mid
    out = fix_fat_edges(_mask(-0.004), lines)
    assert out[0].slope == -0.004 and out[1:] == mid


def test_low_score_wide_band_not_treated_as_bar():
    """分数低（< FAT_EDGE_MIN_SCORE）的宽带是字带／弱候选（001 p154 右缘：宽 142、分 10、倾角 −0.035）：不改倾角。"""
    sel = LineMatch(position=140.0, slope=-0.0348, score=10.0, width=142.0, proj=0.0)
    assert refit_fat_edge(_mask(-0.004), sel, "right", _thin(-0.004)) is sel


def test_grid_inner_edge_option_skips_band_far_from_page_edge():
    """网格选槽：版框候选离页边超过页宽 FAT_EDGE_EDGE_FRAC（001 p76 右缘 b 离页边 882/4296＝字带）不试内缘。"""
    from open_guji_cv.seg import grid
    from open_guji_cv.seg.lines import FAT_EDGE_EDGE_FRAC
    w = 4296
    assert (w - 1 - 3414) > FAT_EDGE_EDGE_FRAC * w          # p76 b：远离页边，不当黑边带
    assert (w - 1 - 3860) <= FAT_EDGE_EDGE_FRAC * w         # p120 b：离页边 436px，仍是黑边带
    assert 627 <= FAT_EDGE_EDGE_FRAC * w                    # p161 a：左缘 627px，仍是黑边带
    assert grid.FAT_EDGE_EDGE_FRAC == FAT_EDGE_EDGE_FRAC
