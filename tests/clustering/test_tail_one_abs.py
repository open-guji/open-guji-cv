"""extractor.is_end_cell_junk 的 one_abs 逃生口（cell_shrink.tail_one_abs，全唐文列端「一」，2026-11-05）。"""
import numpy as np

from open_guji_cv.clustering.extractor import half_one_sides, is_end_cell_junk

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


def test_jiazhu_half_cell_one_rescued_by_half_gap():
    """夹注列尾半格里的小「一」（宽 0.43 墙距、偏中线 0.25 墙距，康熙03 12:5:24、19:4:24，KX 12-22）：
    给了夹注缝位置 half_gap 就按所在半格量宽与居中；不给缝、或半格里有上下叠着的块／贴端的渣，照旧判渣。"""
    Wp, Hp, ch = 202, 110, 94.0
    gap = 101

    def mk(*boxes):
        p = np.full((Hp, Wp), 255, np.uint8)
        for x0, x1, y0, y1 in boxes:
            p[y0:y1, x0:x1] = 0
        return p

    left = mk((8, 94, 50, 63))                                   # 左半格 86×13，居半格中
    right = mk((107, 193, 50, 63))                               # 右半格
    for p in (left, right):
        assert is_end_cell_junk(p, ch, one_abs=True) is True     # 不给缝：整宽口径够不到，照旧判渣
        assert is_end_cell_junk(p, ch, one_abs=True, half_gap=gap) is False
    assert is_end_cell_junk(left, ch, half_gap=gap) is True      # 没开 one_abs 时 half_gap 不起作用（调用方也不传）
    # 断成两截的横（中间一道细缝）也认
    broken = mk((8, 50, 50, 63), (53, 94, 51, 63))
    assert is_end_cell_junk(broken, ch, one_abs=True, half_gap=gap) is False
    # 半格里上下叠着两块（污渍团，SGW 013:101:14）：不是孤「一」
    stacked = mk((8, 50, 40, 54), (8, 94, 55, 72))
    assert is_end_cell_junk(stacked, ch, one_abs=True, half_gap=gap) is True
    # 贴端的横（框线残段）、偏离半格中心的、太窄的：仍是渣
    edge = mk((8, 94, Hp - 14, Hp - 2))
    off = mk((60, 100, 50, 63))
    narrow = mk((40, 70, 50, 63))
    for p in (edge, off, narrow):
        assert is_end_cell_junk(p, ch, one_abs=True, half_gap=gap) is True


def test_half_one_sides_says_which_half_to_keep():
    """只靠半格口径放行的列尾格，拆 a/b 时只发放行的那半（另一半是框线碎屑，039:114:3:22 的左半是 9px 高虚线）：右半＝a、左半＝b。"""
    Wp, Hp, ch, gap = 202, 110, 94.0, 101
    p = np.full((Hp, Wp), 255, np.uint8)
    p[50:63, 107:193] = 0                       # 右半「一」
    p[100:104, 10:90:2] = 0                     # 左半贴下端的虚线碎屑
    assert half_one_sides(p, gap, ch) == ["a"]
    q = np.full((Hp, Wp), 255, np.uint8)
    q[50:63, 8:94] = 0
    assert half_one_sides(q, gap, ch) == ["b"]
    assert half_one_sides(q, 3, ch) == []       # 缝不在格内
