"""识字整册体检 bench（eval/benches/read_vol.py）的打分口径：自造产物包与沙箱产物，不跑管线、不碰真书数据。"""
from __future__ import annotations

import json

from open_guji_cv.eval import bench as B
from open_guji_cv.eval.benches import read_vol as V


def _w(p, key, body):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({key: body}, ensure_ascii=False), encoding="utf-8")


def _mrec(i, verdict, char=None, cands=()):
    return {"id": i, "slot": int(i.split(":")[-1]), "verdict": verdict, "char": char,
            "candidates": [list(x) for x in cands], "via": "consensus:3" if verdict == "same" and char == "乙" else None}


def _ctx(tmp_path, pack):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    return B.BenchCtx("bk", ["1"], work, {"products": str(pack)}, pages={"1": [3]}, env={"cv": "t"})


def test_registered():
    ids = {s.id: s for s in B.all_specs()}
    for k in ("read-3a-vol", "read-3d-vol"):
        s = ids[k]
        assert s.nogold and s.cost_of("x") == "heavy" and s.mode == "run" and s.gold == {}
    assert {s.id for s in B.expand(["@read-vol"])} == {"read-3a-vol", "read-3d-vol"}
    assert V._plan(None, "bk", ["42"]) == {"42": None}


def test_3a_score_ref_and_pack_agree(tmp_path):
    pack, pred = tmp_path / "pack", tmp_path / "pred"
    now = [_mrec("1:3:1:1", "same", "甲"), _mrec("1:3:1:2", "same", "乙"), _mrec("1:3:1:3", "unsure", None, [("丙", .99)]),
           _mrec("1:3:1:4", "diff")]
    old = [dict(now[0]), dict(now[1]), _mrec("1:3:1:3", "diff"), dict(now[3])]
    _w(pred / "ws/products/1/glyph_match/p0003.json", "glyph_match", {"columns": [{"col": 1, "chars": now}],
                                                                     "alt_columns": [{"col": 1, "chars": [_mrec("1:3:1:9", "same", "丁")]}]})
    _w(pack / "1/glyph_match/p0003.json", "glyph_match", {"columns": [{"col": 1, "chars": old}]})
    _w(pack / "1/align_ref/p0003.json", "align_ref", {"coord": [{"id": "1:3:1:1", "ref_char": "甲"}, {"id": "1:3:1:2", "ref_char": "戊"},
                                                                {"id": "1:3:1:3", "ref_char": "丙"}]})
    r = V.m3a_score(_ctx(tmp_path, pack), pred)
    m = r.metrics
    assert r.n == 4 and m["cells"] == 4                       # 备选列不计
    assert m["verdicts"] == {"same": 2, "unsure": 1, "diff": 1} and m["same 率"] == 50.0
    assert m["same·参校不符"] == 1 and m["same·参校不符率"] == 50.0
    assert m["首位·参校一致"] == round(100 * 2 / 3, 2)         # 甲对、乙≠戊、丙（unsure 首位）对
    assert m["与现役一致"] == 75.0 and m["via"] == {"consensus": 1}
    bad = {x["id"] for x in r.items if not x["ok"]}
    assert bad == {"1:3:1:2"}


def test_3d_score_lit_and_groups(tmp_path):
    pack, pred = tmp_path / "pack", tmp_path / "pred"
    cells = [{"id": f"1:3:1:{k}", "slot": k, "scores": s} for k, s in
             ((1, {"border": .8, "cut": .1}), (2, {"border": .1, "cut": .2}), (3, {"border": .1, "cut": .6}), (4, {"border": 0, "cut": 0}))]
    _w(pred / "ws/products/1/cell_traits/p0003.json", "cell_traits", {"page": 3, "columns": [{"col": 1, "chars": cells}]})
    _w(pack / "1/seed_admit/p0003.json", "seed_admit", {"columns": [{"chars": [
        {"id": "1:3:1:1", "admit": True}, {"id": "1:3:1:2", "admit": True}, {"id": "1:3:1:3", "admit": False}]}]})
    r = V.m3d_score(_ctx(tmp_path, pack), pred)
    m = r.metrics
    assert m["cells"] == 4 and m["亮格率"] == 50.0
    assert m["列端 n"] == 2 and m["列端 亮格率"] == 50.0       # 首格亮、末格不亮
    assert m["放行格 n"] == 2 and m["放行格 亮格率"] == 50.0 and m["未放行格 亮格率"] == 100.0
    assert m["border 每万格"] == 2500.0 and m["cut 放行格每万格"] == 0.0
    assert {x["id"] for x in r.items if not x["ok"]} == {"1:3:1:1", "1:3:1:3"}


def test_3d_run_forces_enabled(tmp_path, monkeypatch):
    got = {}
    monkeypatch.setattr(V, "_run_step", lambda ctx, step, need, params: got.update(step=step, need=need, params=params) or tmp_path)
    ctx = B.BenchCtx("bk", ["1"], tmp_path, {}, params={"cell_traits": {"residue_touch": True}})
    V.m3d_run(ctx)
    assert got == {"step": "cell_traits", "need": "glyph_match",
                   "params": {"cell_traits": {"residue_touch": True, "enabled": True}}}
    assert ctx.params == {"cell_traits": {"residue_touch": True}}       # 不改调用方的参数


def test_corpus_dev_marks_sandbox_yaml(tmp_path):
    vy = tmp_path / "42.yaml"
    vy.write_text("id: '42'\ncorpus: 11\n", encoding="utf-8")
    V._corpus_dev(vy)
    V._corpus_dev(vy)
    t = vy.read_text(encoding="utf-8")
    assert t.count("corpus_dev: true") == 1 and "corpus: 11" in t
