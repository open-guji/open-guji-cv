"""row_segment.roster_title_dp：题名列块数＝字数但切线落在字内（后汉书册09「後漢書卷三十六」「書」被劈成聿｜日）。"""
import numpy as np

from open_guji_cv.impl.wenben.roster_segment import RosterColumn, RosterItem, refit_column
from open_guji_cv.steps.row_segment import RowSegmentParams

CH = ((20, 140), (150, 270), (280, 400), (410, 525), (540, 630), (645, 755), (765, 870))   # 字块（真）


def _col(items_y):
    ink = np.zeros((900, 120), bool)
    for a, b in CH:
        ink[a:b, 20:100] = True
    ink[335:345, 20:100] = False           # 「書」中间一条白缝（字内空隙，比字间白缝窄不了多少）
    items = [RosterItem(y0=a, x0=20, y1=b, x1=100) for a, b in items_y]
    return ink, RosterColumn(items=items, em=120.0)


def test_default_off_and_not_in_dump():
    assert RowSegmentParams().roster_title_dp is True                  # 2026-12-21 起缺省开：开着不进 dump，写 false 才进
    assert "roster_title_dp" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(roster_title_dp=False).model_dump()["roster_title_dp"] is False


def test_off_keeps_wrong_cuts():
    # 現状：書被劈——第3块只到白缝，第4块带着书的下半和卷
    cur = ((20, 140), (150, 270), (280, 335), (345, 525), (540, 630), (645, 755), (765, 870))
    ink, rc = _col(cur)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0) is False


def test_on_resplits_at_char_gap():
    cur = ((20, 140), (150, 270), (280, 335), (345, 525), (540, 630), (645, 755), (765, 870))
    ink, rc = _col(cur)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0, title_dp=True) is True
    assert len(rc.items) == 7
    ys = sorted((it.y0, it.y1) for it in rc.items)
    assert all(abs(a - b) <= 12 for (a, _), (b, _) in zip(ys, CH))


def test_on_leaves_correct_column_alone():
    ink, rc = _col(CH)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0, title_dp=True) is False


# ── 间距不匀的职名行「漢蘭臺令史班固撰」（汉书 35 p64／p184）：DP 的匀高先验不认，不能把对的切法改坏 ──
SP = ((20, 142), (372, 508), (721, 858), (1070, 1185), (1424, 1527), (1546, 1613), (1774, 1877), (1897, 1993))   # 字块（真）


def _spaced(items_y, kinds=None):
    ink = np.zeros((2050, 120), bool)
    for a, b in SP:
        ink[a:b, 20:100] = True
    ink[410:416, 20:100] = False          # 蘭中间白缝（几何带会劈成两块）
    items = [RosterItem(y0=a, x0=20, y1=b, x1=100, kind=(kinds[i] if kinds else "char")) for i, (a, b) in enumerate(items_y)]
    return ink, RosterColumn(items=items, em=110.0)


def _ys(rc):
    return sorted((it.y0, it.y1) for it in rc.items)


def test_spaced_title_row_nine_blocks_merge_not_equal_split():
    """9 块（蘭劈成两块）比 8 字多 1：按块并最矮的相邻对，不用等分版（等分把臺劈两格、固撰并一格），DP 也不许改回去。"""
    cur = ((20, 142), (372, 410), (416, 508), (721, 858), (1070, 1185), (1424, 1527), (1546, 1613), (1774, 1877), (1897, 1993))
    ink, rc = _spaced(cur)
    assert refit_column(rc, ink, "漢蘭臺令史班固撰", em=110.0, title_dp=True) is True
    assert len(rc.items) == 8 and all(abs(a - b) <= 6 for (a, _), (b, _) in zip(_ys(rc), SP)) \
        and all(abs(a - b) <= 6 for (_, a), (_, b) in zip(_ys(rc), SP))


def test_spaced_title_row_jiazhu_misread_rebuilt_from_ink_bands():
    """蘭被误认成 jiazhu_a/b 小块（汉书 35 p184）：整理本说是 8 个普通字时按墨的几何带重建，块数正好就当切对。"""
    cur = ((20, 142), (372, 410), (416, 440), (440, 508), (721, 858), (1070, 1185), (1424, 1527), (1546, 1613), (1774, 1877), (1897, 1993))
    kinds = ["char", "jiazhu_a", "jiazhu_a", "jiazhu_b", "char", "char", "char", "char", "char", "char"]
    ink, rc = _spaced(cur, kinds)
    assert refit_column(rc, ink, "漢蘭臺令史班固撰", em=110.0, title_dp=True) is True
    assert all(it.kind == "char" for it in rc.items) and len(rc.items) == 8
    assert all(abs(a - b) <= 6 for (a, _), (b, _) in zip(_ys(rc), SP))


def test_title_dp_does_not_replace_correct_spaced_row():
    ink, rc = _spaced(SP)
    refit_column(rc, ink, "漢蘭臺令史班固撰", em=110.0, title_dp=True)
    assert all(abs(a - b) <= 6 for (a, _), (b, _) in zip(_ys(rc), SP)) and len(rc.items) == 8


def test_spaced_row_off_is_the_old_path():
    """缺省关：外壳什么都不加，结果与原流程（_refit_column）逐块相同（保证缺省逐字节同）。"""
    from open_guji_cv.impl.wenben.roster_segment import _refit_column
    cur = ((20, 142), (372, 410), (416, 440), (440, 508), (721, 858), (1070, 1185), (1424, 1527), (1546, 1613), (1774, 1877), (1897, 1993))
    kinds = ["char", "jiazhu_a", "jiazhu_a", "jiazhu_b", "char", "char", "char", "char", "char", "char"]
    ink, a = _spaced(cur, kinds)
    _, b = _spaced(cur, kinds)
    assert refit_column(a, ink, "漢蘭臺令史班固撰", em=110.0) == _refit_column(b, ink, "漢蘭臺令史班固撰", em=110.0)
    assert [(i.y0, i.y1, i.kind) for i in a.items] == [(i.y0, i.y1, i.kind) for i in b.items] and a.flags == b.flags


def test_worse_cut_guard():
    """DP 的等高先验把现有落在白缝里的切线拉进字身（史記 42:82:1「四」本来就矮）：_worse_cut 拦下。"""
    from open_guji_cv.impl.wenben.roster_segment import _worse_cut
    rows = np.zeros(100)
    rows[60:70] = 0.5                              # 字身
    cur = [0, 30, 50, 100]                         # 现切法：两条线都在白缝
    assert not _worse_cut(cur, [0, 31, 52, 100], rows, 0)
    assert _worse_cut(cur, [0, 31, 65, 100], rows, 0)


def test_guard_switches_default_off_and_not_in_dump():
    """护栏挂缺省关的新子键：已开 roster_title_dp／jiazhu_pair_wide_aspect 的册行为与参数哈希都不变（CV0 12-17）。"""
    p = RowSegmentParams()
    assert p.roster_title_dp_guard is True and p.jiazhu_wide_guard is True      # 2026-12-21 起缺省开（护栏随主开关一起开）
    d = p.model_dump()
    assert "roster_title_dp_guard" not in d and "jiazhu_wide_guard" not in d
    off = RowSegmentParams(roster_title_dp_guard=False, jiazhu_wide_guard=False)
    assert off.model_dump()["roster_title_dp_guard"] is False and off.model_dump()["jiazhu_wide_guard"] is False


def test_title_dp_guard_only_when_on():
    """`_title_dp_better` 的 guard 缺省关：先验把线拉进字身的重切照旧采用；开了才拦。"""
    import numpy as np
    from open_guji_cv.impl.wenben import roster_segment as RS
    ink = np.zeros((600, 60), bool)
    for a, b in ((10, 90), (100, 150), (160, 330), (340, 420), (430, 580)):
        ink[a:b, 10:50] = True
    chars = "一二三四五"
    its = [RS.RosterItem(y0=a, x0=10, y1=b, x1=50) for a, b in ((10, 90), (100, 150), (160, 330), (340, 420), (430, 580))]
    off = RS._title_dp_better(ink, 0, 600, chars, its)
    on = RS._title_dp_better(ink, 0, 600, chars, its, True)
    assert on is None or off is not None      # 开了护栏只会更严，不会多换


# ── 噪点格：列首印泥斑点各成一格，真字被挤并（汉书 07:2:3「漢蘭臺令史班固撰」）──────────────────────────
NC = ((200, 320), (500, 630), (900, 1030), (1300, 1440), (1660, 1780), (1800, 1900), (2020, 2230))   # 去斑后 7 块（固撰粘成一块）


def _noise_col(with_noise=True):
    ink = np.zeros((2500, 200), bool)
    for a, b in NC:
        ink[a:b, 40:160] = True
    if with_noise:
        for a in (14, 60, 110):                       # 列首远离字体的小斑点（面积 < 0.012 w²）
            ink[a:a + 6, 100:108] = True
    return ink


def test_noise_cells_rebuilt_from_clean_bands():
    ink = _noise_col()
    # 现状：3 块斑点各成一格＋令、史班、固撰（11 格里有 3 个噪点格，其中史班并一格）
    items = [RosterItem(y0=a, x0=40, y1=b, x1=160) for a, b in
             ((14, 20), (60, 66), (110, 116), (200, 320), (500, 630), (900, 1030), (1300, 1440), (1660, 1900), (2020, 2230))]
    rc = RosterColumn(items=items, em=120.0)
    assert refit_column(rc, ink, "漢蘭臺令史班固撰", em=120.0, title_dp=True, width=200.0) is True
    ys = sorted((it.y0, it.y1) for it in rc.items)
    assert len(ys) == 8 and ys[0] == (200, 320)               # 噪点格去掉，7 块凑成 8 块（劈最高的固撰）
    assert ys[-1][1] == 2230 and ys[-2][0] >= 2020 and ys[-2][1] <= 2230
    assert all(ink[a:b].any() for a, b in ys)


def test_noise_cells_ignored_when_all_cells_have_ink():
    from open_guji_cv.impl.wenben.roster_segment import _noise_cell_refit
    ink = _noise_col(with_noise=False)
    items = [RosterItem(y0=a, x0=40, y1=b, x1=160) for a, b in NC]
    rc = RosterColumn(items=items, em=120.0)
    assert _noise_cell_refit(rc, ink, 8, 200.0) is False      # 每格都有墨：不动手
    assert [(it.y0, it.y1) for it in rc.items] == list(NC)


def test_noise_cells_long_title_keeps_stroke_tail():
    """12 字题名列（趙尹韓張兩王列傳第四十六）：噪点格重建上限放到 12 字；末字下半的点画被去斑削掉（只剩矮矮一截），格界要回原墨定（41:2:5「六」）。
    整字高的带不动（后汉书 26:141:3「宋」上面的印泥点不吞进格）。"""
    ink = np.zeros((2500, 200), bool)
    ys = [(200 + 130 * i, 300 + 130 * i) for i in range(11)] + [(1630, 1670)]       # 末字只剩上半截 40px
    for a, b in ys:
        ink[a:b, 40:160] = True
    ink[1704:1710, 100:108] = True                              # 末字下半的小点（离字 > 0.15 列宽）：去斑会丢，原墨有
    ink[14:20, 100:108] = True                                   # 列首噪点
    ink[160:166, 100:108] = True                                 # 第一字上方 34px 的点：整字高的带不补，不吞
    items = [RosterItem(y0=14, x0=100, y1=20, x1=108)]
    items += [RosterItem(y0=a, x0=40, y1=b, x1=160) for a, b in ys[:10]]
    items += [RosterItem(y0=ys[10][0], x0=40, y1=1710, x1=160)]                      # 末两字并一格
    rc = RosterColumn(items=items, em=120.0)
    assert refit_column(rc, ink, "趙尹韓張兩王列傳第四十六", em=120.0, title_dp=True, width=200.0) is True
    got = sorted((it.y0, it.y1) for it in rc.items)
    assert len(got) == 12 and got[0] == ys[0]                     # 上方的点没吞进第一格
    assert got[-1][1] == 1710                                     # 末字格含下面的点
