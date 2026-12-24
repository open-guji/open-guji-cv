"""抬头列窗口上界上提（P0-B，seg.head_extend）。合成页图：白底，列＝两条竖线之间，字＝实心块。"""
import numpy as np

from open_guji_cv.seg.frame_types import VLine
from open_guji_cv.seg.head_extend import head_extension
from open_guji_cv.seg.warp import ColumnWindow

PH, PW = 900, 400


def _win(top_y):
    # 新坐标系右上角原点：x 向左增；两线之间 160 宽
    return ColumnWindow(col=1, left=VLine(260.0, 0.0), right=VLine(100.0, 0.0), top_y=float(top_y), bottom_y=800.0,
                        border_top_y=300.0, border_bottom_y=780.0, raised=True, head_raise_inner_y=float(top_y) + 30)


def _page(blocks):
    g = np.full((PH, PW), 255, np.uint8)
    for y0, y1 in blocks:
        g[y0:y1, 150:230] = 0
    return g


def test_extends_over_whole_char_above_window_with_gap():
    """窗口切在第二个字里，第一个字隔着 40 行空白在上面：两个字都纳入，上界在最顶墨上 8 行。"""
    g = _page([(100, 200), (240, 340)])
    up = head_extension(g, _win(300), 360)
    assert 190 <= up <= 200 + 8             # 300 → 约 92（100−8）


def test_no_ink_adjacent_leaves_window():
    g = _page([(100, 200)])
    assert head_extension(g, _win(300), 360) == 0.0


def test_frame_band_stops():
    g = _page([(220, 340)])
    g[190:194, 100:260] = 0                  # 版框横带（整行墨）
    up = head_extension(g, _win(300), 360)
    assert 60 <= up <= 90                    # 到 220−8，不含框带


def test_capped_by_max_px():
    g = _page([(40, 140), (150, 250), (260, 340)])
    assert head_extension(g, _win(300), 120) <= 120


def test_head_extend_rev_only_in_dump_when_on():
    """2026-12-21 起缺省开 360（带 head_extend_rev，缺省值本身不进 dump）；显式关（0）时去 head_extend_rev。"""
    from open_guji_cv.seg.head_extend import HEAD_EXTEND_REV
    from open_guji_cv.steps.column_warp import ColumnWarpParams
    default = ColumnWarpParams().model_dump()
    assert "head_extend" not in default and default["head_extend_rev"] == HEAD_EXTEND_REV
    off = ColumnWarpParams(head_extend=0.0).model_dump()
    assert off["head_extend"] == 0.0 and "head_extend_rev" not in off
    custom = ColumnWarpParams(head_extend=240).model_dump()
    assert custom["head_extend"] == 240 and custom["head_extend_rev"] == HEAD_EXTEND_REV
