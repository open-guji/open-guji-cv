# -*- coding: utf-8 -*-
"""扁条闸（CV4 2026-12-21，字貫册3 单横错放）：放行字是 一二三丁、字框像框线残段 → 退回待审（seg_defect／flat_bar）。判据全是相对本侧中位数的比值。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _flat_bar_pass, flat_bar_defects


def _cell(i, y, h, w=100.0, sub=None):
    return {"id": f"v:1:1:{i}", "cell_type": "char", "sub": sub, "height": h, "width": w, "bbox_page": [0, y, w, y + h]}


def _lane(n=8, h=100.0):
    return [_cell(i, i * 120.0, h) for i in range(1, n + 1)]


def _cols(cells):
    return [{"col": 1, "chars": cells}]


def test_normal_bar_not_flagged():
    cells = _lane(); cells[3] = _cell(4, 360.0, 20.0)       # 一：厚度比 0.2、居中
    assert flat_bar_defects(_cols(cells), {"v:1:1:4"}) == {}


def test_thin_flagged_anywhere():
    cells = _lane(); cells[3] = _cell(4, 360.0, 8.0, w=70.0)
    assert flat_bar_defects(_cols(cells), {"v:1:1:4"}) == {"v:1:1:4": ["thin"]}


def test_lane_end_thin_flagged_only_at_end():
    cells = _lane(); cells[0] = _cell(1, 0.0, 13.0)         # 列首、0.13
    cells[4] = _cell(5, 480.0, 13.0)                        # 同样厚度在列中间不拦
    assert flat_bar_defects(_cols(cells), {"v:1:1:1", "v:1:1:5"}) == {"v:1:1:1": ["lane_end"]}


def test_long_bar_and_narrow():
    cells = _lane(); cells[2] = _cell(3, 240.0, 12.0, w=130.0)   # 宽高比 10.8
    cells[5] = _cell(6, 600.0, 30.0, w=40.0)                      # 宽 0.4×中位数
    got = flat_bar_defects(_cols(cells), {"v:1:1:3", "v:1:1:6"})
    assert "long_bar" in got["v:1:1:3"] and got["v:1:1:6"] == ["narrow"]


def test_short_lane_not_judged():
    cells = _lane(3); cells[0] = _cell(1, 0.0, 5.0)
    assert flat_bar_defects(_cols(cells), {"v:1:1:1"}) == {}


def test_lanes_are_per_sub():
    a = [_cell(i, i * 60.0, 50.0, w=50.0, sub="a") for i in range(1, 7)]
    b = [_cell(i, i * 60.0, 5.0, w=50.0, sub="b") for i in range(1, 7)]
    for x in b:
        x["id"] = x["id"] + "b"
    a[2]["height"] = 4.0; a[2]["width"] = 34.0; a[2]["bbox_page"] = [0, 180.0, 34.0, 184.0]                      # a 侧中位数 50，一格 5 → thin
    assert flat_bar_defects(_cols(a + b), {a[2]["id"]}) == {a[2]["id"]: ["thin"]}          # b 侧全是细条，中位数跟着变，不误拦


def _rec(i, ch, admit=True, prov="lib", channel="match"):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence={}, doubts=[])


def test_pass_demotes_only_bar_chars_non_human():
    cells = _lane(); cells[3] = _cell(4, 360.0, 8.0, w=70.0); cells[4] = _cell(5, 480.0, 8.0, w=70.0); cells[5] = _cell(6, 600.0, 8.0, w=70.0)
    ctx = NS(product=lambda kind, page: {"columns": _cols(cells)}, log=lambda m: None)
    bar, human, other = _rec("v:1:1:4", "一"), _rec("v:1:1:5", "一", prov="human", channel="human"), _rec("v:1:1:6", "丶")
    n = _flat_bar_pass(ctx, 1, [NS(chars=[bar, human, other])])
    assert n == 1 and not bar.admit and bar.channel is None and bar.provenance == ""
    assert bar.doubts == ["seg_defect", "flat_bar"] and bar.evidence["flat_bar"] == ["thin"]
    assert bar.evidence["demoted_from"]["by"] == "flat_bar"
    assert human.admit and other.admit


def test_pass_no_product_is_noop():
    def boom(kind, page):
        raise KeyError(kind)
    r = _rec("v:1:1:4", "一")
    assert _flat_bar_pass(NS(product=boom, log=lambda m: None), 1, [NS(chars=[r])]) == 0 and r.admit
