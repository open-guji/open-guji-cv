"""seg/big_head：字头大字（占 2 小字行×整列宽、不落小字格网）的探测与对格（2026-12-07，康熙字典）。"""
import numpy as np

from open_guji_cv.seg.big_head import assign_heads, detect_heads, pair_runs

W, P = 190, 94


def _col(h=1000):
    return np.zeros((h, W), bool)


def _big(g, y0, y1):
    """横跨中缝的大字：一块实心＋一道通中缝的粗横（判据只看连通块跨中缝与开运算后中缝不留白缝）。"""
    g[y0:y1, 20:170] = True


def test_detect_big_glyph_across_seam():
    g = _col()
    _big(g, 300, 470)
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 469)]


def test_detect_ignores_two_lines_of_small_notes_with_seam():
    g = _col()
    g[300:480, 30:80] = True           # 右行小字（竖笔）
    g[300:480, 110:160] = True         # 左行，中缝是白缝，不横跨
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_detect_ignores_narrow_centered_glyph():
    g = _col()
    g[300:470, 60:130] = True          # 居中小字：宽不到窗宽 55%
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_detect_ignores_thin_vertical_lines():
    g = _col()
    g[100:900, 94:97] = True           # 括线：细竖线，宽 <15
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_assign_merges_cells_and_sets_edges_by_ink():
    spans = [(0, 94, False), (94, 188, True), (188, 282, True), (282, 376, False)]
    # 大字压住中间两格，上沿比格线高一点：并成一格，上下沿按墨定
    assert assign_heads([(110, 270)], spans, P) == [([1, 2], 107, 273)]


def test_assign_one_half_covered_cell_still_joins_by_center():
    spans = [(0, 77, True), (77, 188, True), (188, 282, False)]
    assert assign_heads([(40, 180)], spans, P)[0][0] == [0, 1]


def test_assign_rejects_when_a_cell_is_jiazhu():
    spans = [(0, 94, True), (94, 188, False), (188, 282, False)]   # 压住的格里有夹注半格：多半是小注误报
    assert assign_heads([(10, 180)], spans, P) == []


def test_assign_single_cell_is_not_merged():
    spans = [(0, 94, True), (94, 188, True)]
    assert assign_heads([(5, 90)], spans, P) == []


def test_detect_ignores_stacked_centered_small_chars():
    g = _col()
    g[300:380, 60:130] = True          # 居中单行小字上下叠两个：每个块宽 70 <45% 窗宽（80），整段都是窄块
    g[390:470, 60:130] = True
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_detect_head_extent_stops_before_adjacent_small_note():
    g = _col()
    _big(g, 300, 470)
    g[480:560, 60:130] = True          # 大字下面紧挨着一个居中小字：不并进大字的区间
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 469)]


def test_detect_ignores_tall_narrow_stack():
    g = _col()
    g[300:500, 30:150] = True          # 宽 120（够宽）但高 200：高宽比 1.67 >1.6，是上下叠的字不是方大字
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_pair_runs_pairs_two_halves_of_a_few_stroke_head():
    g = _col()
    g[300:470, 20:170] = True          # 横跨中缝的整块墨，探测不到时由配对兜底
    g[385:387, :] = False              # 中缝一道细缝：两半各有墨
    spans = [(206, 300, False), (300, 388, True), (388, 482, True), (482, 576, False)]
    out = pair_runs(g, spans, set(), 6, W - 6, P)
    assert [o[0] for o in out] == [[1, 2]]


def test_pair_runs_skips_used_and_narrow_notes():
    g = _col()
    g[300:380, 80:110] = True          # 窄的两个小字上下叠，中缝处有白行
    g[392:480, 80:110] = True
    spans = [(300, 388, True), (388, 482, True)]
    assert pair_runs(g, spans, set(), 6, W - 6, P) == []
    g[300:480, 20:170] = True
    assert pair_runs(g, spans, {0}, 6, W - 6, P) == []


def test_pair_runs_v5_thin_tall_head():
    """v5：瘦高一笔的字头（丨、亅）跨中缝连着、够高，墨宽不到 40% 窗宽也收。"""
    g = _col()
    g[300:470, 85:107] = True
    spans = [(206, 300, False), (300, 388, True), (388, 482, True), (482, 576, False)]
    assert [o[0] for o in pair_runs(g, spans, set(), 6, W - 6, P)] == [[1, 2]]


def test_pair_runs_v5_rejects_rule_line_and_off_center():
    g = _col()
    g[300:470, 94:98] = True           # 一根界行／折痕
    spans = [(206, 300, False), (300, 388, True), (388, 482, True), (482, 576, False)]
    assert pair_runs(g, spans, set(), 6, W - 6, P) == []
    g = _col()
    g[300:470, 120:165] = True         # 偏在一侧的单行夹注
    assert pair_runs(g, spans, set(), 6, W - 6, P) == []


def test_pair_runs_v5_head_in_one_cell_next_to_blank():
    """v5：字整个落在一格里（「一」「二」），另一格是整宽空白格：中缝没墨也并，框按墨居中占两格高。"""
    g = _col()
    g[400:420, 40:150] = True
    spans = [(206, 300, False), (300, 388, True), (388, 482, True), (482, 576, False)]
    out = pair_runs(g, spans, set(), 6, W - 6, P, blank=frozenset({1}))
    assert [o[0] for o in out] == [[1, 2]]
    assert pair_runs(g, spans, set(), 6, W - 6, P) == []          # 两格都算有字格时不并（两个独立的字）
    assert pair_runs(g, [(300, 388, True), (388, 482, True)], set(), 6, W - 6, P, blank=frozenset({1})) == []  # 列端空白格不配


def test_v7_detect_head_split_into_two_halves_at_seam():
    g = _col()
    g[300:450, 25:88] = True           # 丽、門：中缝一道 12px 白缝，左右两半各成一块、都比小字高得多
    g[300:450, 100:165] = True
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 449)]


def test_v7_detect_diagonal_head_with_narrow_rows():
    g = _col()
    for y in range(300, 440):          # 乀：一道斜笔，每行都窄，但整块高 ≥0.9 格、外接宽够
        xc = 40 + (y - 300) * 110 // 140
        g[y, xc - 8:xc + 9] = True
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 439)]


def test_v7_detect_head_with_dot_above_bar():
    g = _col()
    g[300:345, 80:110] = True          # 亠：居中小点
    g[360:390, 25:165] = True          # 下面一道长横
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 389)]


def test_v8_detect_three_dot_head():
    g = _col()
    g[300:348, 78:118] = True          # 上面居中一点（跨中缝）
    g[366:430, 40:72] = True           # 下面左右各一点，中缝空着，各自不跨中缝
    g[364:424, 124:166] = True
    assert detect_heads(g, 6, W - 6, 25, 975, P) == [(300, 429)]


def test_v8_short_centered_glyph_without_pair_below_still_ignored():
    g = _col()
    g[300:348, 78:118] = True          # 只有一个居中小块，下面没东西：不是大字
    assert detect_heads(g, 6, W - 6, 25, 975, P) == []


def test_v9_assign_joins_jiazhu_halves_when_head_crosses_seam():
    # 大字上半落在被分成夹注 a/b 的格位（None＝夹注半格），中缝被笔画横穿：a/b 与下面的整宽字格一起并（殿本 v04 p139:3）
    spans = [(0, 94, False), (94, 188, None), (94, 188, None), (188, 282, True), (282, 376, False)]
    assert assign_heads([(120, 270)], spans, P, seam_ink=lambda y0, y1: 0.9)[0][0] == [1, 2, 3]


def test_v9_assign_keeps_jiazhu_halves_when_seam_is_white():
    spans = [(0, 94, False), (94, 188, None), (94, 188, None), (188, 282, True)]
    assert assign_heads([(120, 270)], spans, P, seam_ink=lambda y0, y1: 0.1) == []


def test_v9_assign_needs_a_full_width_char_cell():
    spans = [(94, 188, None), (94, 188, None)]
    assert assign_heads([(94, 188)], spans, P, seam_ink=lambda y0, y1: 1.0) == []


def test_v9_without_seam_ink_jiazhu_halves_stay_hard():
    spans = [(0, 94, True), (94, 188, None), (94, 188, None)]
    assert assign_heads([(10, 180)], spans, P) == []
