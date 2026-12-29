"""表格页整页定线（impl/table/page_rows、grid.export 的整页法）与 table_layout：全用自造的图。"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.impl.table import page_rows as PR
from open_guji_cv.impl.table.grid import export
from open_guji_cv.impl.table.layout import layout_of
from open_guji_cv.products.kinds.table_layout import PageTableLayout

W, H = 1788, 2664
ROWS = list(range(400, 2300, 200))          # 10 条横线


def _page(vx=(900,), rows=ROWS, x0=52, x1=W - 52):
    """粗外框、内侧 14 px 一条细内框线、若干竖线，表格范围 [x0, x1] 里的横线。"""
    g = np.full((H, W), 255, np.uint8)
    for a, b in ((60, 72), (H - 72, H - 60)):
        g[a:b, 40:W - 40] = 0
    for a, b in ((40, 52), (W - 52, W - 40)):
        g[60:H - 60, a:b] = 0
    g[86:88, 52:W - 52] = 0
    g[H - 88:H - 86, 52:W - 52] = 0
    for x in vx:
        g[72:H - 72, x:x + 3] = 0
    for y in rows:
        g[y:y + 3, x0:x1] = 0
    return g


def _glyph(g, x, y, s=70):
    """「田」形字块。"""
    for d in (0, s // 2 - 3, s - 6):
        g[y + d:y + d + 6, x:x + s] = 0
        g[y:y + s, x + d:x + d + 6] = 0


def _rows(g, **kw):
    t = export(g, declared=True, **kw)
    return t, [(s["kind"], s.get("tab"), s.get("row"), [round(h["a"]) for h in s["hl"]]) for s in t["strips"]]


def _near(got, want, tol=4):
    return len(got) == len(want) and all(abs(a - b) <= tol for a, b in zip(got, want))


def test_rows_shared_and_inner_frame_not_counted():
    t, r = _rows(_page())
    assert t["rows_by"] == "page"
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 1, 2)]                # 右→左编号
    assert all(_near(x[3], ROWS) for x in r)                                         # 内框线不算横线
    assert [c["r"] for c in t["strips"][0]["cells"]] == list(range(11))              # 首尾两格也出，空格也占号


def test_faint_strip_filled_from_the_other():
    g = _page()
    for y in ROWS[3:6]:                                                             # 左栏三条线几乎磨没
        g[y:y + 3, 52:900] = 255
    t, r = _rows(g)
    left = t["strips"][1]
    assert _near(r[1][3], ROWS)
    assert [bool(h.get("interp")) for h in left["hl"]] == [i in (3, 4, 5) for i in range(10)]


def test_blind_strip_between_two_matching_blocks():
    """中间一栏横线全淡没了、两边对得齐：归同一张表，位置由两边推；中间写着一串大字压过这些位置的，仍整条当一格。"""
    g = _page(vx=(700, 1000))
    g[300:2400, 705:998] = 255
    _, r = _rows(g)
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 1, 2), ("table", 1, 3)]
    assert all(_near(x[3], ROWS) for x in r)
    for y in range(130, 2400, 90):
        _glyph(g, 815, y, 84)
    _, r = _rows(g)
    assert r[1][0] == "band"


def test_tilted_inner_frame_near_the_top_is_not_a_row():
    g = _page()
    for x in range(52, W - 52):
        y = 100 + (W - 52 - x) // 120
        g[y:y + 3, x] = 0
    _, r = _rows(g)
    assert all(_near(x[3], ROWS) for x in r)


def test_two_solid_rows_give_the_pitch_when_frames_agree():
    """两条实线，离上下版框都是整数个栏距：下面断断续续的线按这个栏距补；上下版框对不上就不补。"""
    want = [590, 1095, 1600, 2095]
    g = _page(rows=want[:2])
    for y in want[2:]:
        for x in range(60, W - 120, 100):
            g[y:y + 3, x:x + 35] = 0
    _, r = _rows(g)
    assert all(_near(x[3], want) for x in r)


def test_dashed_rows_filled_by_even_spacing():
    """只有头尾三条实线，中间全是断续的虚线：靠等距认出来。"""
    g = _page(rows=[ROWS[0], ROWS[1], ROWS[-1]])
    for y in ROWS[2:-1]:
        for x in range(60, W - 120, 100):
            g[y:y + 3, x:x + 45] = 0
    _, r = _rows(g)
    assert all(_near(x[3], ROWS) for x in r)


def test_double_height_row_is_not_split():
    """等距位置上一点线墨都没有的不补：那是一格两倍高。"""
    rows = [y for y in ROWS if y != ROWS[4]]
    _, r = _rows(_page(rows=rows))
    assert all(_near(x[3], rows) for x in r)


def test_lone_line_reduced_to_dots_is_filled_when_the_page_is_worn():
    """别的线都断断续续的页，中间一条只剩几个墨点：照等距补上。"""
    g = _page(rows=[])
    for y in ROWS:
        for x in range(60, W - 120, 100):
            if y != ROWS[4]:
                g[y:y + 3, x:x + 75] = 0
    for x in (300, 640, 1300):
        g[ROWS[4]:ROWS[4] + 3, x:x + 6] = 0
    _, r = _rows(g)
    assert all(_near(x[3], ROWS, 8) for x in r)


def test_heavy_strokes_in_text_are_not_lines():
    """正文列里的「一」「三」：横画像短线，但上下是字、行距不齐，凑不成表。"""
    g = _page(vx=(300, 550, 800, 1050, 1300, 1550), rows=[])
    for k, x in enumerate(range(620, 1500, 250)):
        y = 130 + 40 * k
        for n in range(16):
            if n % 4 == k % 4:
                for d in (0, 40, 80):                                                # 「三」
                    g[y + d:y + d + 12, x + 10:x + 140] = 0
            else:
                _glyph(g, x + 30, y, 100)
            y += 135 + 17 * ((n * 7 + k) % 3)
    t = export(g, declared=True)
    assert t["rows_by"] == "strip" and not any(s["kind"] == "table" for s in t["strips"])


def test_two_tables_when_rows_do_not_match():
    g = _page(vx=(900,), rows=[], x0=0)
    a, b = [500, 900, 1300, 1700, 2100], [350, 700, 1050, 1400, 1750, 2100, 2350]
    for y in a:
        g[y:y + 3, 903:W - 52] = 0
    for y in b:
        g[y:y + 3, 52:900] = 0
    _, r = _rows(g)
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 2, 1)]
    assert _near(r[0][3], a) and _near(r[1][3], b)


def test_x_ranges_keep_body_columns_out():
    """半文半表页：只在点名的范围里找表，右边正文列仍是 body、不出格。"""
    g = _page(vx=(900, 1300, 1500), x1=1300)
    for x in (1340, 1560):
        for y in range(120, 2400, 90):
            _glyph(g, x + 13 * (y // 90 % 5), y)
    t, r = _rows(g, x_ranges=[(46, 1300)])
    assert [x[:3] for x in r] == [("body", None, None), ("body", None, None), ("table", 1, 1), ("table", 1, 2)]
    assert all(_near(x[3], ROWS) for x in r[2:]) and t["strips"][0]["cells"] == []


def test_pitch_needs_a_majority():
    assert PR._pitch([0, 100, 200, 300, 500]) == 100
    assert PR._pitch([0, 100, 250, 470]) is None and PR._pitch([0, 100]) is None


def test_layout_counts_empty_cells_and_old_grid():
    t = export(_page(), declared=True)
    tabs = PageTableLayout(page=1, image_size=t["image_size"], tables=layout_of(t)).tables
    assert len(tabs) == 1 and tabs[0].size == [2, 11] and [c.at for c in tabs[0].cells][:2] == [[1, 1], [1, 2]]
    assert len(tabs[0].cells) == 22 and tabs[0].strips[0].sides[0].a < tabs[0].strips[0].sides[1].a
    assert layout_of(None) == [] and layout_of({"error": "no_grid", "strips": []}) == []
    old = {"vlines": [], "strips": [{"i": 1, "kind": "table", "cells": [{"r": 2, "quad": [[0, 0], [9, 0], [9, 9], [0, 9]]}]}]}
    assert layout_of(old)[0]["cells"][0]["at"] == [2, 3]                             # 旧产物没有 tab／row
    assert "tables" not in PageTableLayout(page=1).model_dump()


@pytest.mark.parametrize("bad", [np.full((400, 300), 255, np.uint8), np.zeros((H, W), np.uint8)])
def test_no_frame_page_does_not_raise(bad):
    assert "strips" in export(bad, declared=True)


def test_strips_outside_the_image_have_no_line():
    """表带一头伸出图外时，那一截按没有线算，不报错。"""
    ink = np.zeros((300, 200), np.uint8)
    see = PR._seen(ink)
    sc = PR._sc(200)
    assert PR.refine(see, -30, -10, 100.0, 0.0, sc, 12)[2] == 0.0
    assert PR.refine(see, 198, 240, 100.0, 0.0, sc, 12)[2] == 0.0
    assert PR.row_profile(ink, 200, 240, 50, 60, sc).tolist() == [0.0] * 10


def test_long_stroke_near_a_dashed_line_does_not_pull_the_line():
    """窄栏里「二」的末笔又长又平，紧挨着这一栏的淡虚线：线仍落在虚线上（和别的栏对得上）。"""
    g = _page(vx=(300,))
    y = ROWS[5]
    g[y:y + 3, 52:300] = 255
    for x in range(60, 296, 14):                                                     # 虚线
        g[y:y + 3, x:x + 6] = 0
    g[y - 18:y - 9, 86:270] = 0                                                      # 末笔
    _, r = _rows(g)
    left = min(r, key=lambda s: -s[2])
    assert _near(left[3], ROWS)


def _broken(g, y, x0, x1, on=30, off=60):
    """只剩残迹的横线：每 `on+off` 像素留 `on`。"""
    g[y:y + 3, x0:x1] = 255
    for x in range(x0 + 10, x1 - on, on + off):
        g[y:y + 3, x:x + on] = 0


def test_nearly_erased_strip_joins_its_neighbour():
    """邻栏的横线几乎印没了、只在线该在的地方留着一点点：并进这张表，位置照邻栏推。"""
    g = _page()
    for y in ROWS:
        _broken(g, y, 52, 900)
    t, r = _rows(g)
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 1, 2)]
    assert all(_near(x[3], ROWS, 6) for x in r)


def test_broken_vertical_line_counts_when_it_never_crosses_text():
    g = _page()
    for y in range(72, H - 72, 40):                                                 # 竖线断断续续，剩七成
        g[y:y + 12, 900:903] = 255
    _, r = _rows(g)
    assert [x[2] for x in r] == [1, 2]


def test_edge_strip_with_few_rows_and_a_text_stroke_joins_the_table():
    """靠边一栏只有两条横线看得清，又有三条字的长横：不自成一块，并进旁边的表，横线照旁边的。"""
    g = _page(vx=(700, 1200, 1500))
    for i, y in enumerate(ROWS):
        if i not in (1, 8):
            g[y:y + 3, 1503:W - 52] = 255
            for x in range(1510, W - 60, 40):
                g[y:y + 3, x:x + 16] = 0
    for y in (700, 1100, 1500):
        g[y:y + 4, 1520:1725] = 0
    t, r = _rows(g)
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 1, 2), ("table", 1, 3), ("table", 1, 4)]
    assert _near(r[0][3], ROWS, 6)


def _dots(g, x, on, step, y0=72, y1=H - 72):
    """竖线印成一段一段：每 `step` 像素里留 `on` 像素。"""
    g[y0:y1, x:x + 3] = 255
    for y in range(y0, y1, step):
        g[y:y + on, x:x + 3] = 0


def test_vertical_line_worn_to_dots_counts_when_both_sides_are_clear():
    g = _page()
    _dots(g, 900, 26, 58)                                                           # 连续率不到一半
    t, r = _rows(g)
    assert [x[:3] for x in r] == [("table", 1, 1), ("table", 1, 2)]
    for y in range(110, H - 200, 45):                                               # 同样断续，左右都挨着墨：是字的竖笔
        g[y:y + 30, 860:896] = 0
    t, r = _rows(g)
    assert len(r) == 1


def test_worn_line_beside_a_wrong_frame_is_kept():
    """最左一栏很窄、那条竖线有点断：外侧还有一条真线，就不是贴着版框的内框线残段。"""
    g = _page(vx=(85, 240, 1000))
    _dots(g, 240, 38, 50)
    t, r = _rows(g)
    assert [x[0] for x in r] == ["table"] * 3


def test_stray_row_in_a_single_strip_returns_to_the_middle():
    """只有一栏时，某条淡线贴到了旁边的长横上：回到上下两条的正中近处重找。"""
    g = _page(vx=())
    y = ROWS[4]
    _broken(g, y, 52, W - 52, 30, 40)
    g[y - 20:y - 12, 300:1500] = 0
    _, r = _rows(g)
    assert len(r) == 1 and _near(r[0][3], ROWS, 6)


# ---- 借邻页的横线位置（`like`）----

NARROW = [180 + 92 * i for i in range(26)]                 # 26 条、栏距 92


def _shape(rows):
    return PR.shapes(export(_page(rows=rows), declared=True))[0]


def _worn(rows, keep):
    """只有 `keep` 这几条还看得见，也断断续续（七成有墨），别的印没了。"""
    g = _page(rows=[])
    for i in keep:
        for x in range(60, W - 60, 50):
            g[rows[i]:rows[i] + 3, x:x + 35] = 0
    return g


def test_worn_page_takes_rows_from_its_neighbours():
    g = _worn(NARROW, (3, 4, 5, 6, 12, 19, 20, 21, 23))
    like = [_shape(NARROW)]
    assert not all(_near(x[3], NARROW) for x in _rows(g)[1])                        # 自己定不全
    _, r = _rows(g, like=like)
    assert all(_near(x[3], NARROW, 8) for x in r)


def test_page_of_dashes_only_becomes_a_table_with_its_neighbours():
    """整页都是断续的虚线，自己认不成表；邻页是同一张表，照它的样子定。邻页的样子合不上的，照旧不是表。"""
    g = _page(vx=(), rows=[])
    for y in ROWS:
        for x in range(60, W - 60, 60):
            g[y:y + 3, x:x + 27] = 0
    assert all(k != "table" or not _near(h, ROWS, 8) for k, _, _, h in _rows(g)[1])
    r = _rows(g, like=[_shape(ROWS)])[1]
    assert [x[0] for x in r] == ["table"] and _near(r[0][3], ROWS, 8)
    odd = [250 + 170 * i for i in range(12)]
    assert _rows(g, like=[_shape(odd)])[1] == _rows(g)[1]


def test_dashes_halfway_between_solid_lines_halve_the_pitch():
    """实线隔一条才有一条，中间的都是虚线：栏距按虚线算，一条也不漏。中间没有线的，是真的那么高。"""
    rows = [300 + 100 * i for i in range(19)]
    g = _page(rows=rows[::2])
    assert all(_near(x[3], rows[::2]) for x in _rows(g)[1])
    for y in rows[1::2]:
        for x in range(60, W - 60, 60):
            g[y:y + 3, x:x + 18] = 0
    assert all(_near(x[3], rows, 6) for x in _rows(g)[1])


def test_other_layouts_are_not_borrowed():
    fine = [int(200 + 100 * i) for i in range(23)]                                  # 邻页栏数多一倍，本页印得清楚
    g = _page()
    assert _rows(g, like=[_shape(fine)])[1] == _rows(g)[1]
    odd = [250 + 170 * i for i in range(12)]                                        # 合不上
    assert _rows(g, like=[_shape(odd)])[1] == _rows(g)[1]


def test_shape_needs_two_neighbours_that_agree():
    a, b = [0.1, 0.3, 0.5, 0.7, 0.9], [0.12, 0.32, 0.52, 0.72, 0.92]
    c = [0.1, 0.3, 0.55, 0.7, 0.9]
    assert PR.same_shape(a, b) and not PR.same_shape(a, c) and not PR.same_shape(a, a[:4])
    assert len(PR.common_shapes([[a], [b], [c]])) == 1
    assert PR.common_shapes([[a, a], [c]]) == []


def test_last_strip_runs_to_the_open_page_side():
    """订口一侧没有版框，横线一直画到图边：最后一栏也要出格；版框外的白边不算一栏。"""
    full = _page(vx=(500, 900, 1300))
    g = full[:, 300:]                                                               # 左边切在一栏当中，没有版框
    t, r = _rows(np.ascontiguousarray(g))
    assert [x[0] for x in r] == ["table"] * 4 and all(_near(x[3], ROWS) for x in r)
    wide = np.full((H, W + 200), 255, np.uint8)
    wide[:, 200:] = full
    assert len(_rows(wide)[1]) == 4


def test_worn_last_line_beside_the_open_page_side_is_kept():
    """版心那一侧图边没有版框：离图边近的断续竖线就是表的边线，不是内框线的残段；表格不画到版心里。"""
    g = _page(vx=(500, 900), x1=1300)[:, :1330].copy()
    for y in range(72, H - 72):                                                     # 边线一段段断开，离图边 30 px
        if (y // 10) % 16 < 9:
            g[y, 1300:1303] = 0
    t, r = _rows(np.ascontiguousarray(g))
    right = max(g.shape[1] - 1 - min(q[0] for q in c["quad"]) for s in t["strips"] for c in s["cells"])
    assert [x[0] for x in r] == ["table"] * 3 and abs(right - 1301) <= 6
