"""extractor.is_scratch／is_title_bar（cell_shrink.scratch_empty，殿本第3册 74:2 划痕、37:2 书名框上沿；KX 整册 A/B 校准，2026-12-09）。"""
import cv2
import numpy as np

from open_guji_cv.clustering.extractor import is_scratch, is_title_bar

CELL_H = 92.0


def _canvas(h, w):
    return np.full((h, w), 255, np.uint8)


def test_thin_tall_line_is_scratch():
    p = _canvas(75, 20)
    cv2.line(p, (15, 2), (4, 72), 0, 2)
    assert is_scratch(p, CELL_H)


def test_thin_horizontal_bar_char_yi_is_not_scratch():
    p = _canvas(9, 70)
    cv2.line(p, (2, 4), (68, 4), 0, 2)             # 「一」：宽 70 高 9，粗 0.04 格高但横条
    assert not is_scratch(p, CELL_H)


def test_thick_stroke_is_not_scratch():
    p = _canvas(75, 20)
    cv2.line(p, (15, 2), (4, 72), 0, 7)
    assert not is_scratch(p, CELL_H)


def test_blank_patch_is_not_scratch():
    assert not is_scratch(_canvas(20, 20), CELL_H)


def test_title_bar_full_width_flat_thin():
    p = _canvas(20, 98)
    cv2.line(p, (2, 3), (96, 3), 0, 2)
    assert is_title_bar(p, CELL_H, 100.0)


def test_short_yi_in_solo_cell_is_not_title_bar():
    p = _canvas(9, 70)
    cv2.line(p, (2, 4), (68, 4), 0, 2)
    assert not is_title_bar(p, CELL_H, 100.0)       # 宽 70 < 0.9×100
