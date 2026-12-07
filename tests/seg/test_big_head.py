"""seg/big_head：字头大字（占 2 小字行×整列宽）被小字格网劈成上下两半，并格配对（2026-12-07，康熙字典）。"""
import numpy as np

from open_guji_cv.seg.big_head import find_pairs, pair_ok

W, P = 190, 94


def _glyph(h_total: int, y0: int, w: int = 160):
    """整宽方大字：一个实心方块够用（判据只看墨外接框与跨线）。"""
    g = np.zeros((600, W), bool)
    g[y0:y0 + h_total, (W - w) // 2:(W - w) // 2 + w] = True
    return g


def test_pair_ok_big_square_glyph_across_cut():
    g = _glyph(160, 20)
    assert pair_ok(g, 0, 100, 200, 0, W, P) is not None


def test_pair_rejects_narrow_glyph():
    g = _glyph(160, 20, w=60)          # 窄：不是占满列宽的大字（两个正常小字叠着）
    assert pair_ok(g, 0, 100, 200, 0, W, P) is None


def test_pair_rejects_glyph_not_crossing_cut():
    g = np.zeros((600, W), bool)
    g[10:60, 15:175] = True            # 全在上一格里，下一格没墨
    assert pair_ok(g, 0, 100, 200, 0, W, P) is None


def test_find_pairs_two_heads_in_a_run_and_lone_cell():
    g = np.zeros((900, W), bool)
    g[10:170, 15:175] = True           # 头 1：格 0+1（0–190）
    g[200:360, 15:175] = True          # 头 2：格 2+3（190–380）
    spans = [(0, 100), (100, 190), (190, 290), (290, 380), (380, 470)]
    assert find_pairs(g, spans, 0, W, P) == [(0, 1), (2, 3)]


def test_find_pairs_ignores_non_adjacent_cells():
    g = _glyph(160, 20)
    spans = [(0, 100), (140, 230)]     # 中间隔着别的格：不连着不配
    assert find_pairs(g, spans, 0, W, P) == []
