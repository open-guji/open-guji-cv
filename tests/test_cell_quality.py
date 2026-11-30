"""出口闸字框质量模型（gates/cell_quality）：归一化与标量自造图核对；闸里的记分、加旗、并拦截档用假分数核对（不要 torch）。"""
import importlib.util
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.gates import cell_quality as cq


def _page():
    g = np.full((600, 300), 255, np.uint8)
    g[100:180, 100:160] = 0        # 字 1：实心块
    g[220:300, 100:160] = 0        # 字 2
    g[340:345, 100:160] = 0        # 字 3：一道横（高 5px，不进模型）
    return g


BOXES = [(100, 100, 160, 180), (100, 220, 160, 300), (100, 340, 160, 345)]


def test_norm_crop_piecewise_mapping():
    """框内映到中间 64×40：实心字整块是墨；上下留边是纸；通道 1 标出本列别的框。"""
    x = cq.norm_crop(_page(), (255.0, 0.0), BOXES[0], [BOXES[1]], 120.0, 60.0)
    assert x.shape == (2, cq.OUT_H, cq.OUT_W) and x.dtype == np.uint8
    inner = x[0, cq.H_M:cq.H_M + cq.H_IN, cq.W_M:cq.W_M + cq.W_IN]
    assert inner[2:-2, 2:-2].min() >= 250 and inner.min() >= 150      # 框内全是墨（贴边一圈被缩小前的模糊带淡）
    assert x[0, :cq.H_M - 1].max() == 0                         # 上边 0.5 格距内是纸
    assert x[0, cq.H_M + cq.H_IN + 18:, cq.W_M:cq.W_M + cq.W_IN].max() >= 250     # 下边 0.5 格距（60px）里露出字 2 的头（从 40px 起）
    assert x[1, :cq.H_M + cq.H_IN].max() == 0 and x[1, cq.H_M + cq.H_IN + 18:, cq.W_M + 2:cq.W_M + cq.W_IN - 2].min() == 255


def test_page_inputs_scalars_and_small_box_skipped():
    cols = [{"boxes": BOXES, "subs": [False, False, False], "period": 120.0}]
    X, S, idx = cq.page_inputs(_page(), cols)
    assert idx == [(0, 0), (0, 1)] and X.shape == (2, 2, cq.OUT_H, cq.OUT_W)
    h_p, w_r, sub, first, last, sw = S[0]
    assert abs(h_p - 80 / 120) < 1e-6 and abs(w_r - 1.0) < 1e-6 and sub == 0 and first == 1 and last == 0
    assert S[1][3] == 0 and S[1][4] == 0           # 字 2 不是列尾（列尾是被跳过的那格）
    assert 0.5 < sw < 2.0


def test_clean_page_removes_specks_only():
    g = _page()
    g[400:403, 50:53] = 0          # 9px 墨点
    out = cq.clean_page(g, 128, 255.0)
    assert out[401, 51] == 255 and out[150, 130] == 0
    assert cq.clean_page(_page(), 128, 255.0) is not None


def test_unusable_and_sha_for_unknown_net():
    assert cq.weight_sha("cellq_no_such_v0") == ""
    why = cq.unusable("cellq_no_such_v0")
    assert why and ("torch" in why or "权重" in why)


def test_params_dump_off_by_default_and_sha_when_on():
    """缺省关：相关键都不进参数 dump（指纹同加参数前）；开了进 dump，另带权重 sha。"""
    from open_guji_cv.gates.cut_gate import CutGateParams
    d = CutGateParams().model_dump()
    assert not [k for k in d if k.startswith("quality_") or k.startswith("cell_quality")]
    d = CutGateParams(cell_quality="cellq_v1").model_dump()
    assert d["cell_quality"] == "cellq_v1" and d["quality_hold_cell"] == 0.9 and "cell_quality_sha" in d


def test_cells_quality_dump_omitted_when_empty():
    from open_guji_cv.products.kinds.row_segment_gate import CellQuality, RowSegmentGateColumn
    c = RowSegmentGateColumn(col=3, admitted=True)
    d = c.model_dump(mode="json")
    assert "cells_quality" not in d and "quality_sum" not in d
    c.cells_quality = [CellQuality(slot=5, foreign=0.8, trunc=0.0, merge=0.7, split=0.0)]
    c.quality_sum = 0.8
    d = c.model_dump(mode="json")
    assert d["cells_quality"][0] == {"slot": 5, "sub": None, "char_id": None, "bbox_page": None,
                                     "foreign": 0.8, "trunc": 0.0, "merge": 0.7, "split": 0.0}
    assert RowSegmentGateColumn.model_validate(d).quality_sum == 0.8


def _fake_gate(monkeypatch, scores, **params):
    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    g = _page()
    W = g.shape[1]
    chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i}",
                             bbox_page=[W - b[2], b[1], W - b[0], b[3]]) for i, b in enumerate(BOXES)]
    ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars)]),
                          raw_page=lambda page: g)
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
    cells = SimpleNamespace(columns=[SimpleNamespace(col=1, period=120.0)])
    monkeypatch.setattr(cut_gate.cellq, "score_page", lambda net, gray, cols: [np.asarray(scores, np.float32)])
    p = cut_gate.CutGateParams(cell_quality="cellq_v1", **params)
    cut_gate.quality_flags(ctx, 1, man, cells, p)
    return man.columns[0]


def test_quality_flags_records_flags_and_hold(monkeypatch):
    rc = _fake_gate(monkeypatch, [[0.95, 0.0, 0.9, 0.0], [0.1, 0.35, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]])
    assert [(q.slot, q.hold) for q in rc.cells_quality] == [(1, True), (2, False)]      # 第 3 格最大分 < 0.3 不记
    assert rc.quality_sum == pytest.approx(0.95 + 0.35, abs=1e-3)
    assert any(f.startswith("cell_quality_low：slot 1（0.95）") for f in rc.flags)
    assert any(f.startswith("col_quality_low") for f in rc.flags)                       # 一格 ≥0.9 就记列级旗
    assert [(f.slot, f.hold, f.hits) for f in rc.cells_foreign] == [(1, True, ["cell_quality_low"])]
    assert rc.cells_foreign[0].model_dump(mode="json")["hold"] is True


def test_quality_hold_column_rule_and_off(monkeypatch):
    sc = [[0.6, 0.0, 0.0, 0.0], [0.0, 0.55, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
    rc = _fake_gate(monkeypatch, sc)
    assert not rc.cells_foreign and [q.hold for q in rc.cells_quality] == [False, False]      # 缺省只拦单格 ≥0.9
    assert any(f.startswith("col_quality_low") for f in rc.flags)                             # 两格 ≥0.5
    rc = _fake_gate(monkeypatch, sc, quality_hold_col_n=2)
    assert [q.hold for q in rc.cells_quality] == [True, True] and len(rc.cells_foreign) == 2
    rc = _fake_gate(monkeypatch, [[0.95, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], quality_hold_cell=0)
    assert not rc.cells_foreign and rc.cells_quality[0].hold is False


@pytest.mark.skipif(importlib.util.find_spec("torch") is None or not cq.model_path("cellq_v1").is_file(),
                    reason="要 torch 与 cellq_v1 权重")
def test_score_page_shape_and_range():
    cols = [{"boxes": BOXES, "subs": [False, False, False], "period": 120.0}, {"boxes": [], "subs": [], "period": None}]
    out = cq.score_page("cellq_v1", _page(), cols)
    assert [o.shape for o in out] == [(3, 4), (0, 4)]
    assert float(out[0].min()) >= 0 and float(out[0].max()) <= 1
    assert float(out[0][2].max()) == 0          # 高不到 6px 的框不进模型，记 0
