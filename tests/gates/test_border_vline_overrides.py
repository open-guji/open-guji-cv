# -*- coding: utf-8 -*-
"""`border_detect.vline_overrides`（2026-11-02，史記文淵閣本 06 p63、04 p120/p122）：页级人核界行。"""
from __future__ import annotations

from open_guji_cv.seg.frame_types import BorderDetectionResult, HLine, VLine
from open_guji_cv.steps.border_detect import BorderDetectParams, _apply_vline_override


def test_default_not_in_params_dump():
    """缺省空：不进参数 dump，没配的书产物指纹不变。"""
    assert "vline_overrides" not in BorderDetectParams().model_dump()
    assert BorderDetectParams(vline_overrides={63: [0.0, 100.0]}).model_dump()["vline_overrides"] == {63: [0.0, 100.0]}


def _res(xs):
    top, bot = HLine(100.0, 0.0, "top"), HLine(900.0, 0.0, "bottom")
    vs = [VLine(x, 0.0) for x in xs]
    return BorderDetectionResult(width=1000, height=1000, top=top, bottom=bot, verticals=vs,
                                 vline_filled=[False] * len(vs), vline_segments=3)


def test_override_replaces_lines_sorted_and_straight():
    res = _res([167, 275, 363, 562])
    _apply_vline_override(res, [562, 0, 167, 363])
    assert [round(v.x_at(500.0)) for v in res.verticals] == [0, 167, 363, 562]
    assert res.vline_segments == 1 and res.vline_filled == [False] * 4
    assert all(v.k2 is None for v in res.verticals)


def test_expected_cols_pages_default_not_in_dump():
    """按页列数 expected_cols_pages（2026-11-12，殿本 vol01 p100 十列）：缺省空不进参数 dump，三处都一样。"""
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    from open_guji_cv.gates.column_gate import ColumnGateParams
    for cls in (BorderDetectParams, BorderDetectGateParams, ColumnGateParams):
        assert "expected_cols_pages" not in cls().model_dump()
        assert cls(expected_cols_pages={100: 10}).model_dump()["expected_cols_pages"] == {100: 10}


def test_two_point_override():
    """两点写法 [x_top, x_bottom]：在上／下版框线所在 y 处恰是给定 x，斜率直接算；单个数写法不变，可混用。"""
    res = _res([500])
    res.verticals = [VLine(500.0, 0.02)]
    _apply_vline_override(res, [[300.0, 340.0], 700.0])
    a, b = res.verticals                           # 按中点排序：320 在前、700 在后
    assert abs(a.x_at(100.0) - 300.0) < 1e-9 and abs(a.x_at(900.0) - 340.0) < 1e-9
    assert abs(b.x_at(500.0) - 700.0) < 1e-9 and b.slope == 0.02    # 单个数：中高处 x，借探测线斜率
