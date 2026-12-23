"""列端框渣剥离只剥「真框渣」（12-23，纳兰词「誌」口心／「二」下横／「舞」灬被误抹）。
真框渣＝最外一格、贴格界外侧带、与字身有缝的薄碎片；字的分离部件（不薄、或与字身 x 重叠大的横条）留着。"""
import numpy as np

from open_guji_cv.clustering.bar_rules import is_stroke_bar, x_overlap_ratio
from open_guji_cv.clustering.extractor import strip_frame_debris

H = 120        # 格高
W = 110


def _patch():
    p = np.full((H + 20, W), 255, np.uint8)
    p[40:80, 30:80] = 0          # 字身
    return p


def test_hairline_dust_at_edge_is_stripped():
    p = _patch(); p[H + 8:H + 10, 5:12] = 0              # 列尾下沿的短薄碎渣
    out = strip_frame_debris(p, 0, H + 10, H, side="bottom")
    assert (out[H + 8:H + 10, 5:12] == 255).all() and (out[40:80, 30:80] == 0).all()


def test_non_thin_part_is_kept():
    """口心类：离字身有缝、在格界带内，但高 ≥0.06 格高（这里 0.1）→ 是字的部件，留着。"""
    p = _patch(); p[H - 4:H + 8, 40:52] = 0
    out = strip_frame_debris(p, 0, H + 10, H, side="bottom")
    assert (out[H - 4:H + 8, 40:52] == 0).all()


def test_small_area_does_not_matter_any_more():
    """旧规则「墨量≤120px」一律抹；现在小墨量但不薄的部件也留（120px 是写死像素）。"""
    p = _patch(); p[H - 2:H + 8, 45:50] = 0               # 5×10=50px，高 0.083
    out = strip_frame_debris(p, 0, H + 10, H, side="bottom")
    assert (out[H - 2:H + 8, 45:50] == 0).all()


def test_head_cell_ignores_bottom_edge_and_tail_cell_ignores_top_edge():
    p = _patch(); p[H + 8:H + 10, 5:12] = 0               # 下沿薄碎渣
    out = strip_frame_debris(p, 0, H + 10, H, side="top")     # 列首格：下沿是邻字，不剥
    assert (out[H + 8:H + 10, 5:12] == 0).all()
    q = _patch(); q[2:4, 5:12] = 0                            # 上沿薄碎渣
    out2 = strip_frame_debris(q, 0, H + 10, H, side="bottom")  # 列尾格：上沿是邻字，不剥
    assert (out2[2:4, 5:12] == 0).all()
    out3 = strip_frame_debris(q, 0, H + 10, H, side="top")
    assert (out3[2:4, 5:12] == 255).all()


def test_er_lower_bar_is_stroke_not_debris():
    """「二」的下横：与字身（上横）x 重叠满、宽度相当、有粗度（≥0.04 格高）→ 字画。"""
    p = np.full((H + 20, W), 255, np.uint8)
    p[50:58, 30:80] = 0           # 上横（最大块）
    p[H - 2:H + 5, 32:78] = 0     # 下横，高 7（0.058），宽 46
    out = strip_frame_debris(p, 0, H + 10, H, side="bottom")
    assert (out[H - 2:H + 5, 32:78] == 0).all()


def test_bar_rules():
    assert x_overlap_ratio(32, 46, 30, 80) == 1.0
    assert x_overlap_ratio(0, 20, 30, 80) == 0.0
    assert is_stroke_bar(32, 46, 7, 30, 80, 120, 110)
    assert not is_stroke_bar(32, 10, 7, 30, 80, 120, 110)      # 短划
    assert not is_stroke_bar(0, 110, 7, 30, 80, 120, 110)      # 贯穿整格的线
    assert not is_stroke_bar(32, 46, 2, 30, 80, 120, 110)      # 发丝线
