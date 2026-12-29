"""隔着格线的两块墨并不并、贴着格边的末横留不留。"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.impl.table import table_cut as tc


def _cells(monkeypatch, scores):
    """上格一块、下格一块，都贴着中间的格线；`scores`：合起来、上块、下块各像一个字多少。"""
    ink = np.zeros((100, 40), bool)
    ink[30:49, 5:35] = ink[51:70, 5:35] = True
    work = [tc._Work.__new__(tc._Work) for _ in range(2)]
    for w, y in zip(work, (0, 50), strict=True):
        w.sub, w.X0, w.Y0 = ink[y:y + 50], 0, y
    monkeypatch.setattr(tc, "read_chars", lambda name, views: [[("字", s)] for s in scores])
    return work, ((0, (5, 30, 35, 49)), (1, (5, 51, 35, 70)))


@pytest.mark.parametrize(("scores", "one"), [((0.9, 0.5, 0.6), True), ((0.5, 0.95, 0.9), False)])
def test_one_across(monkeypatch, scores, one):
    work, pair = _cells(monkeypatch, scores)
    assert tc._one_across("x", work, pair) is one


def _stroke(line_y: int | None, *, thick: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """一格：里头两短横、格边（第 80 行）上一长横；`line_y`：细线画在哪一行。"""
    ink, poly = np.zeros((110, 170), bool), np.zeros((110, 170), np.uint8)
    poly[10:81, 10:160] = 1
    ink[40:46, 60:110] = ink[60:66, 60:110] = True
    ink[80 - thick // 2:81 + thick // 2, 30:130] = True
    if line_y is not None:
        ink[line_y:line_y + 3, 35:125] = True
    return ink, poly


@pytest.mark.parametrize(("line_y", "thick", "kept"), [
    (94, 7, True),       # 线整段在外侧
    (None, 7, True),     # 看不见线，这一横够粗
    (None, 3, False),    # 看不见线，这一横细：它就是线
])
def test_last_stroke_on_the_edge(line_y, thick, kept):
    ink, poly = _stroke(line_y, thick=thick)
    assert bool(tc._last_strokes(ink, poly, 21, 149, 9)[80, 40:120].all()) is kept
