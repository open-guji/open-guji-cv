"""切分第三轮（2027-01-01）：人钉界行过期、误判抬头、满列多切一格、大印题名列、段尾并进正文字、列首残墨。数据现造。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.impl.keben.row_boundaries import Cell
from open_guji_cv.impl.keben.border import VLine
from open_guji_cv.impl.wenben import jiazhu_step as J
from open_guji_cv.impl.wenben import roster_segment as RS
from open_guji_cv.seg.rule_cover import override_is_stale
from open_guji_cv.steps import row_segment as R
from open_guji_cv.steps.row_segment_seal import _blank_frame_junk


# ── 人钉界行对不上页图 ──
def _page(rules=True):
    g = np.full((900, 900), 255, np.uint8)
    for x in range(50, 851, 100):
        if rules:
            g[40:860, x:x + 2] = 0
        for y in range(60, 840, 100):
            g[y:y + 60, min(x + 20, 838):min(x + 80, 898)] = 0
    return g


def _lines(dx=0):
    # VLine 的 x 从右边量起
    return [VLine(x_at_top=float(899 - x + dx), slope=0.0) for x in range(50, 851, 100)]


def test_override_stale_only_when_pins_miss_and_auto_hits():
    g = _page()
    assert override_is_stale(g, _lines(), _lines(40), 40, 860)[0]              # 整页偏 40 px
    assert not override_is_stale(g, _lines(), _lines(2), 40, 860)[0]           # 钉得准
    assert not override_is_stale(g, _lines(40), _lines(), 40, 860)[0]          # 自动的偏、钉的准：留钉子
    assert not override_is_stale(_page(rules=False), _lines(), _lines(40), 40, 860)[0]   # 界行印淡了看不见：不判
    assert not override_is_stale(g, _lines(), _lines(40)[:-1], 40, 860)[0]     # 条数不同不判


# ── 误判抬头 ──
def test_gate_raise_conflict():
    occ = set(range(1, 10))
    assert R._gate_raise_conflicts(0, 1, occ, False)
    assert not R._gate_raise_conflicts(0, 1, occ, True)              # 列窗真高出版框
    assert not R._gate_raise_conflicts(0, 1, occ - {1}, False)       # 表首字低一格
    assert not R._gate_raise_conflicts(1, 1, occ, False)             # 表也说抬头


# ── 满列多切一格 ──
def _cells(ys):
    return [Cell(slot=i + 1, y0=float(a), y1=float(b), x0=0.0, x1=100.0, kind="char") for i, (a, b) in enumerate(zip(ys, ys[1:]))]


def _col_img(blocks, h=600):
    g = np.full((h, 100), 255, np.uint8)
    for a, b in blocks:
        g[a:b, 20:80] = 0
    return g


def test_minus_one_better_accepts_split_char_and_rejects_real_full_column():
    img = _col_img([(10, 90), (110, 190), (210, 290), (310, 390), (410, 490), (510, 590)])
    good = [0, 100, 200, 300, 400, 500, 600]
    assert R._minus_one_better(img, _cells([0, 100, 200, 250, 300, 400, 500, 600]), _cells(good), 100.0)[0]
    # 图上真有六个字，少一格只会切坏
    assert not R._minus_one_better(img, _cells(good), _cells([0, 120, 240, 360, 480, 600]), 100.0)[0]
    # 两边都没切到字、少一格只是把两个字挤一起
    assert not R._minus_one_better(img, _cells(good), _cells([0, 200, 300, 400, 500, 600]), 100.0)[0]


# ── 大印盖着的题名列 ──
def _stained(stain_top=True):
    rng = np.random.default_rng(1)
    w, ink = 190, np.zeros((1500, 190), bool)
    tops = [200, 360, 520, 680, 840, 1000, 1160, 1262]           # 末两字挨得近
    for y in tops:
        for k in range(3):
            ink[y + 40 * k:y + 40 * k + 14, 40:150] = True       # 三横一竖，笔画粗 14
        ink[y:y + 94, 88:102] = True
    if stain_top:
        for y, x in zip(rng.integers(0, 146, 900), rng.integers(0, 184, 900)):
            ink[y:y + 4, x:x + 5] = True
    items = [(0, 150)] + [(y, y + 94) for y in tops[:6]] + [(1160, 1356)]
    return ink, w, RS.RosterColumn(items=[RS.RosterItem(y0=a, x0=40, y1=b, x1=150) for a, b in items], em=120.0), tops


def test_stain_cell_gives_slot_back_to_merged_pair():
    ink, w, rc, tops = _stained()
    assert RS._stain_cell_refit(rc, ink, 8, w)
    assert len(rc.items) == 8 and "roster_ref_refit" in rc.flags
    for it, y in zip(rc.items, tops):
        assert abs(it.y0 - y) <= 14 and abs(it.y1 - (y + 94)) <= 14


def test_stain_refit_leaves_clean_column_alone():
    ink, w, rc, tops = _stained(stain_top=False)
    rc.items = [RS.RosterItem(y0=y, x0=40, y1=y + 94, x1=150) for y in tops]
    assert not RS._stain_cell_refit(rc, ink, 8, w)


def test_drop_top_rule():
    def rc(first):
        return RS.RosterColumn(items=[RS.RosterItem(*first), RS.RosterItem(120, 20, 220, 120), RS.RosterItem(240, 20, 340, 120)], em=120.0)
    a = rc((5, 10, 25, 130))
    assert RS._drop_top_rule(a, "列傳", 120.0) and len(a.items) == 2
    assert not RS._drop_top_rule(rc((5, 10, 25, 130)), "一傳", 120.0)        # 首字本来就是一横
    assert not RS._drop_top_rule(rc((5, 10, 90, 130)), "列傳", 120.0)        # 是个整字


# ── 夹注段尾并进左右结构的正文字 ──
def test_seg_end_grid():
    ink = np.zeros((700, 100), bool)
    ink[200:390, 10:40] = ink[200:390, 60:90] = True
    ink[410:490, 10:40] = ink[410:490, 60:90] = True                        # 「列」：中缝正对夹注缝
    nxt = {5: [NS(kind="char", y0=402.0)]}
    y = J._seg_end_grid(ink, nxt, 3, 2, 200, 490, 100.0)
    assert y is not None and 390 <= y <= 410
    assert J._seg_end_grid(ink, nxt, 3, 2, 200, 395, 100.0) is None         # 段长正常
    assert J._seg_end_grid(ink, {}, 3, 2, 200, 490, 100.0) is None          # 下一格不是正文字


# ── 表末段低一格、段首的真字不记空 ──
def test_head_up_keeps_real_char():
    def run(last_ink):
        g = np.full((600, 100), 255, np.uint8)
        for k in (2, 3):                                                    # 第 3、4 格有字
            g[100 * k + 15:100 * k + 85, 15:85] = 0
        if last_ink:
            g[415:485, 15:85] = 0
        cells = _cells([0, 100, 200, 300, 400, 500, 600])
        for c in cells:
            if c.slot in (1, 2, 6) or (c.slot == 5 and not last_ink):
                c.kind = "blank"
        _blank_frame_junk(g, cells, {1, 4, 5}, (0.0, 100.0), 128, 100.0, in_seal=lambda c: True, seal_gaps=True)
        return next(c.kind for c in cells if c.slot == 3)
    assert run(False) == "char"                                             # 表说 4–5、图上 3–4：第 3 格是真字
    assert run(True) == "blank"                                             # 末格有墨，表没低：照旧记空


# ── 列首残墨、孤点 ──
def _res(cells):
    import dataclasses

    @dataclasses.dataclass
    class Res:
        cells: list
    return Res(cells)


def test_tidy_ends():
    g = np.full((600, 100), 255, np.uint8)
    g[60:190, 45:57] = 0                                                    # 首字从 60 起，格从 100 起
    g[250:255, 50:55] = 0                                                   # 第 2 格只有一个黑点
    g[310:390, 20:80] = 0
    cells = _cells([100, 200, 300, 400])
    for c in cells:
        c.ink_ratio = 0.002 if c.slot == 2 else 0.2
    out = R._tidy_ends(_res(cells), g, 100.0).cells
    assert 50 <= out[0].y0 <= 60 and out[1].kind == "blank" and out[2] == cells[2]
    ok = _res(_cells([50, 200]))
    ok.cells[0].ink_ratio = 0.2
    assert R._tidy_ends(ok, g, 100.0) is ok                                 # 没有要改的原样返回
