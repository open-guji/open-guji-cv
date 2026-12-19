"""seg/jiazhu_pair：大字格里并排两个小字（夹注与大字交界，后汉书线 T3，2026-12-19）。造数据，不读真书。"""
import numpy as np

from open_guji_cv.seg.jiazhu_pair import candidates_in_column, cell_box, near_jiazhu, pair_in_cell

W_PAGE = 400          # 页宽；格宽 200、格高 120，x 离右缘 50–250
CW, CH = 200, 120


def _page():
    return np.zeros((1200, W_PAGE), bool)


def _quad(y0, kind="char", pos=1, order=1, half=None):
    """产物格四角 quad_page（x 离右缘）。half＝'a' 右半 / 'b' 左半。"""
    xa, xb = 50, 250
    if half == "a":
        xb = 150
    elif half == "b":
        xa = 150
    return dict(kind=kind, pos=pos, order=order, quad_page=[[xb, y0], [xa, y0], [xa, y0 + CH], [xb, y0 + CH]])


def _ink(g, y0, xl, xr, h0=0.15, h1=0.85):
    g[int(y0 + CH * h0):int(y0 + CH * h1), xl:xr] = True


def test_cell_box_uses_w_minus_x():
    c = _quad(100)
    assert cell_box(c, W_PAGE) == (150, 100, 350, 220)


def test_two_small_chars_side_by_side_hit():
    g = _page()
    # 格 x 图像坐标 150–350；右行小字 x 270–320（宽 .25），左行 x 170–220，缝 50＝0.25 格宽，跨度 150＝0.75
    _ink(g, 100, 170, 220)
    _ink(g, 100, 270, 320)
    r = pair_in_cell(g, 150, 100, 350, 220)
    assert r and r["strict"] and r["gap"] >= 0.12


def test_single_glyph_not_hit():
    g = _page()
    _ink(g, 100, 200, 300)
    assert pair_in_cell(g, 150, 100, 350, 220) is None


def test_narrow_gap_left_right_radical_rejected_by_default_gap():
    g = _page()
    _ink(g, 100, 160, 245)      # 左偏旁
    _ink(g, 100, 255, 340)      # 右偏旁，缝 10＝0.05 格宽 < 0.09
    assert pair_in_cell(g, 150, 100, 350, 220) is None


def test_gap_between_loose_and_strict_is_loose_only():
    g = _page()
    _ink(g, 100, 165, 245)      # 缝 = 255-245=10？改成 0.10：20px
    _ink(g, 100, 265, 345)
    r = pair_in_cell(g, 150, 100, 350, 220)
    assert r and not r["strict"] and 0.09 <= r["gap"] < 0.12


def test_candidates_only_next_to_jiazhu_run():
    g = _page()
    cells = [_quad(100, "char", 1, 1), _quad(220, "char", 2, 2),
             _quad(340, "jiazhu_a", 3, 3, "a"), _quad(340, "jiazhu_b", 3, 4, "b")]
    for y0 in (100, 220):
        _ink(g, y0, 170, 220)
        _ink(g, y0, 270, 320)
    got = candidates_in_column(cells, g, W_PAGE)
    assert [c["pos"] for c in got] == [2]          # 只有紧挨夹注的第 2 格；第 1 格虽同形但不挨段


def test_blank_between_still_counts_as_near():
    cells = [_quad(100, "char", 1, 1), _quad(220, "blank", 2, 2), _quad(340, "jiazhu_a", 3, 3, "a")]
    assert near_jiazhu(cells, 0)
    assert not near_jiazhu([_quad(100, "char", 1, 1), _quad(220, "char", 2, 2)], 0)
