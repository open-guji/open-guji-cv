"""cut_gate.edge_ink_min：框上／下沿外条带墨率旗 cell_edge_ink。"""
import numpy as np

from open_guji_cv.gates.cell_foreign import edge_ink


def test_edge_ink_band_above_and_below():
    g = np.full((100, 100), 255, np.uint8)
    g[30:40, 20:80] = 0                                  # 框上沿外紧贴一截笔画
    up, dn = edge_ink(g, (20, 40, 80, 80), 6)
    assert up > 0.9 and dn == 0.0
    up2, dn2 = edge_ink(g, (20, 10, 80, 30), 6)           # 条带在笔画下方：下沿 6 行里 0…
    assert up2 == 0.0 and dn2 > 0.9


def test_edge_ink_page_edge_is_zero():
    g = np.zeros((50, 50), np.uint8)
    assert edge_ink(g, (5, 0, 45, 20), 3)[0] == 0.0       # 页顶外没有条带
