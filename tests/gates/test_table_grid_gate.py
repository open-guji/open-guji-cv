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
    monkeypatch.setattr(G, "export", lambda g, declared=False, cross_band=False: (seen.append(cross_band), real(g, declared=declared, cross_band=cross_band))[1])
    _run(table_page(), table_pages=[1], table_grid=True)
    _run(table_page(), table_pages=[1], table_grid=True, table_grid_cross_band_pages=[1])
    _run(table_page(), table_pages=[1], table_grid=True, table_grid_cross_band_pages=[2])
    assert seen == [False, True, False]
