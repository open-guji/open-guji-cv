# -*- coding: utf-8 -*-
"""表格页格窗口 `border_detect_gate.table_grid`（CV1 2026-12-22，doc/formats/table_grid.md）：
缺省关逐字节不变、开着只给 `page_kinds.table` 点名页出 `table_grid`、线检失败记 `table_grid_failed` 页旗（CV0 合审 A3）。
自造数据（一张合成表页），不依赖仓外。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams, BorderDetectGateStep
from open_guji_cv.impl.table.grid import export
from open_guji_cv.products.kinds.border_detect_gate import BorderDetectGateManifest


def table_page(w=1788, h=2664):
    """合成表页：粗外框、一条中间竖线分两带、每带每 300px 一条横线、每格一个字块。"""
    g = np.full((h, w), 255, np.uint8)
    g[60:72, 40:w - 40] = 0
    g[h - 72:h - 60, 40:w - 40] = 0
    g[60:h - 60, 40:52] = 0
    g[60:h - 60, w - 52:w - 40] = 0
    g[72:h - 72, 900:903] = 0
    for y in range(400, h - 300, 300):
        g[y:y + 3, 52:900] = 0
        g[y:y + 3, 903:w - 52] = 0
    for y in range(250, h - 300, 300):
        for x0 in (300, 1300):
            g[y:y + 70, x0:x0 + 70] = 0
    return g


class _Ctx:
    """run_page 用到的最小上下文：只给原图、borders；别的产物都「没有」。"""
    def __init__(self, raw, params, borders):
        self._raw, self._p, self._b = raw, params, borders
        self.book = SimpleNamespace(expected_cols=2, ink=None)

    def params_for(self, step): return self._p
    def has_product(self, kind, page): return kind == "borders"
    def raw_page(self, page): return self._raw

    def product(self, kind, page):
        if kind == "borders":
            return self._b
        raise FileNotFoundError(kind)


def _borders(w, n_cols=2):
    xs = [w - 46, w // 2, 46][:n_cols + 1]
    v = [SimpleNamespace(x_at_top=float(x), slope=0.0) for x in xs]
    return SimpleNamespace(verticals=v, vline_filled=[False] * len(v), bend_w80_max=0.0, bend_w80_med=0.0,
                           top_outer_offset=-30.0, bottom_outer_offset=30.0, top_frame_kind="double",
                           bottom_frame_kind="double", head_raise=[], expected_cols=n_cols)


def _run(raw, **kw):
    params = BorderDetectGateParams(expected_cols_pages={1: 2}, **kw)
    return BorderDetectGateStep().run_page(_Ctx(raw, params, _borders(raw.shape[1])), 1)["border_detect_gate_manifest"]


def test_export_synthetic_table_cells():
    o = export(table_page(), declared=True)
    assert o["page_suggest"] == "table" and not o.get("error")
    assert [s["kind"] for s in o["strips"]] == ["table", "table"]
    assert all(len(s["cells"]) == 8 for s in o["strips"])
    assert all(c["ink"] == 1 for s in o["strips"] for c in s["cells"] if c["kind"] == "cell")


def test_export_failure_shape():
    o = export(np.full((100, 80), 255, np.uint8))
    assert o["error"].startswith("no_grid") and o["strips"] == [] and o["page_suggest"] == "unknown"


def test_param_and_manifest_default_off_not_in_dump():
    assert "table_grid" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(table_grid=True).model_dump()["table_grid"] is True
    assert "table_grid" not in BorderDetectGateManifest(page=1, admitted=True, n_cols=2, expected_cols=2).model_dump(mode="json")


def test_gate_off_table_page_has_no_grid():
    m = _run(table_page(), table_pages=[1])
    assert m.page_type == "table" and m.table_grid is None
    assert "table_grid" not in m.model_dump(mode="json")
    assert not any(f.startswith("table_grid_failed") for f in m.flags)


def test_gate_on_only_pages_named_in_page_kinds(monkeypatch):
    m = _run(table_page(), table_pages=[1], table_grid=True)
    assert m.page_type == "table" and m.admitted is False        # 照旧整页跳过
    assert m.table_grid["page_suggest"] == "table" and len(m.table_grid["strips"]) == 2
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "_full_grid", lambda *a, **k: False)      # 不让「完整栏格按正文走」把年表页救回
    m2 = _run(table_page(), table_grid=True)                      # 没被 page_kinds.table 点名：不出
    assert m2.table_grid is None


def test_gate_on_failure_flags_and_still_skips():
    m = _run(np.full((400, 300), 255, np.uint8), table_pages=[1], table_grid=True)
    assert m.table_grid is None and m.page_type == "table" and m.admitted is False
    assert any(f.startswith("table_grid_failed") for f in m.flags)


def test_cross_band_pages_param_default_off_and_routes_flag(monkeypatch):
    """table_grid_cross_band_pages：缺省空不进 dump；点名页（且 table_grid 开、table_pages 点名）才把 cross_band=True 传给线检。"""
    assert "table_grid_cross_band_pages" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(table_grid_cross_band_pages=[1]).model_dump()["table_grid_cross_band_pages"] == [1]
    import open_guji_cv.impl.table.grid as G
    seen = []
    real = G.export
    monkeypatch.setattr(G, "export", lambda g, declared=False, cross_band=False, **kw: (seen.append(cross_band), real(g, declared=declared, cross_band=cross_band))[1])
    _run(table_page(), table_pages=[1], table_grid=True)
    _run(table_page(), table_pages=[1], table_grid=True, table_grid_cross_band_pages=[1])
    _run(table_page(), table_pages=[1], table_grid=True, table_grid_cross_band_pages=[2])
    assert seen == [False, True, False]


def _mixed_page():
    """右半是正文列、左半是表。"""
    g = table_page()
    g[72:g.shape[0] - 72, 903:g.shape[1] - 52] = 255
    for y in range(120, 2400, 100):
        g[y:y + 60, 1300:1306] = 0
        g[y:y + 6, 1270:1340] = 0
    return g


def test_half_page_table_cols_gets_grid_only_in_named_columns(monkeypatch):
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "_full_grid", lambda *a, **k: False)
    b = _borders(1788)
    b.width = 1788
    b.verticals = [SimpleNamespace(x_at_top=x, slope=0.0) for x in (46.0, 887.0, 1741.0)]      # 真产物是右→左、x 从右边量

    def run(**kw):
        params = BorderDetectGateParams(expected_cols_pages={1: 2}, body_pages=[1], **kw)
        return BorderDetectGateStep().run_page(_Ctx(_mixed_page(), params, b), 1)["border_detect_gate_manifest"]
    off = run(table_cols={1: [2]})
    assert off.table_grid is None
    on = run(table_cols={1: [2]}, table_grid=True)
    assert on.page_type == off.page_type and on.admitted == off.admitted and on.flags == off.flags    # 页型、正文不受影响
    assert [(s["kind"], len(s["cells"])) for s in on.table_grid["strips"]] == [("body", 0), ("table", 8)]
    bad = run(table_cols={1: [9]}, table_grid=True)                    # 点名的列不存在：记旗，不静默
    assert bad.table_grid is None and any(f.startswith("table_grid_failed") for f in bad.flags)
    assert run(table_cols={2: [1]}, table_grid=True).table_grid is None


def test_whole_page_table_with_unrecognised_strip_is_flagged():
    m = _run(_mixed_page(), table_pages=[1], table_grid=True)          # 右半其实是正文：整页点名会丢这一半的字
    assert m.table_grid is not None and any(f.startswith("table_strip_missed") for f in m.flags)
    assert not any(f.startswith("table_strip_missed") for f in _run(table_page(), table_pages=[1], table_grid=True).flags)


def test_table_cols_ignored_and_out_of_fingerprint_when_grid_off():
    from open_guji_cv.core.page_params import page_token
    p = BorderDetectGateParams(table_cols={1: [2]})
    assert p.table_cols == {} and "table_cols" not in p.model_dump() and page_token("border_detect_gate", p, 1) is None
    q = BorderDetectGateParams(table_cols={1: [2]}, table_grid=True)
    assert page_token("border_detect_gate", q, 1) and page_token("border_detect_gate", q, 3) is None


def test_table_cols_copied_from_page_kinds():
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.pipeline import rehome_params
    got = rehome_params({"column_gate": {"table_cols": {1: [2]}, "expected_cols_pages": {1: 3}}})
    assert got["border_detect_gate"] == {"table_cols": {1: [2]}}       # 只带这一个字段，不带同名的别的字段
    assert got["column_geometry"]["table_cols"] == {1: [2]}
    assert "border_detect_gate" not in rehome_params({"column_gate": {"expected_cols_pages": {1: 3}}})


def test_table_x_ranges_merges_neighbours():
    from open_guji_cv.gates.border_detect_gate import _table_x_ranges
    b = SimpleNamespace(verticals=[SimpleNamespace(x_at_top=float(x)) for x in (100, 300, 500, 700, 900)])   # 右→左
    assert _table_x_ranges(b, [2, 3], 1000) == [(299.0, 699.0)]
    assert _table_x_ranges(b, [1, 3, 4], 1000) == [(99.0, 499.0), (699.0, 899.0)]
    assert _table_x_ranges(b, [7], 1000) == []
