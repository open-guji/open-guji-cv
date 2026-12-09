"""extractor.partition_strip(head_keep)：单字高连通体只有头上一小截被格线切进上格时整块归下格（殿本第3册 37:2「唐」，2026-12-09）。"""
import numpy as np

from open_guji_cv.clustering.extractor import partition_strip

H, W, CELL = 260, 60, 90.0


def _bounds():
    z = np.zeros(W)
    return [(z + 10, z + 100, False, False), (z + 100, z + 190, False, False)]


def _strip(y0: int, y1: int) -> np.ndarray:
    s = np.full((H, W), 255, np.uint8)
    s[y0:y1, 10:50] = 0
    return s


def test_head_cut_by_default():
    o = partition_strip(_strip(82, 170), _bounds(), CELL)
    assert (o[82:100, 20] == 0).all() and (o[100:170, 20] == 1).all()


def test_head_keep_moves_whole_char_to_lower_cell():
    o = partition_strip(_strip(82, 170), _bounds(), CELL, head_keep=True)
    assert (o[82:170, 20] == 1).all()


def test_head_keep_leaves_two_stuck_chars_alone():
    # 两字粘成一块（高两格）：上格伸进去很深，仍按格界切开
    o = partition_strip(_strip(40, 180), _bounds(), CELL, head_keep=True)
    assert (o[40:100, 20] == 0).all() and (o[100:180, 20] == 1).all()
