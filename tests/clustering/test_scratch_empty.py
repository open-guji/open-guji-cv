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


# ── scratch_verdict：只有「一道直线」才记空，带分叉／点／横出笔头的留框待审（脉经 2:23:5:12b「中」左半，2026-12-24）──
from open_guji_cv.clustering.extractor import scratch_verdict


def test_pure_vertical_line_is_sure():
    p = _canvas(75, 20)
    cv2.line(p, (10, 2), (10, 72), 0, 2)
    assert scratch_verdict(p, CELL_H) == "sure"


def test_dotted_vertical_line_is_sure():
    p = _canvas(80, 20)
    for y in range(2, 78, 8):
        cv2.line(p, (10, y), (10, y + 4), 0, 2)
    assert scratch_verdict(p, CELL_H) == "sure"


def test_vertical_with_branch_and_dot_is_unsure():
    """「中」的左半：竖＋腰上一撇＋右边一点——像字不像划痕，不能记空。"""
    p = _canvas(80, 40)
    cv2.line(p, (6, 2), (6, 76), 0, 2)
    cv2.line(p, (6, 36), (16, 36), 0, 2)
    cv2.circle(p, (22, 30), 1, 0, -1)
    assert scratch_verdict(p, CELL_H) == "unsure"


def test_vertical_stroke_with_horizontal_stubs_is_unsure():
    p = _canvas(80, 30)
    cv2.line(p, (8, 2), (8, 76), 0, 2)
    for y in (6, 30, 60):
        cv2.line(p, (8, y), (18, y), 0, 2)
    assert scratch_verdict(p, CELL_H) == "unsure"


def test_not_thin_is_none():
    p = _canvas(75, 20)
    cv2.line(p, (15, 2), (4, 72), 0, 7)
    assert scratch_verdict(p, CELL_H) is None
