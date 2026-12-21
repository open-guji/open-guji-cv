"""seg/ink_center：界行按字墨重定心（col_ink_recenter）的合成数据测试。"""
import numpy as np

from open_guji_cv.seg.ink_center import _band_centers


def _profile(centers, width=1000, glyph=14):
    p = np.zeros(width)
    for c in centers:
        p[c - glyph:c + glyph] = 100.0
    return p


def test_band_centers_follow_ink_not_old_positions():
    true = [150, 400, 650, 900]
    prof = _profile(true)
    olds = [c + 60 for c in true]          # 旧格网整体偏 60px（约 0.25 列距）
    got = _band_centers(prof, olds, 250.0)
    assert got is not None
    assert all(abs(g - t) <= 6 for g, t in zip(got, true))


def test_band_centers_spacing_constraint_bridges_empty_column():
    true = [150, 400, 650, 900]
    prof = _profile([150, 650, 900])       # 第二列空
    got = _band_centers(prof, [160, 410, 660, 910], 250.0)
    assert got is not None
    assert abs(got[1] - 400) <= 40
