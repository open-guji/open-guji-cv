"""列端的一块扁墨是不是「二」「三」的一横（`seg/char_bar.py`）：2c 抹版框时留住，2d 首末格外的并进来。自造图。"""
import numpy as np
import pytest

from open_guji_cv.impl.keben.column import clean_column
from open_guji_cv.seg.char_bar import char_bar_kept
from open_guji_cv.seg.end_absorb import bar_outside

W = 200


def _ink(*bars, h=400):
    ink = np.zeros((h, W), bool)
    for y0, y1, x0, x1 in bars:
        ink[y0:y1, x0:x1] = True
    return ink


THREE = [(40, 54, 70, 130), (78, 92, 72, 128), (120, 138, 40, 160)]      # 「三」：顶横离顶 40 行


def test_top_bar_of_three_is_kept():
    assert char_bar_kept(_ink(*THREE), 54) == 39


def test_frame_outside_the_bar_is_still_removed():
    assert char_bar_kept(_ink((5, 20, 0, W), *THREE), 54) == 39


def test_two_bars_erased_are_both_kept():
    assert char_bar_kept(_ink(*THREE), 92) == 39


def test_half_column_note():
    """夹注：右半行「三」的顶横，左半行是别的字。"""
    ink = _ink((40, 50, 130, 165), (65, 75, 130, 165), (95, 107, 115, 185), (70, 140, 20, 80))
    assert char_bar_kept(ink, 50) == 39


@pytest.mark.parametrize("bars", [
    [(40, 50, 0, W), (78, 92, 72, 128)],                                       # 通栏框线
    [(40, 50, 10, 60), (40, 50, 80, 125), (40, 50, 150, 190), (78, 92, 72, 128)],   # 磨成几截的框线
    [(40, 50, 20, 75), (42, 50, 110, 190), (70, 80, 20, 75), (70, 80, 110, 190)],   # 断成左右两截的双线
    [(40, 54, 0, 50), (78, 92, 72, 128)],                                      # 偏在一边
    [(40, 54, 70, 130), (78, 170, 72, 128)],                                   # 里面紧接着的是字身，不是横
    [(20, 34, 70, 130), (90, 104, 72, 128)],                                   # 离里面那道横太远
])
def test_frame_remains_are_not_kept(bars):
    assert char_bar_kept(_ink(*bars), 54) == 54


def test_nothing_to_remove():
    assert char_bar_kept(_ink(*THREE), 0) == 0


def test_clean_column_keeps_the_bar_at_both_ends():
    """「三」离列端近：旧法把顶横（底横）当内缩的框线抹掉。"""
    img = np.full((1200, W), 255, np.uint8)
    for y0, y1, x0, x1 in [(20, 34, 70, 130), (58, 72, 72, 128), (100, 118, 40, 160)]:
        img[y0:y1, x0:x1] = 0
        img[1200 - y1:1200 - y0, x0:x1] = 0
    img[300:900:120, 60:140] = 0
    out, d = clean_column(img)
    assert (out[20:34, 75:125] == 0).all() and (out[1200 - 34:1200 - 20, 75:125] == 0).all(), d


def test_bar_outside_the_end_cells():
    ink = _ink(*THREE)
    assert bar_outside(ink, 56, 170, "head", 118) == 17
    assert bar_outside(ink, 56, 170, "head", 80) == 0                  # 延框会超过 1.45 个字距
    assert bar_outside(ink[::-1], 230, 344, "tail", 118) == 17
    assert bar_outside(_ink((40, 50, 0, W), *THREE[1:]), 56, 170, "head", 118) == 0
