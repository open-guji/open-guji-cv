"""书名框长竖边 `extractor.bracket_vline_mask`（cell_shrink.bracket_vline_cut，KX 12-08）：自造条带，不读真书。"""
import numpy as np

from open_guji_cv.clustering.extractor import bracket_vline_mask

PAGE_W = 1925.0
CELL_H = 92.0


def _strip(h=600, w=192):
    return np.zeros((h, w), bool)


def test_thin_long_line_masked():
    ink = _strip()
    ink[100:330, 95:98] = True            # 3px 宽、2.5 格高：书名框竖边
    m = bracket_vline_mask(ink, CELL_H, PAGE_W)
    assert m[100:330, 95:98].all()
    assert m.sum() == ink.sum()


def test_dotted_line_masked():
    ink = _strip()
    for y in range(100, 330, 8):          # 虚线：每 8 行画 5 行，断口 3 行
        ink[y:y + 5, 40:42] = True
    m = bracket_vline_mask(ink, CELL_H, PAGE_W)
    assert m[100:325, 40:42].sum() == ink[100:325, 40:42].sum()


def test_short_line_kept():
    ink = _strip()
    ink[100:200, 95:98] = True            # 1.1 格高：字的竖画或单格框，不管
    assert not bracket_vline_mask(ink, CELL_H, PAGE_W).any()


def test_thick_stroke_kept():
    ink = _strip()
    ink[100:330, 90:102] = True           # 12px 粗：字头大字的竖笔
    assert not bracket_vline_mask(ink, CELL_H, PAGE_W).any()


def test_line_touching_stroke_only_line_masked():
    ink = _strip()
    ink[100:330, 95:98] = True
    ink[150:160, 60:95] = True            # 一道横画碰到线
    m = bracket_vline_mask(ink, CELL_H, PAGE_W)
    assert m[100:330, 95:98].all()
    assert not m[150:160, 60:93].any()    # 横画只丢贴线的 1px 毛边以外不动
