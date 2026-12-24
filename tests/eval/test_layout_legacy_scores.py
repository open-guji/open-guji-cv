"""第一步老评测器接原生的四个 bench（`eval/benches/layout_legacy.py`）：page-type（殿本现跑分类器／他书读闸产物）、
bottom-border、unsupported-layout、page-geometry 的打分走一遍（清理 B4b，2026-12-04）。

用 conftest 的 `ws`（keben 三张冻结真页）。金标自造：页型照实写 body；下版框、版面几何的金标从同一页现跑的
border_detect 产物换算（只验打分接线与口径分支，不验算法好坏——那是评测的事）。
"""
from __future__ import annotations

import json

import pytest

from open_guji_cv.eval.bench import BenchCtx
from open_guji_cv.eval.benches import layout_legacy as LL
from helpers import run_keben_from_raw


@pytest.fixture
def prod(ws, keben_book, fixture_page, monkeypatch):
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="cell_shrink")
    return ws / "products"


def _ctx(tmp_path, ws, gold, book=LL.BOOK, **res):
    return BenchCtx(book, ["keben"], tmp_path / "work", {"gold": str(gold), "ws": str(ws), **res})


def _pt_gold(tmp_path):
    g = tmp_path / "page-type" / "expected.json"
    g.parent.mkdir(parents=True)
    g.write_text(json.dumps([{"book": "keben", "page": "1", "page_type": "body"},
                             {"book": "keben", "page": "9", "page_type": "cover"},
                             {"book": "other", "page": "1", "page_type": "body"}]), encoding="utf-8")
    return g


def test_pagetype_dianben_path_runs_classifier(ws, tmp_path):
    g = _pt_gold(tmp_path)
    assert LL.plan_pt(g, LL.BOOK, ["keben"]) == {"keben": [1, 9]}
    r = LL.score_pagetype(_ctx(tmp_path, ws, g), tmp_path)
    assert r.status == "ok" and r.metrics["pages_no_image"] == 1 and r.metrics["lost_pages"] == 0
    assert [x["id"] for x in r.items] == ["keben/1", "keben/9"] and r.items[0]["ok"]
    empty = BenchCtx(LL.BOOK, ["nope"], tmp_path / "w2", {"gold": str(g), "ws": str(ws)})
    assert LL.score_pagetype(empty, tmp_path).status == "no_gold"


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_pagetype_other_book_reads_gate_products(ws, prod, tmp_path):
    g = tmp_path / "items.jsonl"
    rows = [{"anchor": {"book": "sjkeben", "page": 1}, "expected": {"page_type": "body"}},
            {"anchor": {"book": "sjkeben", "page": 2}, "expected": {"page_type": "body"}},             # 没闸产物
            {"anchor": {"book": "sjkeben", "page": 3, "sha256": "0" * 64}, "expected": {"page_type": "body"}},
            {"anchor": {"book": "qtw01", "page": 1}, "expected": {"page_type": "body"}},              # 别的书
            {"anchor": {"book": "sjkeben", "page": 4}, "expected": {"page_type": "body"}, "status": "retired"}]
    g.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert LL.plan_pt(g, "988g3f0wsu", ["keben"]) == {"keben": [1, 2, 3]}
    ctx = _ctx(tmp_path, ws, g, book="988g3f0wsu")
    r = LL.score_pagetype(ctx, ws)                                     # 不是殿本：转读闸产物
    m = r.metrics
    assert r.status == "ok" and m["pages_no_image"] == 1 and m["pages_sha_mismatch"] == 1 and m["lost_pages"] == 0
    assert {x["id"] for x in r.items} == {"keben/1", "keben/2"}
    assert LL.score_pagetype_prod(ctx, tmp_path / "nothing").status == "failed"


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_bottom_border(ws, prod, tmp_path):
    from open_guji_cv.products.kinds.borders import Borders
    b = Borders.model_validate(json.loads((prod / "keben" / "border_detect" / "p0001.json").read_text())["borders"])
    res = b.to_result()
    W = int(b.width)
    yl, yr = res.bottom.y_at(W - 1), res.bottom.y_at(0)                  # 右上坐标：左端 x=W−1
    g = tmp_path / "frozen_current.jsonl"
    g.write_text("".join(json.dumps(x) + "\n" for x in [
        {"book": "keben", "page": 1, "y_left_abs": yl + 5, "y_right_abs": yr + 5},
        {"book": "keben", "page": 9, "y_left_abs": 10, "y_right_abs": 10}]), encoding="utf-8")
    assert LL.plan_bb(g, LL.BOOK, ["keben"]) == {"keben": [1, 9]} and LL.plan_bb(g, "x", None) == {}
    r = LL.score_bottom(_ctx(tmp_path, ws, g), tmp_path)
    m = r.metrics
    assert r.status == "ok" and m["pages"] == 1 and m["pages_no_image"] == 1 and m["tol"] == LL.ONESIDE_TOL
    assert set(m) >= {"oneside_ok_rate", "above_pages_30", "endpoint_err_mean_px", "worst_keys"}
    g.write_text(json.dumps({"book": "keben", "page": 1, "y_left_abs": 10 ** 6, "y_right_abs": 10}) + "\n", encoding="utf-8")
    r = LL.score_bottom(_ctx(tmp_path, ws, g), tmp_path)
    assert r.status == "failed" and "金标帧与现行原图不符" in r.reason


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_unsupported_layout(ws, prod, tmp_path):
    g = _pt_gold(tmp_path)
    r = LL.score_unsupported(_ctx(tmp_path, ws, g, products=str(prod)), tmp_path)
    m = r.metrics
    assert r.status == "ok" and m["body_misfire"] == 0 and m["pages"] == 1 and m["pages_no_product"] == 1
    assert m["by_type"]["body"] == {"未判": 1}
    r = LL.score_unsupported(_ctx(tmp_path, ws, g, products=str(tmp_path / "none")), tmp_path)
    assert r.status == "failed"


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_page_geometry(ws, prod, tmp_path):
    from open_guji_cv.clustering.page_geometry import BAND_FRACS, PageGeometry, RuleLine
    from open_guji_cv.products.kinds.borders import Borders
    b = Borders.model_validate(json.loads((prod / "keben" / "border_detect" / "p0001.json").read_text())["borders"])
    res = b.to_result()
    W, H = int(b.width), int(b.height)
    ys = [f * H for f in BAND_FRACS]
    rules = [RuleLine(*[(W - 1) - v.x_at(y) for y in ys]) for v in res.verticals]
    d = tmp_path / "geo"
    (d / "samples_current").mkdir(parents=True)
    ok = PageGeometry(book="keben", page="1", image_size={"width": W, "height": H}, band_ys=ys, rules=rules,
                      coordinate_frame="raw_page_px@top-left")
    ok.save(d / "samples_current" / "a.json")
    PageGeometry(**{**ok.__dict__, "coordinate_frame": "v1_frame"}).save(d / "samples_current" / "b.json")
    PageGeometry(**{**ok.__dict__, "page": "2"}).save(d / "samples_current" / "c.json")              # 没产物
    PageGeometry(**{**ok.__dict__, "image_size": {"width": 1, "height": 1}, "page": "1"}).save(d / "samples_current" / "d.json")
    assert LL.plan_geo(d, LL.BOOK, ["keben"]) == {"keben": [1, 2]} and LL.plan_geo(d, "x", None) == {}
    r = LL.score_geometry(_ctx(tmp_path, ws, d, products=str(prod)), tmp_path)
    assert r.status == "ok" and r.n == 1 and r.metrics["pages_skipped"] == 3
    assert "金标不在原图帧" in r.reason and "缺 column_windows" in r.reason
    assert r.metrics["clean_rate"] in (0.0, 1.0)
    assert LL.score_geometry(_ctx(tmp_path, ws, d, products=str(tmp_path / "none")), tmp_path).status == "failed"


def _fake_pt(monkeypatch, tmp_path, n_gold, n_have):
    """金标 n_gold 页（body），只有前 n_have 页有闸产物；不碰真图。"""
    from open_guji_cv.eval import layout_bench as lb
    rows = [{"book": "x", "page": i + 1, "page_type": "body", "label_origin": "human", "note": ""} for i in range(n_gold)]
    monkeypatch.setattr(LL, "_gold_pt_items", lambda *a, **k: rows)
    monkeypatch.setattr(LL, "_ws", lambda ctx: __import__("contextlib").nullcontext())
    monkeypatch.setattr("open_guji_cv.core.book.load_book", lambda b: object())
    monkeypatch.setattr(lb, "pred_doc", lambda root, book, page: {"page_type": "body", "policy": "standard"} if page <= n_have else None)
    return BenchCtx("x", ["1"], tmp_path / "w", {"gold": "g", "ws": "w"})


def _trusted(r):
    from open_guji_cv.eval.bench import trust_check
    class S:                                     # trust_check 只读这三项
        primary = "policy_accuracy"; primary_none_ok = False; max_missing = 0.05
    return trust_check(S, r)  # type: ignore[arg-type]


def test_pagetype_prod_missing_rate_uses_gold_rows(monkeypatch, tmp_path):
    """金标 32 页只量到 2 页：metrics 报 missing_rate＝30/32，可信门判 failed。"""
    r = LL.score_pagetype_prod(_fake_pt(monkeypatch, tmp_path, 32, 2), tmp_path)
    assert r.metrics["missing_rate"] == round(30 / 32, 4) and r.status == "ok"
    r = _trusted(r)
    assert r.status == "failed" and r.trust["ok"] is False


def test_pagetype_prod_missing_within_threshold_ok(monkeypatch, tmp_path):
    """金标 40 页缺 2 页（5.0%，恰在 max_missing 内）仍 ok。"""
    r = _trusted(LL.score_pagetype_prod(_fake_pt(monkeypatch, tmp_path, 40, 38), tmp_path))
    assert r.metrics["missing_rate"] == 0.05 and r.status == "ok" and r.trust["ok"] is True
