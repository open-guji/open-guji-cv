"""cell_shrink.own_ink_trim：只抹块状邻字笔画，只收不放。"""
import numpy as np

from open_guji_cv.steps.cell_shrink import CellShrinkParams, _own_ink_trim


class _Cell:
    y0, y1 = 100.0, 200.0


def _patch(h=160, w=60):
    p = np.full((h, w), 255, np.uint8)
    p[30:80, 10:50] = 0          # 本字（y 130–180）
    return p


def test_default_on():
    assert CellShrinkParams().own_ink_trim is True


def test_drops_big_neighbor_stroke_and_only_shrinks():
    p = _patch()
    p[0:25, 20:30] = 0            # 邻字笔画：y 70–95，高 25 > 0.12×100，质心在本格外
    box = (5.0, 70.0, 65.0, 230.0)
    q, nb = _own_ink_trim(np.zeros((300, 70), np.uint8), p, box, _Cell())
    assert nb == (15.0, 100.0, 55.0, 150.0)
    assert q.shape == (50, 40)


def test_keeps_small_specks():
    p = _patch()
    p[0:5, 5:8] = 0               # 污点：高 5 < 12，保留
    box = (5.0, 70.0, 65.0, 230.0)
    _, nb = _own_ink_trim(np.zeros((300, 70), np.uint8), p, box, _Cell())
    assert nb == box   # 没有可抹的块，原框不动
