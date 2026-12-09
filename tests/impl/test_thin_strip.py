"""thin_strip_fix：笔画分离字（二、三）被切成细条时，把格线挪到字间隙。"""
from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.impl.keben import thin_strip


def _col():
    """列图 100×420：字 A [10,110]、「二」两横 [130,140]｜[165,175]、字 B [200,300]（中间有一道缝）、字 C [320,410]。"""
    img = np.full((420, 100), 255, np.uint8)
    for a, b in ((10, 110), (130, 140), (165, 175), (200, 245), (262, 300), (320, 410)):
        img[a:b, 10:90] = 0
    # 现切法：「二」的第一横单独成格（高 10），第二横并进下一格
    cells = [NS(slot=1, y0=5., y1=115., x0=5., x1=95.),
             NS(slot=2, y0=125., y1=145., x0=40., x1=60.),
             NS(slot=3, y0=160., y1=300., x0=5., x1=95.),
             NS(slot=4, y0=315., y1=415., x0=5., x1=95.)]
    return img, cells


def test_shift_to_char_gap():
    img, cells = _col()
    moves, log = thin_strip.shift_boundaries(cells, img)
    # 候选缝 [176,200)（二｜B 之间）和 [245,262)（B 内部）：前者让两格高 ≈50/100，后者两格 ≥ 阈值但偏差更大
    assert moves and 2 in moves and 3 in moves
    y0, y1, _, _ = moves[2]
    assert 170 <= y1 <= 180
    assert moves[3][0] >= 176
    assert "thin_strip_fix" in log[0]


def test_normal_column_untouched():
    img = np.full((420, 100), 255, np.uint8)
    cells = []
    for i in range(4):
        img[10 + i * 100:100 + i * 100, 10:90] = 0
        cells.append(NS(slot=i + 1, y0=5. + i * 100, y1=105. + i * 100, x0=5., x1=95.))
    assert thin_strip.shift_boundaries(cells, img) == ({}, [])
