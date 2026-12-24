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


def test_col_ink_recenter_default_on_and_dump():
    from open_guji_cv.seg.ink_center import INK_CENTER_REV
    from open_guji_cv.steps.border_detect import BorderDetectParams
    assert BorderDetectParams().col_ink_recenter == 0.07
    d = BorderDetectParams().model_dump()
    assert "col_ink_recenter" not in d and d["col_ink_recenter_rev"] == INK_CENTER_REV   # 缺省值不进 dump，带修订号
    assert BorderDetectParams(col_ink_recenter=0.07).model_dump() == d                      # 显式写缺省值＝同产物
    off = BorderDetectParams(col_ink_recenter=0).model_dump()
    assert "col_ink_recenter" not in off and "col_ink_recenter_rev" not in off              # 显式 0 关
    assert BorderDetectParams(col_ink_recenter=0.09).model_dump()["col_ink_recenter"] == 0.09


def test_line_cover_real_rule_vs_stroke_grabbing_line():
    """rev 7 护栏：沿线连墨的真界行（含断口）覆盖高，抓字笔画的淡线覆盖低。"""
    from types import SimpleNamespace
    from open_guji_cv.seg.ink_center import COVER_OK_MIN, SCALE, _line_cover
    H, W = 400, 400                                   # ink 图坐标（已缩放）
    ink = np.zeros((H, W), np.float32)
    ink[:, 100] = 1.0                                 # 真界行：整条竖墨线
    ink[150:190, 100] = 0.0                           # 中段断口
    ink[::5, 200] = 1.0                               # 淡线：只在零星字笔画上有墨（隔 5 行一点）
    ink[np.arange(H) % 5 != 0, 200] = 0.0

    class V:
        def __init__(self, x): self.x = x
        def x_at(self, y): return self.x
    # 产物坐标 x_new = (W_img-1) - x_page，W_img = W/SCALE
    W_img = int(W / SCALE)
    res = SimpleNamespace(top=SimpleNamespace(y_at=lambda _: 0.0), bottom=SimpleNamespace(y_at=lambda _: H / SCALE),
                          verticals=[V(0), V((W_img - 1) - 100 / SCALE), V((W_img - 1) - 200 / SCALE), V(0)])
    assert _line_cover(res, ink, W_img, inner=[1, 2, 3]) >= 0.0
    res.verticals = [V(0), V((W_img - 1) - 100 / SCALE), V(0)]
    assert _line_cover(res, ink, W_img, inner=[1, 2]) >= COVER_OK_MIN       # 真界行（有断口）不重定
    res.verticals = [V(0), V((W_img - 1) - 200 / SCALE), V(0)]
    assert _line_cover(res, ink, W_img, inner=[1, 2]) < COVER_OK_MIN        # 淡线页照旧重定
