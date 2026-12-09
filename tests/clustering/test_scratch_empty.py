"""extractor.is_scratch（cell_shrink.scratch_empty，康熙字典殿本第3册 74:2 格4a 划痕当字，2026-12-09）。"""
import cv2
import numpy as np

from open_guji_cv.clustering.extractor import is_scratch

CELL_H = 92.0


def _line(thick: int) -> np.ndarray:
    p = np.full((75, 40), 255, np.uint8)
    cv2.line(p, (35, 2), (5, 72), 0, thick)
    return p


def test_thin_diagonal_scratch_is_scratch():
    assert is_scratch(_line(2), CELL_H)


def test_real_stroke_thickness_is_not_scratch():
    assert not is_scratch(_line(7), CELL_H)       # 刻本最细笔画 ≥0.06 格高 ≈ 5.5px


def test_blank_patch_is_not_scratch():
    assert not is_scratch(np.full((20, 20), 255, np.uint8), CELL_H)


def test_scratch_thick_threshold_covers_title_box_edge():
    """书名框上沿细线＋弧角（粗处约 0.0508 格高）也算细墨；真笔画 ≥0.0595。"""
    p = np.full((22, 98), 255, np.uint8)
    cv2.line(p, (10, 3), (90, 3), 0, 2)
    assert is_scratch(p, 91.5)
