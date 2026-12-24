"""圆圈／墨钉判别（symbol_guard）：合成图，不读真书数据。"""
import numpy as np

from open_guji_cv.utils.symbol_guard import BLOCK, RING, classify_symbol


def _canvas(n=96):
    return np.full((n, n), 255, np.uint8)


def _ring(thick=5, gap=False):
    g = _canvas()
    yy, xx = np.mgrid[:96, :96]
    r = np.hypot(yy - 47.5, xx - 47.5)
    g[(r < 36) & (r > 36 - thick)] = 0
    if gap:
        g[44:52, 80:] = 255
    return g


def test_ring_and_broken_ring():
    assert classify_symbol(_ring())[0] == RING
    assert classify_symbol(_ring(gap=True))[0] == RING


def test_solid_block():
    g = _canvas(); g[20:76, 20:76] = 0
    assert classify_symbol(g)[0] == BLOCK


def test_chars_not_flagged():
    # 口：方环，角在环外，不是圆
    g = _canvas(); g[20:76, 20:76] = 0; g[28:68, 28:68] = 255
    assert classify_symbol(g)[0] is None
    # 日：中间有横
    g2 = g.copy(); g2[46:50, 28:68] = 0
    assert classify_symbol(g2)[0] is None
    # 二：两横
    g3 = _canvas(); g3[30:36, 20:76] = 0; g3[60:66, 14:82] = 0
    assert classify_symbol(g3)[0] is None


def test_tiny_or_empty():
    assert classify_symbol(_canvas())[0] is None
