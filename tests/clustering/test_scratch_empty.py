"""extractor.is_scratch／is_title_bar／scratch_flags（cell_shrink.scratch_empty，殿本第3册 74:2 划痕、37:2 书名框上沿；KX 整册 A/B 校准，2026-12-09）。"""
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


# ── scratch_flags：细长竖条一律不记空，打 scratch_suspect 留框待审（CV0 12-24 定；脉经 2:23:5:12b「中」左半、全上古 024 半格）──
from open_guji_cv.clustering.extractor import scratch_flags


def test_pure_vertical_line_kept_as_suspect():
    p = _canvas(75, 20)
    cv2.line(p, (10, 2), (10, 72), 0, 2)
    assert scratch_flags(p, CELL_H) == ["scratch_suspect"]


def test_dotted_vertical_line_kept_as_suspect():
    p = _canvas(80, 20)
    for y in range(2, 78, 8):
        cv2.line(p, (10, y), (10, y + 4), 0, 2)
    assert scratch_flags(p, CELL_H) == ["scratch_suspect"]


def test_vertical_with_branch_and_dot_kept_as_suspect():
    """「中」的左半：竖＋腰上一撇＋右边一点。"""
    p = _canvas(80, 40)
    cv2.line(p, (6, 2), (6, 76), 0, 2)
    cv2.line(p, (6, 36), (16, 36), 0, 2)
    cv2.circle(p, (22, 30), 1, 0, -1)
    assert scratch_flags(p, CELL_H) == ["scratch_suspect"]


def test_not_thin_has_no_flag():
    p = _canvas(75, 20)
    cv2.line(p, (15, 2), (4, 72), 0, 7)
    assert scratch_flags(p, CELL_H) == []


# ── title_bar 也不再记空（CV0 12-24 定 B；cell_shrink 里 title_bar 命中只打 scratch_suspect 留框待审）──
def test_title_bar_detector_still_fires_on_flat_bar_so_cell_shrink_must_not_empty_it():
    """全上古 024:108:6:2 是「三」的末笔（宽 93、高 30 的扁块），与真书名框上沿同形；探测器分不开，所以这一路只许留框打旗。"""
    p = _canvas(30, 93)
    cv2.line(p, (0, 15), (92, 15), 0, 2)             # 一道满宽的细横
    assert is_title_bar(p, CELL_H, 100.0)
