# -*- coding: utf-8 -*-
"""`crop_fix`（Q12）：页图裁偏的列线修正。合成图：9 条竖线、凑数线落在字身上 / 版心并进外列 / 两列并一列。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.impl.keben.crop_fix import fix_cropped
from open_guji_cv.seg.frame_types import VLine

H, W = 1200, 2000


class _Line:
    def __init__(self, y):
        self.y = y

    def y_at(self, _):
        return self.y


def _res(xs_new):
    v = [VLine(x_at_top=float(x), slope=0.0) for x in xs_new]
    return SimpleNamespace(verticals=v, verticals_straight=list(v), vline_filled=[False] * len(v), head_raise=[],
                           top=_Line(100.0), bottom=_Line(1100.0), height=H)


def _img(xs_new, fake=()):
    g = np.full((H, W), 255, np.uint8)
    for x in xs_new:
        if x in fake:
            continue
        xi = (W - 1) - int(x)
        g[100:1100, max(xi - 1, 0):xi + 2] = 0           # 连续界行
    for x in fake:                                         # 凑数线：只有几段字身
        xi = (W - 1) - int(x)
        for y in range(120, 1080, 200):
            g[y:y + 40, xi - 1:xi + 2] = 0
    return g


def test_fake_line_merged_and_edge_added():
    # 期望 8 列：真线 8 条（最左列被裁在页图外只剩 7 列）+ 凑数线 1 条夹出两条窄列
    xs = [90, 300, 510, 620, 720, 930, 1140, 1350, 1560]
    g = _img(xs, fake=(620,))
    r = _res(xs)
    out = fix_cropped(r, g, n_cols=8)
    assert out.get("merged") == 3 and out.get("edge") == "left"
    assert len(r.verticals) == 9 and float(r.verticals[-1].x_at(600.0)) == W - 1


def test_untouched_when_normal():
    xs = [90, 300, 510, 720, 930, 1140, 1350, 1560, 1770]
    g = _img(xs)
    r = _res(xs)
    assert fix_cropped(r, g, n_cols=8) == {}
    assert len(r.verticals) == 9


def test_banxin_split_from_wide_edge_col():
    xs = [30, 410, 610, 810, 1010, 1210, 1410, 1610, 1810]   # 外列 380 = 版心 180 + 正文 200
    g = _img(xs + [210])
    r = _res(xs)
    out = fix_cropped(r, g, n_cols=8)
    assert out == {"banxin": 1}
    assert len(r.verticals) == 10


# ── D 页缘半列（v0.12 ⑥）──────────────────────────────────────────
def test_edge_half_moves_fake_last_line_to_edge():
    from open_guji_cv.impl.keben.crop_fix import fix_edge_half
    # 8 列：列距 200，末线落在被裁半列字身上（连续度低）
    xs = [90, 290, 490, 690, 890, 1090, 1290, 1490, 1590]
    g = _img(xs, fake=(1590,))
    g = g[:, :1670]                                    # W=1670 → 页图边 x=1669，末列 100+余白 79 = 0.9 倍列距
    r = _res(xs)
    r.height = g.shape[0]
    out = fix_edge_half(r, g, n_cols=8)
    assert out and len(r.verticals) == 9 and float(r.verticals[-1].x_at(600.0)) == g.shape[1] - 1


def test_edge_half_leaves_banxin_and_real_lines():
    from open_guji_cv.impl.keben.crop_fix import fix_edge_half
    xs = [90, 290, 490, 690, 890, 1090, 1290, 1490, 1560]   # 末列 70：版心窄边（末线连续）
    r = _res(xs)
    assert fix_edge_half(r, _img(xs)[:, :1580], n_cols=8) == {}
    xs2 = [90, 290, 490, 690, 890, 1090, 1290, 1490, 1560]
    assert fix_edge_half(_res(xs2), _img(xs2, fake=(1560,))[:, :1580], n_cols=8) == {}   # 假线但余白只有 19，和 0.45 倍，不动


def test_col_kind_pages_param_default_not_dumped():
    from open_guji_cv.steps.border_detect import BorderDetectParams
    assert "col_kind_pages" not in BorderDetectParams().model_dump()
    assert BorderDetectParams(col_kind_pages={228: {8: "banxin"}}).model_dump()["col_kind_pages"] == {228: {8: "banxin"}}


# ── E 右缘半列（12-19，T5）──────────────────────────────────────────────

def _img_w(xs_new, w, ink_strip=None):
    g = np.full((H, w), 255, np.uint8)
    for x in xs_new:
        xi = (w - 1) - int(x)
        g[100:1100, max(xi - 1, 0):xi + 2] = 0
    if ink_strip:                                           # 余白条里的字墨：新坐标 x 在 [a,b]，每 60 行一块字
        a, b = ink_strip
        for y in range(130, 1070, 90):
            g[y:y + 30, (w - 1) - int(b):(w - 1) - int(a)] = 0
    return g


def test_edge_half_first_adds_edge_and_marks_banxin():
    from open_guji_cv.impl.keben.crop_fix import fix_edge_half_first
    xs = [157, 360, 567, 771, 976, 1183, 1388, 1600, 1775]      # 首线离右边 157（0.77 倍列距），末列 175（版心）
    g = _img_w(xs, 1792, ink_strip=(30, 140))
    r = _res(xs)
    out = fix_edge_half_first(r, g, n_cols=8)
    assert out == {"edge_half_first": 157, "banxin": 9}
    assert len(r.verticals) == 10 and float(r.verticals[0].x_at(600.0)) == 0.0 and r.vline_filled[0] is True


def test_edge_half_first_untouched_when_margin_blank_or_gap_small():
    from open_guji_cv.impl.keben.crop_fix import fix_edge_half_first
    xs = [157, 360, 567, 771, 976, 1183, 1388, 1600, 1775]
    r = _res(xs)
    assert fix_edge_half_first(r, _img_w(xs, 1792), n_cols=8) == {} and len(r.verticals) == 9      # 余白条没墨
    xs2 = [46, 247, 445, 651, 847, 1057, 1256, 1466, 1675]
    r2 = _res(xs2)
    assert fix_edge_half_first(r2, _img_w(xs2, 1766, ink_strip=(10, 40)), n_cols=8) == {}          # 余白只有 0.23 倍列距
    xs3 = [157, 360, 567, 771, 976, 1183, 1388, 1600, 1900]                                          # 末列 300：不是版心带宽
    r3 = _res(xs3)
    assert fix_edge_half_first(r3, _img_w(xs3, 2000, ink_strip=(30, 140)), n_cols=8) == {}


def test_edge_half_first_ignores_thick_outer_frame_in_margin():
    from open_guji_cv.impl.keben.crop_fix import fix_edge_half_first
    xs = [157, 360, 567, 771, 976, 1183, 1388, 1600, 1775]
    g = _img_w(xs, 1792)
    g[100:1100, (1792 - 1) - 90:(1792 - 1) - 80] = 0                     # 余白条里只有一条通高粗外框，不是被裁的字列
    r = _res(xs)
    assert fix_edge_half_first(r, g, n_cols=8) == {} and len(r.verticals) == 9


def test_edge_half_first_param_default_not_dumped():
    from open_guji_cv.steps.border_detect import BorderDetectParams
    assert "edge_half_first" not in BorderDetectParams().model_dump()
    assert BorderDetectParams(edge_half_first=True).model_dump()["edge_half_first"] is True   # 12-21 改回缺省关（脈經金标 n_cols 退步）


def test_reslope_bottom_to_bar_fits_bar_top_edge():
    """粗黑条（40px 厚、真倾角 0.01）上现有线倾角给错（0.03）：按条上沿重拟。"""
    import numpy as np
    from open_guji_cv.impl.keben.border import reslope_bottom_to_bar
    from open_guji_cv.seg.frame_types import HLine, VLine
    h, w = 1200, 2000
    binm = np.zeros((h, w), np.uint8)
    for x in range(w):
        top = int(900 - 0.01 * x)           # 图 x 向右、条上沿升高
        binm[top:top + 40, x] = 1
    bottom = HLine(y_at_right=880.0, slope=0.03, kind="bottom")
    vs = [VLine(x_at_top=100.0, slope=0.0), VLine(x_at_top=1900.0, slope=0.0)]
    new, changed = reslope_bottom_to_bar(binm, bottom, vs, w, h)
    assert changed and abs(new.slope - 0.01) < 0.003
