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
    """缺省关：相关键都不进参数 dump（指纹同加参数前）；开了进 dump，另带权重 sha；拦截头取缺省值时不进 dump。"""
    from open_guji_cv.gates.cut_gate import CutGateParams
    d = CutGateParams(cell_quality="").model_dump()
    assert not [k for k in d if k.startswith("quality_") or k.startswith("cell_quality")]
    d = CutGateParams(cell_quality="cellq_v1").model_dump()
    assert "quality_hold_heads" not in CutGateParams.model_fields
    assert "quality_hold_heads" not in d
    assert d["cell_quality"] == "cellq_v1" and d["quality_hold_cell"] == 0.9 and "cell_quality_sha" in d
    assert d["quality_calib"] == "" and "quality_calib_sha" not in d and d["quality_col_flag"] == 0.15     # 缺省不出列级判官
    assert "quality_calib_sha" in CutGateParams(cell_quality="cellq_v1", quality_calib="keben").model_dump()


def test_cells_quality_dump_omitted_when_empty():
    from open_guji_cv.products.kinds.row_segment_gate import CellQuality, RowSegmentGateColumn
    c = RowSegmentGateColumn(col=3, admitted=True)
    d = c.model_dump(mode="json")
    assert "cells_quality" not in d and "quality_sum" not in d and "col_score" not in d
    c.cells_quality = [CellQuality(slot=5, foreign=0.8, trunc=0.0, merge=0.7, split=0.0)]
    c.quality_sum = 0.8
    d = c.model_dump(mode="json")
    assert d["cells_quality"][0] == {"slot": 5, "sub": None, "char_id": None, "bbox_page": None,
                                     "foreign": 0.8, "trunc": 0.0, "merge": 0.7, "split": 0.0}
    assert RowSegmentGateColumn.model_validate(d).quality_sum == 0.8
    c.col_score = 0.412
    assert RowSegmentGateColumn.model_validate(c.model_dump(mode="json")).col_score == 0.412


def _fake_gate(monkeypatch, scores, wrong=None, seal=(), **params):
    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    g = _page()
    W = g.shape[1]
    chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i}",
                             bbox_page=[W - b[2], b[1], W - b[0], b[3]],
                             flags=["seal_region"] if i + 1 in seal else []) for i, b in enumerate(BOXES)]
    ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars)]),
                          raw_page=lambda page: g)
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
    cells = SimpleNamespace(columns=[SimpleNamespace(col=1, period=120.0)])
    sc = [np.asarray(scores, np.float32)]
    monkeypatch.setattr(cut_gate.cellq, "unusable", lambda name: None)      # 打分被 fake：别因本机缺 torch／权重走降级
    monkeypatch.setattr(cut_gate.cellq, "load_calib", lambda net, calib: None if wrong is None else {"fake": True})
    monkeypatch.setattr(cut_gate.cellq, "score_page",
                        lambda net, gray, cols, calib=None: sc if calib is None else (sc, [wrong]))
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


def test_split_head_not_held_by_default(monkeypatch):
    """split 头高（笔画简单的字常被判成半个字）只记旗不拦；改 QUALITY_HOLD_HEADS 常量才拦。"""
    from open_guji_cv.gates import cut_gate
    sc = [[0.0, 0.0, 0.0, 0.97], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
    rc = _fake_gate(monkeypatch, sc)
    assert not rc.cells_foreign and rc.cells_quality[0].hold is False
    assert any(f.startswith("cell_quality_low：slot 1") for f in rc.flags)
    monkeypatch.setattr(cut_gate, "QUALITY_HOLD_HEADS", "foreign,trunc,merge,split")
    rc = _fake_gate(monkeypatch, sc)
    assert rc.cells_quality[0].hold is True and rc.cells_foreign[0].hold is True


def test_col_score_from_column_judge(monkeypatch):
    """有列级判官系数表：落 col_score＝1−切错概率，列级旗按 quality_col_flag 判（不再按格数）。"""
    sc = [[0.6, 0.0, 0.0, 0.0], [0.0, 0.55, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
    rc = _fake_gate(monkeypatch, sc, wrong=0.7)
    assert rc.col_score == pytest.approx(0.3) and any(f.startswith("col_quality_low：列级判官") for f in rc.flags)
    rc = _fake_gate(monkeypatch, sc, wrong=0.05)
    assert rc.col_score == pytest.approx(0.95) and not any(f.startswith("col_quality_low") for f in rc.flags)
    assert any(f.startswith("cell_quality_low") for f in rc.flags)                 # 格级旗照记
    rc = _fake_gate(monkeypatch, sc, wrong=0.05, quality_col_flag=0.04)
    assert any(f.startswith("col_quality_low") for f in rc.flags)
    assert _fake_gate(monkeypatch, sc).col_score is None                           # 没有系数表：不出 col_score


def test_col_feats_and_wrong_p():
    S = np.array([[1.0, 1, 0, 1, 0, 1], [1.5, 1, 0, 0, 0, 1], [0.5, 1, 1, 0, 1, 1]], np.float32)
    P = np.array([[0.95, 0, 0.9, 0], [0.1, 0.6, 0, 0.2], [0, 0, 0, 0]], np.float32)
    f = dict(zip(cq.COL_FEATS, cq.col_feats(P, S)))
    assert len(cq.col_feats(P, S)) == len(cq.COL_FEATS)
    assert f["top1"] == pytest.approx(0.95) and f["top2"] == pytest.approx(0.6) and f["top3"] == 0
    assert f["sum3"] == pytest.approx(np.log1p(1.55)) and f["n5"] == pytest.approx(np.log1p(2)) and f["n9"] == pytest.approx(np.log1p(1))
    assert f["f_max"] == pytest.approx(0.95) and f["t_sum"] == pytest.approx(np.log1p(0.6)) and f["s_sum"] == 0
    assert f["ln_n"] == pytest.approx(np.log(3)) and f["ln_sub"] == pytest.approx(np.log1p(1))
    assert f["hp_max"] == pytest.approx(1.5) and f["hp_min"] == pytest.approx(1.0) and f["hp_out"] == pytest.approx(0.5)   # 夹注半格不算格高
    n = len(cq.COL_FEATS)
    calib = {"feats": list(cq.COL_FEATS), "mu": [0.0] * n, "sd": [1.0] * n, "w": [1.0] + [0.0] * (n - 1), "b": -0.5}
    assert cq.col_wrong_p(calib, P, S) == pytest.approx(1 / (1 + np.exp(-0.45)))
    assert cq.col_wrong_p(calib, P[:0], S[:0]) == 0.0
    assert cq.load_calib("cellq_no_such_v0", "keben") is None and cq.load_calib("cellq_v1", "") is None


@pytest.mark.needs_r2   # 要 R2 钉死的 models/cellq_v1/col_keben.json
def test_repo_calib_matches_code():
    """仓里带的系数表（R2 钉死件，conftest 开跑前取回）特征表与代码一版；分数类特征系数非负，所以高分格越多切错概率越高。"""
    c = cq.load_calib("cellq_v1", "keben")
    assert c is not None, "缺 models/cellq_v1/col_keben.json"
    S = np.tile(np.array([[1.0, 1, 0, 0, 0, 1]], np.float32), (20, 1))

    def p(k, v):
        P = np.zeros((20, 4), np.float32)
        P[:k, 0] = v
        P[:k, 2] = v
        return cq.col_wrong_p(c, P, S)

    assert p(0, 0) < 0.02 and p(1, 0.9) < p(4, 0.9) < p(8, 0.9) < p(16, 0.9) and p(16, 0.9) > 0.9
    assert all(w >= 0 for f, w in zip(c["feats"], c["w"]) if f not in ("ln_n", "ln_sub", "hp_min"))


@pytest.mark.needs_r2   # 要 R2 钉死的 models/cellq_v1/model.pt（缺了失败）
@pytest.mark.skipif(importlib.util.find_spec("torch") is None, reason="要 torch")
def test_score_page_shape_and_range():
    cols = [{"boxes": BOXES, "subs": [False, False, False], "period": 120.0}, {"boxes": [], "subs": [], "period": None}]
    out = cq.score_page("cellq_v1", _page(), cols)
    assert [o.shape for o in out] == [(3, 4), (0, 4)]
    assert float(out[0].min()) >= 0 and float(out[0].max()) <= 1
    assert float(out[0][2].max()) == 0          # 高不到 6px 的框不进模型，记 0
    n = len(cq.COL_FEATS)
    calib = {"feats": list(cq.COL_FEATS), "mu": [0.0] * n, "sd": [1.0] * n, "w": [0.0] * n, "b": 0.0}
    out2, wrong = cq.score_page("cellq_v1", _page(), cols, calib=calib)
    assert np.allclose(out2[0], out[0]) and wrong == [0.5, 0.0]      # 没有字的列记 0


def test_manual_cells_are_not_scored(monkeypatch):
    """人钉的格（整列人定框，或单格带 manual 旗）不进模型：框是人定的、不收缩，模型对它普遍给高分，那不是切错。"""
    from open_guji_cv.gates import cut_gate
    cells = SimpleNamespace(columns=[
        SimpleNamespace(col=1, period=120.0, flags=["roster", "manual_cells"], cells=[]),
        SimpleNamespace(col=2, period=120.0, flags=[], cells=[SimpleNamespace(slot=2, sub=None, flags=["manual"]),
                                                              SimpleNamespace(slot=3, sub="a", flags=[])]),
    ])
    assert cut_gate.manual_cell_keys(cells) == {(1, None, None), (2, 2, None)}
    assert cut_gate.manual_cell_keys(None) == set()
    # page_inputs：skip 的格不出样本，但仍是邻框
    g = _page()
    X, S, idx = cq.page_inputs(g, [{"boxes": BOXES, "subs": [False] * len(BOXES), "period": 120.0,
                                    "skip": [True] + [False] * (len(BOXES) - 1)}])
    X0, _S0, idx0 = cq.page_inputs(g, [{"boxes": BOXES, "subs": [False] * len(BOXES), "period": 120.0}])
    assert (0, 0) in idx0 and idx == [k for k in idx0 if k != (0, 0)]
    keep = [n for n, k in enumerate(idx0) if k != (0, 0)]
    assert np.array_equal(X0[keep], X)                                   # 别的格的输入不因 skip 而变
    # quality_flags：整列人钉 → 传给模型的 skip 全真
    seen = {}

    def fake_score(net, gray, cols, calib=None):
        seen["skip"] = [c["skip"] for c in cols]
        return [np.zeros((len(c["boxes"]), 4), np.float32) for c in cols]
    W = g.shape[1]
    chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i}",
                             bbox_page=[W - b[2], b[1], W - b[0], b[3]]) for i, b in enumerate(BOXES)]
    ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars),
                                                                               SimpleNamespace(col=2, chars=chars)]),
                          raw_page=lambda page: g)
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True), RowSegmentGateColumn(col=2, admitted=True)])
    monkeypatch.setattr(cut_gate.cellq, "score_page", fake_score)
    cut_gate.quality_flags(ctx, 1, man, cells, cut_gate.CutGateParams(cell_quality="cellq_v1"))
    assert seen["skip"][0] == [True] * len(BOXES)
    assert seen["skip"][1] == [False, True] + [False] * (len(BOXES) - 2)
    assert [(r.slot, r.sub) for r in man.columns[0].quality_skipped] == [(i + 1, None) for i in range(len(BOXES))]
    assert [(r.slot, r.sub) for r in man.columns[1].quality_skipped] == [(2, None)]


def test_page_inputs_masks_only_change_masked_cell():
    """带折线的格：缝另一侧的像素先抹成纸色再取图；只动本格自己的输入，别的格、调用方的原图都不变。"""
    g = _page()
    g0 = g.copy()
    cols = [{"boxes": BOXES, "subs": [False] * len(BOXES), "period": 120.0}]
    X0, S0, idx0 = cq.page_inputs(g, cols)
    b = BOXES[1]
    m = np.zeros((b[3] - b[1], b[2] - b[0]), bool)
    m[: (b[3] - b[1]) // 2] = True                                      # 上半格划给上一格
    masks = [None] * len(BOXES)
    masks[1] = m
    X, S, idx = cq.page_inputs(g, [dict(cols[0], masks=masks)])
    assert np.array_equal(g, g0) and idx == idx0
    k = idx.index((0, 1))
    assert not np.array_equal(X[k, 0], X0[k, 0])                        # 本格的图变了（上半格的墨没了）
    rest = [n for n in range(len(idx)) if n != k]
    assert np.array_equal(X[rest], X0[rest]) and np.array_equal(S[rest], S0[rest])
    masks[1] = np.zeros((3, 3), bool)                                   # 形状对不上的掩码不用
    assert np.array_equal(cq.page_inputs(g, [dict(cols[0], masks=masks)])[0], X0)


def test_quality_keep_lowers_record_floor_and_model_tag(monkeypatch):
    """quality_keep 已退役收成常量 QUALITY_KEEP_DEFAULT=0.05（CV2 批 6B）；调低只多记低分格，quality_sum 与旗不变。"""
    from open_guji_cv.gates import cut_gate
    sc = [[0.95, 0.0, 0.9, 0.0], [0.1, 0.35, 0.0, 0.0], [0.0, 0.08, 0.0, 0.0]]
    monkeypatch.setattr(cut_gate, "QUALITY_KEEP_DEFAULT", 0.3)
    base = _fake_gate(monkeypatch, sc)
    monkeypatch.setattr(cut_gate, "QUALITY_KEEP_DEFAULT", 0.05)
    low = _fake_gate(monkeypatch, sc)
    assert [q.slot for q in base.cells_quality] == [1, 2] and [q.slot for q in low.cells_quality] == [1, 2, 3]
    assert low.quality_sum == base.quality_sum and low.flags == base.flags
    assert base.quality_model and base.quality_model.startswith("cellq_v1")
    assert not base.quality_skipped
    p = cut_gate.CutGateParams(cell_quality="cellq_v1")
    assert "quality_keep" not in cut_gate.CutGateParams.model_fields
    assert "quality_keep" not in p.model_dump(mode="json")
    assert low.quality_keep == 0.05 and base.quality_keep == 0.3      # 每列 manifest 记打分时的 keep


def test_quality_model_and_skipped_dump_omitted_when_empty():
    from open_guji_cv.products.kinds.row_segment_gate import CellRef, RowSegmentGateColumn
    c = RowSegmentGateColumn(col=3, admitted=True)
    assert "quality_model" not in c.model_dump(mode="json") and "quality_skipped" not in c.model_dump(mode="json")
    c.quality_model = "cellq_v2:ab12cd34"
    c.quality_skipped = [CellRef(slot=4, sub="a")]
    d = RowSegmentGateColumn.model_validate(c.model_dump(mode="json"))
    assert d.quality_model == "cellq_v2:ab12cd34" and d.quality_skipped[0].slot == 4


def _alt_gate(monkeypatch, main_scores, alt_scores, **params):
    """主切法一列＋备选一列（alt_id a1），备选框与主切法同号不同框；返回 man。"""
    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    g = _page()
    W = g.shape[1]
    mk = lambda tag: [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i + 1}",
                                      bbox_page=[W - b[2], b[1], W - b[0], b[3]]) for i, b in enumerate(BOXES)]
    chars = SimpleNamespace(columns=[SimpleNamespace(col=1, chars=mk("m"))],
                            alt_columns=[SimpleNamespace(col=1, alt_id="a1", chars=mk("a"))])
    ctx = SimpleNamespace(product=lambda kind, page: chars, raw_page=lambda page: g)
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)], alt_quality=[])
    cells = SimpleNamespace(columns=[SimpleNamespace(col=1, period=120.0)],
                            alt_of=lambda col, alt_id=None: SimpleNamespace(col=col, period=118.0, cells=[]))
    seq = [[np.asarray(main_scores, np.float32)], [np.asarray(alt_scores, np.float32)]]
    monkeypatch.setattr(cut_gate.cellq, "load_calib", lambda net, calib: None)
    monkeypatch.setattr(cut_gate.cellq, "score_page", lambda net, gray, cols, calib=None: seq.pop(0))
    cut_gate.quality_flags(ctx, 1, man, cells, cut_gate.CutGateParams(cell_quality="cellq_v1", **params))
    return man


def test_quality_hold_alt_scores_alt_boxes_and_records_holds(monkeypatch):
    """备选列另量：主切法框上第 1 格高分、备选框上第 2 格（trunc）高分、第 3 格只有 split 高（不拦）；quality_hold_alt 已收成常量 QUALITY_HOLD_ALT=True。"""
    from open_guji_cv.gates import cut_gate
    main = [[0.95, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
    alt = [[0, 0, 0, 0], [0, 0.97, 0, 0], [0, 0, 0, 0.99]]
    man = _alt_gate(monkeypatch, main, alt)
    assert [(a.col, a.alt_id, [q.slot for q in a.cells_quality], [f.hold for f in a.cells_foreign]) for a in man.alt_quality] \
        == [(1, "a1", [2], [True])]
    assert [q.slot for q in man.columns[0].cells_quality] == [1]                        # 主切法记录不变
    monkeypatch.setattr(cut_gate, "QUALITY_HOLD_ALT", False)
    man = _alt_gate(monkeypatch, main, alt)
    assert man.alt_quality == []


def test_quality_hold_alt_params_and_manifest_dump():
    from open_guji_cv.gates.cut_gate import QUALITY_HOLD_ALT, CutGateParams
    from open_guji_cv.products.kinds.row_segment_gate import AltQualityCol, RowSegmentGateManifest
    assert QUALITY_HOLD_ALT is True and "quality_hold_alt" not in CutGateParams.model_fields
    assert "quality_hold_alt" not in CutGateParams(cell_quality="cellq_v1").model_dump(mode="json")
    assert "quality_hold_alt" not in CutGateParams(cell_quality="").model_dump(mode="json")
    m = RowSegmentGateManifest(page=1, admitted=True)
    assert "alt_quality" not in m.model_dump(mode="json")
    m.alt_quality = [AltQualityCol(col=2, alt_id="a1")]
    assert RowSegmentGateManifest.model_validate(m.model_dump(mode="json")).alt_quality[0].col == 2


def test_foreign_holds_read_alt_records_for_alt_cols():
    """备选那一遍（ctx.alt_cols 钉住的列）读 alt_quality 里按 (列, alt_id) 对上的拦截；主切法的列照旧读主记录。"""
    from open_guji_cv.products.kinds.row_segment_gate import (AltQualityCol, CellForeign, CellQuality,
                                                              RowSegmentGateColumn, RowSegmentGateManifest)
    from open_guji_cv.steps.seed_admit_cell_state import foreign_holds, quality_hold_heads
    mk = lambda cid, **kw: dict(slot=1, char_id=cid, nb=0.0, out=0.0, hl_rows=0, hold=True, **kw)
    col1 = RowSegmentGateColumn(col=1, admitted=True, cells_foreign=[CellForeign(**mk("v:1:1:9"))])
    col2 = RowSegmentGateColumn(col=2, admitted=True, cells_foreign=[CellForeign(**mk("v:1:2:9"))])
    alt = [AltQualityCol(col=2, alt_id="a1", cells_foreign=[CellForeign(**mk("v:1:2:5"))],
                         cells_quality=[CellQuality(slot=1, char_id="v:1:2:5", foreign=0.1, trunc=0.95, merge=0.0, split=0.0, hold=True)]),
           AltQualityCol(col=2, alt_id="a2", cells_foreign=[CellForeign(**mk("v:1:2:6"))])]
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[col1, col2], alt_quality=alt)
    mkctx = lambda cols, aid=None: SimpleNamespace(has_product=lambda k, p: True, product=lambda k, p: man,
                                                    alt_cols=lambda p: frozenset(cols), alt_id=lambda p: aid)
    assert set(foreign_holds(mkctx([]), 1)) == {"v:1:1:9", "v:1:2:9"}                    # 主遍：只读主记录
    assert set(foreign_holds(mkctx([2]), 1)) == {"v:1:1:9", "v:1:2:5"}                    # 备选遍：列 2 换读 a1 的备选记录
    assert set(foreign_holds(mkctx([2], {2: "a2"}), 1)) == {"v:1:1:9", "v:1:2:6"}        # 钉了 a2 就读 a2
    assert quality_hold_heads(mkctx([2]), 1) == {"v:1:2:5": "trunc"}


def test_alt_hold_defer_and_pass(monkeypatch):
    """选列遍（ALT_HOLD_DEFER）不读备选记录；选定后 alt_hold_pass 只降选中 (列, alt_id) 上被拦且已放行的格，人裁不动。"""
    from open_guji_cv.products.kinds.row_segment_gate import (AltQualityCol, CellForeign, CellQuality,
                                                              RowSegmentGateManifest)
    from open_guji_cv.steps.seed_admit_cell_state import ALT_HOLD_DEFER, _alt_quality_cols, alt_hold_pass
    cf = lambda cid: CellForeign(slot=1, char_id=cid, nb=0.0, out=0.0, hl_rows=0, hold=True)
    cq = lambda cid: CellQuality(slot=1, char_id=cid, foreign=0.9, trunc=0.0, merge=0.0, split=0.0, hold=True)
    man = RowSegmentGateManifest(page=1, admitted=True, alt_quality=[
        AltQualityCol(col=2, alt_id="a1", cells_foreign=[cf("v:1:2:5")], cells_quality=[cq("v:1:2:5")]),
        AltQualityCol(col=3, alt_id="a1", cells_foreign=[cf("v:1:3:5")], cells_quality=[cq("v:1:3:5")])])
    ctx = SimpleNamespace(has_product=lambda k, p: True, product=lambda k, p: man, log=lambda s: None,
                          alt_cols=lambda p: frozenset({2}), alt_id=lambda p: None)
    assert len(_alt_quality_cols(ctx, 1, man, frozenset({2}))) == 1
    tok = ALT_HOLD_DEFER.set(True)
    try:
        assert _alt_quality_cols(ctx, 1, man, frozenset({2})) == []
    finally:
        ALT_HOLD_DEFER.reset(tok)
    mk = lambda cid, **kw: SimpleNamespace(id=cid, admit=True, channel="match", provenance="match", char="之", doubts=[],
                                           evidence=None, **kw)
    recs = [mk("v:1:2:5"), mk("v:1:3:5"), mk("v:1:2:6")]
    recs[2].provenance = "human"
    res = SimpleNamespace(columns=[SimpleNamespace(col=2, chars=recs[:1] + recs[2:]), SimpleNamespace(col=3, chars=recs[1:2])])
    import open_guji_cv.steps.seed_admit_cell_state as m
    monkeypatch.setattr(m, "_demote", lambda rec, why: None)
    assert alt_hold_pass(ctx, 1, res, {2: "a1"}, True) == 1
    assert [r.admit for r in recs] == [False, True, True]            # 只降列 2 的被拦格；列 3 没选备选、人裁不动
    assert recs[0].evidence["seg_kind"] == "cut_quality:foreign"


def test_default_on_cellq_v2_scores_without_holding():
    """2026-12-09 缺省开 cellq_v2＋seam_mask＋quality_keep 0.05；没写 cell_quality 的书拦截档为 0（只打分不拦），写了的仍缺省 0.9。"""
    from open_guji_cv.gates.cut_gate import QUALITY_KEEP_DEFAULT, SEAM_MASK, CutGateParams
    p = CutGateParams.model_validate({})
    assert p.cell_quality == "cellq_v2" and SEAM_MASK is True and "seam_mask" not in CutGateParams.model_fields
    assert QUALITY_KEEP_DEFAULT == 0.05 and p.quality_hold_cell == 0.0
    assert CutGateParams.model_validate({"cell_quality": "cellq_v2"}).quality_hold_cell == 0.9
    assert CutGateParams.model_validate({"quality_hold_cell": 0.8}).quality_hold_cell == 0.8
    assert CutGateParams.model_validate({"cell_quality": ""}).cell_quality == ""


def test_score_only_degrades_to_unrated_without_model(monkeypatch):
    """只打分不拦（缺省开）的配置：没 torch／权重时记未评（不落 quality_model、不拦、不抛）；会拦的配置照旧抛错。"""
    import pytest
    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    monkeypatch.setattr(cut_gate.cellq, "unusable", lambda name: "没装 torch")
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
    cut_gate.quality_flags(None, 1, man, None, cut_gate.CutGateParams.model_validate({}))      # ctx=None：降级须在读任何产物前返回
    c = man.columns[0]
    assert c.quality_model is None and not c.cells_quality and c.quality_keep is None
    with pytest.raises(Exception):
        cut_gate.quality_flags(None, 1, man, None, cut_gate.CutGateParams.model_validate({"cell_quality": "cellq_v2"}))


def test_quality_hold_ring_min_needs_connected_ring_ink(monkeypatch):
    """quality_hold_ring_min：质量分拦下的格，框外一圈没有与框内笔画连通的墨就不拦（邻字／栏线只是挨着）；笔画穿出框边的仍拦。缺省 0 不动、不进 dump。"""
    import sys
    g = _page()
    g[110:140, 162:165] = 0          # 字 1 右边隔一道白缝的墨（不连通）；ring=2px 看得到 161 列，缝在 160 列
    g[240:252, 160:175] = 0          # 字 2 的横笔穿出框右边（连通）
    monkeypatch.setattr(sys.modules[__name__], "_page", lambda: g)
    sc = [[0.95, 0, 0, 0], [0.95, 0, 0, 0], [0, 0, 0, 0]]
    rc = _fake_gate(monkeypatch, sc)
    assert [f.slot for f in rc.cells_foreign if f.hold] == [1, 2]                       # 缺省：两格都拦
    rc = _fake_gate(monkeypatch, sc, quality_hold_ring_min=0.5)
    assert [f.slot for f in rc.cells_foreign if f.hold] == [2]
    assert [(q.slot, q.hold) for q in rc.cells_quality] == [(1, False), (2, True)]      # 分照记，hold 只留连通的
    from open_guji_cv.gates.cut_gate import CutGateParams
    assert "quality_hold_ring_min" not in CutGateParams(cell_quality="cellq_v1").model_dump()
    assert CutGateParams(cell_quality="cellq_v1", quality_hold_ring_min=0.5).model_dump()["quality_hold_ring_min"] == 0.5


def test_seal_no_hold_skips_seal_region_cells(monkeypatch):
    """seal_no_hold（缺省关）：带 seal_region 旗的格不记质量拦截（分照记，hold false），别的格照拦；关时不进 dump。2026-12-16 后汉书题名页印泥碎墨。"""
    sc = [[0.95, 0, 0, 0], [0.95, 0, 0, 0], [0, 0, 0, 0]]
    rc = _fake_gate(monkeypatch, sc, seal=(1,))
    assert [f.slot for f in rc.cells_foreign if f.hold] == [1, 2]                       # 缺省：印区格也拦
    rc = _fake_gate(monkeypatch, sc, seal=(1,), seal_no_hold=True)
    assert [f.slot for f in rc.cells_foreign if f.hold] == [2]
    assert [(q.slot, q.hold) for q in rc.cells_quality] == [(1, False), (2, True)]
    from open_guji_cv.gates.cut_gate import CutGateParams
    assert "seal_no_hold" not in CutGateParams(cell_quality="cellq_v1").model_dump()
    assert CutGateParams(cell_quality="cellq_v1", seal_no_hold=True).model_dump()["seal_no_hold"] is True


def test_clean_page_cv2_matches_ndimage_reference():
    """2026-12-15 提速：clean_page 改 cv2 连通域＋十字膨胀，必须与原 ndimage 写法逐像素相同。"""
    import cv2
    from scipy import ndimage
    from open_guji_cv.gates.cell_quality import SPECK_AREA, clean_page

    def ref(gray, thr, paper, min_area=SPECK_AREA):
        b = gray < thr
        lab, n = ndimage.label(b, np.ones((3, 3), bool))
        if n == 0:
            return gray
        areas = np.bincount(lab.ravel(), minlength=n + 1)
        small = areas < min_area
        small[0] = False
        m = small[lab]
        if not m.any():
            return gray
        m = ndimage.binary_dilation(m, iterations=1) & ~(b & ~m)
        out = gray.copy()
        out[m] = int(paper)
        return out

    rng = np.random.default_rng(3)
    for H, W in ((300, 200), (257, 391)):
        g = np.full((H, W), 230, np.uint8)
        for _ in range(400):
            y, x = int(rng.integers(0, H - 1)), int(rng.integers(0, W - 1))
            g[y:y + int(rng.integers(1, 25)), x:x + int(rng.integers(1, 25))] = int(rng.integers(0, 140))
        g = cv2.GaussianBlur(g, (3, 3), 0)
        g[rng.random((H, W)) < 0.004] = 15
        g[0, :5] = 10                      # 贴边小墨点：膨胀界外当 0
        for thr in (100, 128, 160):
            assert np.array_equal(clean_page(g, thr, 230.0), ref(g, thr, 230.0))
    blank = np.full((50, 50), 240, np.uint8)
    assert clean_page(blank, 128, 240.0) is blank


# ── 文渊阁列级判官 COL_FEATS_W（CV2 2026-12-22） ─────────────────────────────

def test_col_feats_w_values():
    P = np.array([[0.95, 0.1, 0.9, 0.2], [0.1, 0.6, 0, 0.7], [0, 0, 0, 0]], np.float32)
    f = dict(zip(cq.COL_FEATS_W, cq.col_feats_w(P, np.zeros((3, 6), np.float32), np.array([0.9, 0.2, 0.7]), np.array([0.01, 0.08, 0.03]))))
    assert f["top1"] == pytest.approx(0.95) and f["t_max"] == pytest.approx(0.6) and f["s_max"] == pytest.approx(0.7)
    assert f["bn_min"] == pytest.approx(0.2) and f["bn_low5"] == pytest.approx(1 / 3) and f["ink_mean"] == pytest.approx(0.04)
    g = dict(zip(cq.COL_FEATS_W, cq.col_feats_w(P, np.zeros((3, 6), np.float32), np.zeros(0), np.zeros(0))))
    assert g["bn_min"] == 1.0 and g["bn_low5"] == 0.0 and g["ink_mean"] == 0.0          # 没有字间线：记「线都好」


def test_w_calib_is_recognized_and_col_wrong_p_refuses_it():
    n = len(cq.COL_FEATS_W)
    calib = {"feats": list(cq.COL_FEATS_W), "mu": [0.0] * n, "sd": [1.0] * n, "w": [1.0] * n, "b": 0.0}
    assert cq.is_w_calib(calib) and not cq.is_w_calib(None)
    assert not cq.is_w_calib({"feats": list(cq.COL_FEATS)})
    with pytest.raises(RuntimeError, match="score_cols_w"):
        cq.col_wrong_p(calib, np.zeros((1, 4), np.float32), np.zeros((1, 6), np.float32))


@pytest.mark.needs_r2   # 要 R2 钉死的 models/cellq_v2/col_wenyuange.json
def test_repo_col_wenyuange_matches_code():
    c = cq.load_calib("cellq_v2", "wenyuange")
    assert c is not None, "缺 models/cellq_v2/col_wenyuange.json"
    assert cq.is_w_calib(c) and c["quad_boxes"] is True
    assert len(c["mu"]) == len(c["sd"]) == len(c["w"]) == len(cq.COL_FEATS_W)
    w = dict(zip(c["feats"], c["w"]))
    assert w["top1"] > 0 and w["t_max"] > 0 and w["s_max"] > 0 and w["bn_min"] < 0      # 分越高、字间线判官分越低，越像切错
    assert cq.calib_sha("cellq_v2", "wenyuange")                                          # 登记进模型表


def test_w_line_inputs_without_net_for_single_cell_or_sub_lines():
    g = _page()
    bn, ink = cq.w_line_inputs(g, [BOXES[0]], [False], 120.0, "boundary_net_no_such")
    assert len(bn) == 0 and len(ink) == 0                                                  # 一格没有字间线
    bn, ink = cq.w_line_inputs(g, BOXES[:2], [False, True], 120.0, "boundary_net_no_such")
    assert len(bn) == 0                                                                    # 夹注参与的线不算（也就不会去取判官）


@pytest.mark.needs_r2   # 要 R2 钉死的 cellq_v2 权重、字间线判官权重和 col_wenyuange.json
@pytest.mark.skipif(importlib.util.find_spec("torch") is None, reason="要 torch")
def test_score_cols_w_runs_and_skips_empty_columns():
    calib = cq.load_calib("cellq_v2", "wenyuange")
    cols = [{"boxes": BOXES, "subs": [False, False, False], "period": 120.0}, {"boxes": [], "subs": [], "period": None},
            {"boxes": BOXES[:2], "subs": [False, False], "period": 120.0, "skip": [True, True]}]
    out = cq.score_cols_w("cellq_v2", _page(), cols, calib)
    assert out[1] is None and out[2] is None and 0.0 <= out[0] <= 1.0                     # 空列、整列人钉列不出分
