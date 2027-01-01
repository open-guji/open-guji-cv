"""read 大步两个 bench 的跑与打分：read-final（未定格汇总走产线 `merge_cell`，r5 打桩）、read-3d-traits
（冻结字块图跑 `cell_traits.score_cell`）（清理 B4b，2026-12-04）。测试集全自造，只验接线与计数口径。"""
from __future__ import annotations

import json

import numpy as np
import pytest

from open_guji_cv.eval import cands_bench as CB
from open_guji_cv.eval.bench import BenchCtx
from open_guji_cv.eval.benches import read as RB
from open_guji_cv.utils.image_io import imwrite
from test_cands_bench_fake import FakeImage


def _jsonl(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _item(id_, layer, gold, status="char", **kw):
    return {"id": id_, "book": RB.SIKU, "layer": layer, "expected": {"status": status, "char": gold},
            "stratum": kw.pop("stratum", {}), "crop": {"path": f"crops/{id_}.png", "kind": "norm64"},
            "input": kw.pop("input", {}), **kw}


# ───────────────────────── read-final ─────────────────────────

def test_final_run_and_score(tmp_path, monkeypatch):
    monkeypatch.setattr(CB, "Image", FakeImage)
    shard = tmp_path / "ds" / RB.FINAL_GOLD
    _jsonl(shard / "items.jsonl", [
        _item("a1", "A", "字"),
        _item("b1", "B", "夫", input={"card": {"lib_top": [{"c": "天", "s": 0.8}, {"c": "夫", "s": 0.7}]}},
              stratum={"gold_eq_ref": False}),
        _item("n1", "B", None, status="seg"),
        _item("t1", "A", "字", stratum={"train_overlap": True}),
        {**_item("o1", "A", "字"), "book": RB.SHIJI}])
    ctx = BenchCtx(RB.SIKU, ["01"], tmp_path / "work", {"gold": str(shard)})
    ctx.work.mkdir(parents=True)
    pred = RB.final_run(ctx)
    d = json.loads(pred.read_text(encoding="utf-8"))
    assert [x["id"] for x in d["u"]] == ["a1", "b1"] and d["e"] is None and "glyph-near" in d["e_skip"]
    b1 = d["u"][1]
    assert b1["rank_a"] == 2 and b1["rank"] is not None and b1["rank_c"] == 2 and d["u"][0]["rank_a"] is None
    meta = json.loads((ctx.work / "final-u-meta.json").read_text(encoding="utf-8"))
    assert meta["nonchar"] == {"B:seg": 1, "-:剔训练重叠": 1} and meta["emb"] == "emb-test"
    r = RB.final_score(ctx, pred)
    assert r.metrics["未定格 n"] == 1 and r.metrics["难格 n"] == 1 and r.metrics["未定格 只3a 前5"] == 100.0
    assert r.metrics["ECE 跳过"] and {x["id"] for x in r.items} == {"U:a1", "U:b1"}
    from open_guji_cv.eval import bench as BB
    assert BB.unused_params(BB.get("read-final"), {"x": 1})                        # 不认的键：框架层一开跑就 failed
    assert BB.unused_params(BB.get("read-final"), {"glyph_candidate": {"font_rerank": "max"}})   # rank_cell 不读它
    assert not BB.unused_params(BB.get("read-final"), {"glyph_candidate": {"topk": 5}})
    empty = BenchCtx(RB.QTW, ["01"], ctx.work, {"gold": str(shard)})
    with pytest.raises(LookupError):
        RB.final_run(empty)


def test_final_score_with_calibration_rows(tmp_path):
    pred = tmp_path / "final.json"
    e = [{"id": "x1", "p": 0.9, "p_in_scope": True, "ok_p": True, "tmp": [{"p": 0.8, "ok": True, "in_scope": True}],
          "multi_p": False, "rank": 1},
         {"id": "x2", "p": 0.6, "p_in_scope": False, "ok_p": False, "tmp": [], "multi_p": True, "rank": 2},
         {"id": "x3", "p": None, "tmp": [], "multi_p": False, "rank": None}]
    pred.write_text(json.dumps({"u": [], "e": e, "e_skip": None}), encoding="utf-8")
    r = RB.final_score(BenchCtx(RB.SIKU, ["01"], tmp_path, {}), pred)
    m = r.metrics
    assert m["p 覆盖格"] == 2 and m["p 首位对率"] == 50.0 and m["多组都出p 格"] == 1 and m["触发格 首位对率"] == 33.33
    assert m["ECE"] is not None and m["ECE(组内)"] == pytest.approx(0.1) and m["p_tmp 覆盖格"] == 1
    assert RB._ece([], []) is None and [x["id"] for x in r.items] == ["E:x1", "E:x2", "E:x3"]


# ───────────────────────── read-3d-traits ─────────────────────────

def _patch(kind):
    g = np.full((60, 50), 255, np.uint8)
    g[15:45, 12:38:4] = 0                                  # 字身
    if kind == "frame":
        g[0:5, :] = 0                                      # 顶端一道版框
    if kind == "blank":
        g[:, :] = 255
    return g


def test_traits_run_and_score(tmp_path):
    ds = tmp_path / "ds"
    fec = ds / RB.TRAITS_FEC
    rows = []
    for i, lab in enumerate(("clean", "frame", "cut", "skip")):
        f = f"img/{i}.png"
        (fec / "img").mkdir(parents=True, exist_ok=True)
        imwrite(str(fec / f), _patch("frame" if lab == "frame" else "char"))
        rows.append({"id": f"c{i}", "anchor": {"end": "top" if i % 2 else "bottom"},
                     "expected": {"crops": {"v1": {"label": lab, "file": f}, "v2": {"label": "skip", "file": "img/0.png"}}},
                     "input": {"ratio_v1": 1.2 if lab == "cut" else None}})
    _jsonl(fec / "items.jsonl", rows)
    cc = ds / RB.FINAL_GOLD
    (ds / "crops").mkdir(parents=True)
    for k, st in (("k1", "char"), ("k2", "seg"), ("k3", "figure"), ("k4", "weird")):
        imwrite(str(ds / "crops" / f"{k}.png"), _patch("blank" if st == "figure" else "char"))
    _jsonl(cc / "items.jsonl", [_item(k, "B", "字", status=st) for k, st in
                                (("k1", "char"), ("k2", "seg"), ("k3", "figure"), ("k4", "weird"))]
           + [_item("k5", "A", "字")])
    tg = ds / RB.TRAITS_GOLD
    for key in ("border", "residue"):
        (tg / key / "img").mkdir(parents=True)
        imwrite(str(tg / key / "img" / "g1.png"), _patch("frame"))
        imwrite(str(tg / key / "img" / "g2.png"), _patch("char"))
        _jsonl(tg / key / "items.jsonl", [
            {"book": RB.SIKU, "cell": "g1", "label": True, "crop": {"path": "img/g1.png"}, "seen_as": "stain"},
            {"book": RB.SIKU, "cell": "g2", "label": False, "crop": {"path": "img/g2.png"}},
            {"book": RB.SIKU, "cell": "g3", "label": None, "crop": {"path": "img/g3.png"}},
            {"book": RB.SHIJI, "cell": "g4", "label": True, "crop": {"path": "img/g1.png"}}])
    ctx = BenchCtx(RB.SIKU, ["01"], tmp_path / "work", {"gold": str(fec), "dataset": str(ds)})
    ctx.work.mkdir()
    pred = RB.traits_run(ctx)
    got = json.loads(pred.read_text(encoding="utf-8"))
    sets = [x["set"] for x in got]
    assert sets.count("fec") == 3 and sets.count("card") == 3 and sets.count("gold") == 4
    assert [x["ref"] is not None for x in got if x["set"] == "fec"] == [False, False, True]
    r = RB.traits_score(ctx, pred)
    m = r.metrics
    assert m["列端 n"] == 3 and m["卡·字 n"] == 1 and m["卡·cut 正例 n"] == 1 and m["卡·blank 正例 n"] == 1
    assert m["金标·border n"] == 2 and m["金标·residue n"] == 2 and "金标·residue 亮格中污点" in m
    assert len(r.items) == 8          # 卡层 cut、blank 正例只计数，不进逐条对错（小图量不出）
    with pytest.raises(ValueError, match="不认的参数"):
        RB.traits_run(BenchCtx(RB.SIKU, ["01"], ctx.work, ctx.res, params={"bogus": 1}))
    rt = BenchCtx(RB.SIKU, ["01"], ctx.work, ctx.res, params={"cell_traits": {"residue_touch": True}})
    assert RB._traits_params(rt) == {"residue_touch": True}
    with pytest.raises(LookupError):
        RB.traits_run(BenchCtx(RB.QTW, ["01"], ctx.work, {"gold": str(fec), "dataset": str(tmp_path / "none")}))
