# -*- coding: utf-8 -*-
"""列宽均匀拟合（Step1 后处理，`impl/keben/pitch_rescue` 2.0＝`seg/columns.fit_columns`）：列网里多挑一条假竖线、
外侧整列落到网外、外框挑进字心时，在候选线里一次挑出一串列宽全在带里的线。各测试是 1.x 时代各路救援当年救的页型。

纯内存构造：竖线位置取殿本 vol14 p186、vol20 p68 的真页形态（数是形态，不是 fixture 文件）。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.frame_types import BorderDetectionResult, HLine, VLine
from open_guji_cv.impl.keben.column_pair_merge import line_xs
from open_guji_cv.impl.keben import pitch_rescue as pr

W, H = 2325, 3000
#: vol14 p186：c3 被劈成 83＋100，最右（规范空间 x 小）那列「春秋四傳三十八卷」落在网外
P186 = [524, 705, 886, 969, 1069, 1250, 1434, 1617, 1796, 1983]
GOOD = [343, 524, 705, 886, 1069, 1250, 1434, 1617, 1796, 1983]


def _res(xs):
    return BorderDetectionResult(width=W, height=H, top=HLine(300.0, 0.0, "top"),
                                 bottom=HLine(2700.0, 0.0, "bottom"),
                                 verticals=[VLine(float(x), 0.0) for x in xs])


def _gray(ink_cols):
    """规范空间 [x0, x1) 的列里铺墨（原图 x = W−1−x）。"""
    g = np.full((H, W), 255, np.uint8)
    for x0, x1 in ink_cols:
        g[400:2600:40, W - 1 - x1 + 30:W - 1 - x0 - 30] = 0
        g[400:2600, W - 1 - x1 + 60:W - 1 - x0 - 60:7] = 0
    return g


def test_normal_page_not_triggered():
    assert pr.check(GOOD).ok
    res = _res(GOOD)
    out, how = pr.rescue(res, _gray([]), lambda pitch: (_ for _ in ()).throw(AssertionError("不该重探")))
    assert how is None and out is res


def _gray_text(ink_cols):
    """字墨：每列里错开的短横块（没有长竖线，不会被当成界行残段／粗框条）。"""
    g = np.full((H, W), 255, np.uint8)
    for x0, x1 in ink_cols:
        for k, y in enumerate(range(400, 2600, 60)):
            a = x0 + 50 + (k % 3) * 20
            g[y:y + 30, W - 1 - (a + 60):W - 1 - a] = 0
    return g


def test_drop_and_extend_on_ink_side():
    g = _gray([(343, 524)])                       # 网外那列有字
    res = _res(P186)
    bad_grid = _res(P186)                         # 网格模式选不出版框对：原样
    out, how = pr.rescue(res, g, lambda pitch: bad_grid)
    assert how == "fit"
    assert [round(x) for x in line_xs(out)] == GOOD
    assert out.vline_filled[0] is True and not any(out.vline_filled[1:])


def test_no_ink_outside_keeps_original():
    out, how = pr.rescue(_res(P186), _gray([]), lambda pitch: _res(P186))
    assert how is None and [round(x) for x in line_xs(out)] == P186


def test_grid_accepted_only_if_clean_and_overlapping():
    p68 = [368, 550, 625, 730, 912, 1094, 1279, 1457, 1640, 1819]
    fixed = [368, 550, 730, 912, 1094, 1279, 1457, 1640, 1819, 2005]
    out, how = pr.rescue(_res(p68), _gray([]), lambda pitch: _res(fixed))
    assert how == "fit" and [round(x) for x in line_xs(out)] == fixed
    # 网格挑出另一套网（vol20 p179 那样，跟原线几乎不重合）不接受
    far = [1871 + 170 * k for k in range(10)]
    out, how = pr.rescue(_res(p68), _gray([]), lambda pitch: _res(far))
    assert how is None


def test_band_from_distribution():
    """内列 ±10%、外列 0.85–1.3（殿本 2,969 页实测 99.9% 分位）；轻微不匀不算病。"""
    assert pr.check([0, 182, 360, 545, 727, 908, 1090, 1272, 1455, 1680]).ok        # 外列 1.23 照收
    assert pr.check([0, 182, 360, 545, 727, 908, 1090, 1272, 1455, 1700]).bad == [9]


def test_grid_may_not_move_good_rules():
    """vol13 p46：只有最外一列偏宽（1.3+），网格却把内部三条真界行各挪 9px → 不接受。"""
    old = [343, 523, 700, 876, 1066, 1249, 1440, 1624, 1802, 2040]
    grid = [343, 523, 700, 876, 1066, 1258, 1447, 1635, 1832, 2040]
    bad = pr.check(old).bad
    assert bad == [9]
    assert not pr.keeps_good_lines(old, grid, bad)
    out, how = pr.rescue(_res(old), _rules(old), lambda pitch: _res(grid))
    assert how is None


def _rules(xs):
    """每条线处画一道贯通的界行（规范空间 x，原图 x = W−1−x）。"""
    g = np.full((H, W), 255, np.uint8)
    for x in xs:
        g[300:2700, W - 1 - x - 1:W - 1 - x + 2] = 0
    return g


def test_lines_without_rule_evidence_may_move():
    """换图源 vol40 新 p1（卷首大印页）：自由模式在印泥斑点里连挑三条字心线，中间两列宽度碰巧合格；
    这几条线附近没有界行残段，不算真界行，网格探对的网照收。有残段的线照旧护着（上一条测试）。"""
    old = [111, 266, 396, 525, 653, 778, 973, 1099, 1217, 1298]
    grid = [111, 265, 393, 525, 653, 778, 908, 1038, 1168, 1298]
    bad = pr.check(old).bad
    assert not pr.keeps_good_lines(old, grid, bad)
    g = _rules(grid[:-1])                        # 真界行在网格线上，自由线 973/1099/1217 处没有
    assert pr.keeps_good_lines(old, grid, bad, ridges=[float(x) for x in grid[:-1]])
    out, how = pr.rescue(_res(old), g, lambda pitch: _res(grid))
    assert how == "fit" and all(abs(a - b) <= 3 for a, b in zip(line_xs(out), grid))


def test_fuse_free_grid_and_extrapolated_lines():
    """vol20 p113：c3 里挑了三条错线（真界行淡），网格对上了 c3、c4 却在外侧挑歪；两条路都不成时，
    从自由线＋网格线＋有字一侧的外推外框线里挑一串列宽都在带内的线（自由线优先）。"""
    p113 = [342, 534, 754, 827, 938, 1092, 1279, 1460, 1634, 1830]
    grid = [342, 534, 722, 917, 1092, 1284, 1463, 1656, 1888, 2071]
    g = _gray([(1830, 2011)])                     # 网外那列有字
    out, how = pr.rescue(_res(p113), g, lambda pitch: _res(grid))
    assert how == "fit"
    xs = [round(x) for x in line_xs(out)]
    assert xs[:2] == [342, 534] and xs[2:4] == [722, 917] and xs[4:9] == [1092, 1279, 1460, 1634, 1830]
    assert 2000 <= xs[9] <= 2030
    assert out.vline_filled == [False] * 9 + [True]
    assert pr.check(xs).ok


def test_fuse_needs_ink_outside_to_extrapolate():
    p113 = [342, 534, 754, 827, 938, 1092, 1279, 1460, 1634, 1830]
    grid = [342, 534, 722, 917, 1092, 1284, 1463, 1656, 1888, 2071]
    out, how = pr.rescue(_res(p113), _gray([]), lambda pitch: _res(grid))
    assert how is None and [round(x) for x in line_xs(out)] == p113


def test_fuse_takes_rule_stubs_in_head_band():
    """vol16 p8：全页小字雙行，版心里没有界行、只有天头那一截；自由模式把一条界行探偏进字缝（1495）、
    在末列里多挑一条（1874），最右整列落在网外。天头的界行残段补上探偏的线和外框线。"""
    free = [540, 720, 900, 1086, 1265, 1495, 1637, 1812, 1874, 2024]
    true = [353, 539, 718, 897, 1082, 1263, 1448, 1631, 1812, 2030]
    g = _gray([(353, 539)])                       # 网外那列有字
    for x in true:
        g[300:540, W - 1 - x - 1:W - 1 - x + 2] = 0     # 天头的界行残段（240px，> 0.8 列宽）
    grid = GOOD[:7] + [1617 + 45, 1796 + 45] + GOOD[9:]  # 网格线数对，但两条挑进字里
    out, how = pr.rescue(_res(free), g, lambda pitch: _res(grid))
    assert how == "fit"
    xs = [round(x) for x in line_xs(out)]
    assert all(abs(a - b) <= pr.TOL for a, b in zip(xs, true)), xs     # 自由线对得上的照用自由线
    assert not any(out.vline_filled)


def test_rule_stubs_ignore_char_strokes():
    """字的竖笔（不到一格高）不当界行残段。"""
    g = np.full((H, W), 255, np.uint8)
    g[400:510, W - 1 - 1000] = 0                  # 110px 竖笔
    g[800:1100, W - 1 - 1200] = 0                 # 300px 界行残段
    from open_guji_cv.seg.columns import rule_ridges
    assert rule_ridges(g, 300.0, 2700.0, 0.0, 900, 1300, 0.8 * 180) == [1200.0]


#: vol40 p14（v0.5.17 首跑）：版心条印在版框外（规范空间 x 大的一侧），自由模式的右外框线落在框里首列字边上（343，
#: 真版框 314），首列只剩 0.83 列宽
P14 = [343, 497, 679, 866, 1051, 1237, 1421, 1606, 1787, 1973]
P14_FIXED = [314, 497, 679, 866, 1051, 1237, 1421, 1606, 1787, 1973]


def _p14_gray():
    g = _gray([(343, 497), (1973, 2150)])         # 首列有字；版框外版心条也有墨
    for x in (314, 1973, 2150):                   # 版框、版心条边线：贯通整页的界行
        g[300:2700, W - 1 - x - 1:W - 1 - x + 2] = 0
    return g


def test_snap_narrow_outer_col_to_frame():
    """外列偏窄、外侧半列宽内有版框残段：外框线吸到版框上，别的路都不走。"""
    out, how = pr.rescue(_res(P14), _p14_gray(), lambda pitch: _res(P14))
    assert how == "fit"
    assert all(abs(a - b) <= 2 for a, b in zip(line_xs(out), P14_FIXED))
    assert not any(out.vline_filled)


def test_rescue_may_not_drop_framed_col():
    """吸版框不成时，fuse 外推进版心条、把整网平移一列（首列甩出网外）也不接受（vol46 p118/p148 原病）。"""
    g = _p14_gray()
    shifted = [497, 679, 866, 1051, 1237, 1421, 1606, 1787, 1973, 2157]
    out, how = pr.rescue(_res(P14), g, lambda pitch: _res(shifted))
    assert how == "fit"
    assert all(abs(a - b) <= 2 for a, b in zip(line_xs(out), P14_FIXED)), line_xs(out)


def test_snap_lines_to_faint_rule_and_blank():
    """vol48 p121 形态：界行淡到自由模式探不出，c3 被字缝劈开、末两列并成一列；网格线差 20px 进不了带。
    出带列两边的线吸到淡界行细峰上（没有界行就吸到字间空白中点），列宽进带才收。"""
    free = [329, 513, 693, 775, 873, 1056, 1232, 1418, 1619, 1992]
    grid = [329, 513, 693, 873, 1056, 1232, 1418, 1621, 1778, 1992]
    true = [329, 513, 693, 873, 1056, 1232, 1418, 1597, 1778, 1992]
    g = np.full((H, W), 255, np.uint8)
    for a, b in zip(true, true[1:]):                      # 每列一串字块（字间留白、列间是空白）
        for y in range(400, 2600, 110):
            g[y:y + 80, W - 1 - int(b) + 45:W - 1 - int(a) - 45] = 0
    for x in true[:7] + [1992]:
        g[300:2700, W - 1 - x - 1:W - 1 - x + 2] = 0      # 印得好的界行
    for y in range(300, 2700, 40):
        g[y:y + 12, W - 1 - 1597 - 1:W - 1 - 1597 + 2] = 0  # 淡界行：断成一截截，够不上残段
    out, how = pr.rescue(_res(free), g, lambda pitch: _res(grid))
    assert how == "fit"
    xs = line_xs(out)
    assert abs(xs[7] - 1597) <= 2 and abs(xs[8] - 1778) <= 10, xs
    assert pr.check(xs).ok


def _chars(ink_cols):
    """规范空间 [x0, x1) 的列里铺一格一格的字块（不连成竖线，免得被当界行残段）。"""
    g = np.full((H, W), 255, np.uint8)
    for x0, x1 in ink_cols:
        for y in range(400, 2600, 120):
            g[y:y + 80, W - 1 - x1 + 30:W - 1 - x0 - 30:3] = 0
    return g


def test_pad_outer_blank_when_frame_not_printed():
    """全唐文 07 p47 形态：右框没印出来，外框线挑在首列字中间（首列只剩半列宽），外侧是空白 → 外框按中位列距外推。"""
    cut = [433, 524, 705, 886, 1069, 1250, 1434, 1617, 1796, 1983]     # 首列 91 ≈ 0.5 列宽
    g = _chars([(343, 524)] + [(GOOD[i], GOOD[i + 1]) for i in range(1, 9)])
    out, how = pr.rescue(_res(cut), g, lambda pitch: _res(cut))
    assert how == "fit"
    xs = [round(x) for x in line_xs(out)]
    assert abs(xs[0] - 343) <= 3 and xs[1:] == cut[1:]
    assert out.vline_filled[0] is True and not any(out.vline_filled[1:])


def test_pad_outer_blank_not_when_ink_outside():
    """新外框外侧还有墨（版心、邻叶）不推。"""
    cut = [433, 524, 705, 886, 1069, 1250, 1434, 1617, 1796, 1983]
    g = _chars([(150, 524)] + [(GOOD[i], GOOD[i + 1]) for i in range(1, 9)])
    out, how = pr.rescue(_res(cut), g, lambda pitch: _res(cut))
    assert how is None and [round(x) for x in line_xs(out)] == cut


def test_stained_page_floor():
    """vol43 p1（第 3 轮）：满页霉点，字缝里也有墨，不减底色时真线全被扣成负分、DP 无解，漏两条界行只剩 8 列。"""
    g = _gray([(GOOD[k], GOOD[k + 1]) for k in range(9)])
    rng = np.random.default_rng(0)
    speck = rng.random((H, W)) < 0.12
    speck[:300] = speck[2700:] = False
    g[speck] = 0
    free = GOOD[:6] + [1340] + GOOD[9:]                  # 1617、1796 漏了，字心多挑 1340：c6 c7 出带
    assert pr.check(free).bad
    grid = GOOD[:7] + [1617 + 45, 1796 + 45] + GOOD[9:]  # 网格线数对，但两条挑进字里
    out, how = pr.rescue(_res(free), g, lambda pitch: _res(grid))
    assert how == "fit"
    got = [round(x) for x in line_xs(out)]
    assert len(got) == len(GOOD) and all(abs(a - b) <= 2 * pr.TOL for a, b in zip(got, GOOD)), got


def test_rescue_n_lines_and_keep_guard_default_unchanged():
    """n_lines／keep_guard 缺省（None／True）时走原路径：签名可选、不传就与加参数前一样。"""
    import inspect
    from open_guji_cv.impl.keben.pitch_rescue import rescue
    sig = inspect.signature(rescue)
    assert sig.parameters["n_lines"].default is None
    assert sig.parameters["keep_guard"].default is True


#: 汉书 12 册 p12（2026-12-22）：夹注列两行小字的中缝被当界行探出（514、697），两个整列被劈成 118＋89、94＋104，
#: 线数虚多一对；右缘外列连粗外框条 305px（1.48 倍列距）。按原线数拟不出，少两条线才拟得出。
HS12_P12 = [92, 396, 514, 603, 697, 801, 1006, 1214, 1424, 1632]
HS12_GOOD = [92, 396, 603, 801, 1006, 1214, 1424, 1632]


def test_drop_max_merges_split_jiazhu_columns():
    res = _res(HS12_P12)
    g = _gray_text([(92, 396), (396, 603), (603, 801), (801, 1006), (1006, 1214), (1214, 1424), (1424, 1632)])
    same = lambda pitch: _res(HS12_P12)  # noqa: E731
    out, how = pr.rescue(res, g, same)                          # 缺省 drop_max=0：与原来一样拟不出
    assert how is None and [round(x) for x in line_xs(out)] == HS12_P12
    out, how = pr.rescue(res, g, same, drop_max=2)
    assert how == "fit" and [round(x) for x in line_xs(out)] == HS12_GOOD


def test_drop_max_leaves_normal_page_alone():
    out, how = pr.rescue(_res(GOOD), _gray([]), lambda pitch: _res(GOOD), drop_max=2)
    assert how is None and [round(x) for x in line_xs(out)] == GOOD


def test_drop_max_never_merges_edge_sliver():
    """汉书 12 p40：末尾 70px 书口窄条不是劈半列的中缝，少线重拟不许把它并进邻列（先前丢掉一整列正文）。"""
    old = [85, 283, 480, 679, 878, 1076, 1278, 1478, 1674, 1744]
    merged = [85, 283, 480, 679, 878, 1076, 1278, 1478, 1744]
    assert not pr.only_split_seams(old, merged, 198.0)
    assert pr.only_split_seams(HS12_P12, HS12_GOOD, 206.0)
    # 汉书 14 p141：假线挑在两个偏宽列（290＋288）之间，换成两条真线
    p141 = [82, 277, 473, 670, 960, 1248, 1349, 1447, 1554, 1647]
    assert pr.only_split_seams(p141, [82, 277, 473, 670, 868, 1067, 1248, 1447, 1647], 195.0)


def test_drop_max_trims_empty_outer_margin():
    """三国志 13:58 类：实有 7 列文字，最外一格是没有字的外框边距，不凑够列数。"""
    xs = [0, 200, 400, 600, 800, 1000, 1200, 1400, 1600]
    res = _res([0, 200, 400, 600, 740, 800, 1000, 1200, 1400, 1600])
    g = _gray_text([(0, 200), (200, 400), (400, 600), (600, 800), (800, 1000), (1000, 1200), (1200, 1400)])  # 1400–1600 无字
    out, how = pr.rescue(res, g, lambda pitch: _res(xs), drop_max=2)
    assert how == "fit" and [round(x) for x in line_xs(out)] == xs[:-1]
