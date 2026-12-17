"""extractor.is_end_cell_junk 的 one_abs 逃生口（cell_shrink.tail_one_abs，全唐文列端「一」，2026-11-05）。"""
import numpy as np

from open_guji_cv.clustering.extractor import is_end_cell_junk

W, H, CELL_H = 340, 250, 240.0


def _cell(x0: int, x1: int, y0: int, y1: int) -> np.ndarray:
    p = np.full((H, W), 255, np.uint8)
    p[y0:y1, x0:x1] = 0
    return p


def test_centered_short_stroke_is_one_only_with_switch():
    p = _cell(75, 265, 100, 118)          # 宽 0.56 墙距、高 18px、居中：嘉慶本列尾「一」
    assert is_end_cell_junk(p, CELL_H) is True
    assert is_end_cell_junk(p, CELL_H, one_abs=True) is False


def test_frame_like_strokes_stay_junk():
    off_center = _cell(119, 301, 195, 213)  # 偏右 0.19 墙距（双边框内线残段，005:117:1:22）
    too_wide = _cell(2, 290, 215, 231)      # 宽 0.85 墙距（贴下框的内框线，006:125:2:22）
    for p in (off_center, too_wide):
        assert is_end_cell_junk(p, CELL_H, one_abs=True) is True


def test_stroke_touching_patch_edge_stays_junk():
    p = _cell(75, 265, H - 20, H - 2)
    assert is_end_cell_junk(p, CELL_H, one_abs=True) is True


def test_tail_one_abs_merges_broken_stroke():
    """断成两截的「一」（每截 < 0.45 墙距）并块后按绝对量放行；两小块各自在远处（不并）仍是渣（GUJI-792）。"""
    import numpy as np
    W, H = 250, 180
    p = np.full((H, W), 255, np.uint8)
    p[80:106, 100:207] = 0          # 右截 107 宽
    p[95:105, 45:98] = 0            # 左截 53 宽，竖向重叠、间隙 2px
    assert is_end_cell_junk(p, float(H)) is True                   # 不开 one_abs：照旧判渣
    assert is_end_cell_junk(p, float(H), one_abs=True) is False
    q = np.full((H, W), 255, np.uint8)
    q[80:106, 150:245] = 0
    q[95:105, 3:40] = 0             # 隔得远（>0.12 墙距）、且合起来太宽不居中 → 不并
    assert is_end_cell_junk(q, float(H), one_abs=True) is True


def test_thin_solid_one_rescued_but_sparse_thin_stays_junk():
    """偏薄的「一」（高 12–13px，全上古文 007:7:5，实心 0.64）放行；同高但稀疏的灰痕仍是渣（GUJI-792，2026-12-16）。"""
    solid = _cell(75, 265, 100, 113)                     # 高 13、实心
    assert is_end_cell_junk(solid, CELL_H, one_abs=True) is False
    too_thin = _cell(75, 265, 100, 111)                  # 高 11 < 12：仍判渣
    assert is_end_cell_junk(too_thin, CELL_H, one_abs=True) is True
    sparse = np.full((H, W), 255, np.uint8)
    sparse[100:113, 75:265] = 0
    sparse[:, 75:265][100:113, ::3] = 255                # 竖向间隔挖空，填充降到 ~0.3
    sparse[100:113, 75:265][:, 1::3] = 255
    assert is_end_cell_junk(sparse, CELL_H, one_abs=True) is True
