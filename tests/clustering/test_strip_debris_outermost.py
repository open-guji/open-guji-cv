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


def test_bar_rules_wide_top_bar_overlap_uses_smaller_width():
    """顶横比字身宽（不、百、石）：按横条宽算重叠只有 0.5–0.74，改按较小者算后字身整个被盖住＝1.0。"""
    assert x_overlap_ratio(10, 80, 30, 70) == 1.0
    assert is_stroke_bar(10, 80, 6, 30, 70, 120, 110)


def test_bar_rules_through_line_needs_both_edges():
    """贯穿＝左右两头都碰到图块边；紧框字块里顶横占满宽但只碰一边（或两边留 2px）不算贯穿。"""
    assert is_stroke_bar(0, 100, 6, 20, 90, 120, 110)           # 只碰左边：字画
    assert not is_stroke_bar(0, 110, 6, 20, 90, 120, 110)       # 两头都碰：贯穿线
    assert is_stroke_bar(5, 100, 4, 20, 90, 120, 110, h_min=0.02)
    assert not is_stroke_bar(5, 100, 2, 20, 90, 120, 110)       # 缺省粗度下限 0.04 格高
    assert is_stroke_bar(5, 100, 3, 20, 90, 120, 110, h_min=0.02)  # 清边处传 0.02


def test_wide_top_bar_over_small_main_fragment_is_kept():
    """写本里「字身」（最大连通块）常只是字的一段：全上古 020:47:6:1b「不」竖画那块 23px 宽、顶横 53px 宽（2.3 倍）。
    顶横盖住整个字身、不贯穿图块 → 字画，列首格上沿也不剥。"""
    p = np.full((236, 115), 255, np.uint8)
    p[122:210, 39:62] = 0          # 字身：窄竖块
    p[30:42, 28:81] = 0            # 顶横：53×12，高 0.058 格高
    out = strip_frame_debris(p, 15, 220, 205, side="top")
    assert (out[30:42, 28:81] == 0).all()
    q = p.copy(); q[30:42, :] = 0  # 贯穿图块两头的线仍剥
    out2 = strip_frame_debris(q, 15, 220, 205, side="top")
    assert (out2[30:42, :] == 255).all()
