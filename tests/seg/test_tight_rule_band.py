"""column_text_band 写本收紧（column_warp.tight_rule_band；SJ r5「以」的左竖被当界行抹，2026-11-03）。"""
import numpy as np

from open_guji_cv.seg.profile import column_text_band

H, W = 240, 200
TIGHT = {"first_valley": True, "bar_after_min_peak": 0.5}


def _slab(fuzz: bool):
    """左缘界行 x0–3（fuzz：线边 x3–6 拖着淡毛边）；字贴着界行写：「以」左竖 x6–12，右半「人」x22–60。"""
    g = np.full((H, W), 255, np.uint8)
    g[:, 0:3] = 0
    if fuzz:
        g[::20, 3:6] = 0                   # 毛边：不归零，比左竖与「人」之间的缝还浓
    g[:, 196:200] = 0
    g[90:150, 6:12] = 0                    # 左竖
    g[60:180, 22:60] = 0                   # 右半
    g[40:200, 90:130] = 0                  # 别的字身
    return g


def test_valley_after_rule_not_window_minimum():
    g = _slab(fuzz=True)
    assert column_text_band(g)[0] >= 12                     # 缺省：取窗口最低点（左竖与「人」之间的白），左竖算带外
    assert column_text_band(g, **TIGHT)[0] <= 6


def test_stroke_not_taken_as_inner_rule():
    g = _slab(fuzz=False)
    assert column_text_band(g)[0] >= 12                     # 缺省：界行内侧孤立窄条（峰 0.25）当第二道线
    assert column_text_band(g, **TIGHT)[0] <= 6


def test_tight_still_strips_rule():
    g = np.full((H, W), 255, np.uint8)
    g[:, 0:4] = 0
    g[:, 196:200] = 0
    g[20:220, 30:170] = 0
    lo, hi = column_text_band(g, **TIGHT)
    assert 4 <= lo <= 30 and 170 <= hi <= 196


def _shi_slab():
    """全唐文「十」（001:121:1:6a，R033／R038）：右缘界行 x196–200；「十」的竖 x150–158 贴着右边，在 240 行横条里
    只占上 90 行（字跨横条界），横画 x100–158 在竖的左边连着。"""
    g = np.full((H, W), 255, np.uint8)
    g[:, 0:4] = 0
    g[:, 196:200] = 0
    g[0:90, 150:158] = 0                   # 「十」的竖（下半截在下一横条）
    g[40:48, 100:146] = 0                  # 横（跟竖之间留一道缝：投影上竖成了孤立窄条）
    g[100:200, 40:120] = 0                 # 下一个字
    return g


def test_inner_bar_span_keeps_stroke_near_rule():
    g = _shi_slab()
    assert column_text_band(g)[1] <= 150                    # 缺省：竖当内框，连界行一起抹（剩「亠」）
    assert column_text_band(g, inner_bar_span=True)[1] >= 158


def test_inner_bar_span_still_strips_double_rule():
    """页边列双线：外框贴边、内框离边 ~0.1 列宽，整条横条贯通——照抹。"""
    g = np.full((H, W), 255, np.uint8)
    g[:, 0:4] = 0
    g[:, 196:200] = 0
    g[:, 180:184] = 0
    g[20:220, 30:160] = 0
    assert column_text_band(g, inner_bar_span=True)[1] <= 180


# ── stroke_guard（脉经，column_band.stroke_guard；第 2 册 cv0.10.2 清界行抹笔，2026-11-30）──────────────

GUARD = {"inner_bar_span": True, "stroke_guard": 0.35}
NO_CTX = np.zeros(W)                       # 上下文投影：这些 x 上下各一条横条都没墨（字笔只占一个字高）


def _he_slab():
    """「何」（2:70:4）：左邻列伸来一点墨 x0–2（只在 30 行里），隔一道白，亻的竖 x15–34 斜着下来（宽 19px）。"""
    g = np.full((H, W), 255, np.uint8)
    g[100:130, 0:2] = 0
    for y in range(40, 200):
        x = 15 + (y - 40) * 12 // 160
        g[y, x:x + 7] = 0
    g[30:210, 60:180] = 0
    return g


def test_stroke_guard_keeps_stroke_after_edge_speck():
    g = _he_slab()
    assert column_text_band(g, inner_bar_span=True)[0] >= 30          # 现行：贴边档＋内侧孤立窄条，亻整笔抹掉
    assert column_text_band(g, bar_context=NO_CTX, **GUARD)[0] <= 15


def test_stroke_guard_keeps_stroke_touching_edge():
    """「間」（2:22:8）：左竖的笔尖碰到列图边（边上墨 0.02），往里才是笔身——不走贴边档。"""
    g = np.full((H, W), 255, np.uint8)
    g[110:115, 0:3] = 0
    g[60:200, 3:18] = 0
    g[30:210, 40:180] = 0
    assert column_text_band(g, inner_bar_span=True)[0] >= 18
    assert column_text_band(g, bar_context=NO_CTX, **GUARD)[0] <= 3


def test_stroke_guard_still_strips_dotted_rule():
    """点线界行（宽 4px、断口一半）：上下文峰低，但够窄，照抹。"""
    g = np.full((H, W), 255, np.uint8)
    for y in range(0, H, 20):
        g[y:y + 10, 20:24] = 0
    g[30:210, 50:180] = 0
    assert column_text_band(g, bar_context=NO_CTX, **GUARD)[0] >= 24


def test_stroke_guard_solid_rules_unchanged():
    g = np.full((H, W), 255, np.uint8)
    g[:, 0:4] = 0
    g[:, 196:200] = 0
    g[:, 180:184] = 0
    g[20:220, 30:160] = 0
    assert column_text_band(g, **GUARD) == column_text_band(g, inner_bar_span=True)


def test_strip_column_rules_passes_context():
    from open_guji_cv.impl.keben.column import strip_column_rules
    g = np.full((3 * H, W), 255, np.uint8)
    g[H:2 * H] = _he_slab()
    a = strip_column_rules(g, inner_bar_span=True)
    b = strip_column_rules(g, **GUARD)
    assert (a[H:2 * H, 15:30] < 128).sum() == 0                      # 现行抹掉亻
    assert (b[H:2 * H, 15:30] < 128).sum() > 500                      # 开 stroke_guard 留着
