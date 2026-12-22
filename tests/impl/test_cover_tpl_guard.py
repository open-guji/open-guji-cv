"""cover_tpl_dp 守卫：版框黑条（又细又高的连通块）不当字（三国志 08:9:1「欽定四庫全書」6 个窗压在黑条上）。"""
import numpy as np

from open_guji_cv.impl.wenben import tpl_dp


def test_thin_bar_found_and_chars_not():
    ink = np.zeros((2500, 200), bool)
    ink[:, 20:36] = True                         # 贯穿全列的黑条，宽 16px＝0.13em
    assert tpl_dp.thin_bar(ink, 120.0) > 15
    chars = np.zeros((2500, 200), bool)
    for a in range(100, 2000, 250):
        chars[a:a + 130, 40:170] = True           # 一列大字，每字一块（宽 130px > 0.5em）
        chars[a:a + 130, 100:104] = True
    assert tpl_dp.thin_bar(chars, 120.0) < 1.5


def test_thin_bar_ignores_wide_smear():
    ink = np.zeros((2500, 200), bool)
    ink[700:1500, 10:190] = True                  # 印泥大斑块：高但宽
    assert tpl_dp.thin_bar(ink, 120.0) == 0.0


def test_rev_bumped():
    assert tpl_dp.REV >= 4
