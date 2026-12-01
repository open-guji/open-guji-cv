"""收尾统一概率打分器 `fuse-score/1` 与影子键 `FinalRec.fuse`（2026-12-01，Q8）。全部自造数据，只测算术与格式。"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from open_guji_cv.clustering.fuse_score import FuseTable, cand_features, load_table, score
from open_guji_cv.steps.glyph_analyzer import GlyphAnalyzerParams, merge_cell

from helpers import page_match

TABLE = {"format": "fuse-score/1", "version": "t-1", "k": 10, "topn": 5,
         "w": {"sim": 1.0, "lead": 1.0, "top": 1.0, "a": 1.0, "nn": 2.0},
         "w_other": {"bias": 0.5, "nn": -1.0}}
CANDS = [("官", 0.99), ("宫", 0.95), ("言", 0.90)]
AGREE = {"k": 10, "model": "abc", "cands": {"官": {"a": 1.0, "nn": 0.95, "n": 20, "cnn": 0.99, "cov": 0.98},
                                              "宫": {"a": 0.0, "nn": 0.80, "n": 5}}}


def _rec(**kw):
    return page_match(recs=[{"slot": 1, "verdict": "unsure", **kw}]).columns[0].chars[0]


def test_score_sums_to_one_and_ranks_top():
    r = score(CANDS, AGREE, FuseTable(TABLE))
    assert r["src"] == "fuse:1@t-1"
    assert list(r["p"]) == ["官", "宫", "言"]
    assert r["p"]["官"] > r["p"]["宫"] > 0 and 0 <= r["p_other"] < 1
    assert abs(sum(r["p"].values()) + r["p_other"] - 1.0) < 1e-5


def test_score_needs_matching_agree():
    t = FuseTable(TABLE)
    assert score(CANDS, None, t) is None
    assert score([], AGREE, t) is None
    assert score(CANDS, {**AGREE, "k": 15}, t) is None                       # k 对不上不出
    assert score(CANDS, AGREE, FuseTable({**TABLE, "agree_model": "zzz"})) is None
    assert score(CANDS, AGREE, FuseTable({**TABLE, "agree_model": "abc"})) is not None


def test_nn_only_counts_when_agree_positive():
    rows, other = cand_features(CANDS[:2], AGREE["cands"])
    assert rows[0][5] > 0 and rows[1][5] == 0.0                              # 宫 的一致度为 0：最近刻例余弦不进特征
    assert other[4] == rows[0][5]


def test_other_shift_moves_mass_to_other():
    lo = score(CANDS, AGREE, FuseTable(TABLE))
    hi = score(CANDS, AGREE, FuseTable({**TABLE, "other_shift": 3.0}))
    assert hi["p_other"] > lo["p_other"] and hi["p"]["官"] < lo["p"]["官"]
    assert list(hi["p"]) == list(lo["p"])                                    # 只改刻度，不改次序


def test_variant_family_merged_onto_first():
    plain = score(CANDS, AGREE, FuseTable(TABLE))
    r = score(CANDS, AGREE, FuseTable(TABLE), is_variant=lambda a, b: {a, b} == {"官", "言"})
    assert list(r["p"]) == ["官", "宫"]
    assert abs(r["p"]["官"] - (plain["p"]["官"] + plain["p"]["言"])) < 2e-6
    assert abs(sum(r["p"].values()) + r["p_other"] - 1.0) < 1e-5


def test_calib_maps_top_and_keeps_sum():
    plain = score(CANDS, AGREE, FuseTable(TABLE))
    r = score(CANDS, AGREE, FuseTable({**TABLE, "calib": {"x": [0.0, 1.0], "y": [0.0, 0.5]}}))
    assert abs(r["p"]["官"] - plain["p"]["官"] * 0.5) < 2e-6
    assert abs(sum(r["p"].values()) + r["p_other"] - 1.0) < 1e-5
    with pytest.raises(ValueError):
        FuseTable({**TABLE, "calib": {"x": [0.0, 1.0], "y": [0.5, 0.1]}})


def test_calib_never_changes_top():
    """首位 p 被校准往下压时，其余候选放大后不越过首位；削掉的落到 p_other。"""
    plain = score(CANDS, AGREE, FuseTable(TABLE))
    top = max(plain["p"], key=plain["p"].get)
    r = score(CANDS, AGREE, FuseTable({**TABLE, "calib": {"x": [0.0, 1.0], "y": [0.0, 0.01]}}))
    assert max(r["p"], key=r["p"].get) == top
    assert all(v < r["p"][top] for c, v in r["p"].items() if c != top)
    assert abs(sum(r["p"].values()) + r["p_other"] - 1.0) < 1e-5


def test_table_rejects_unknown_feature_and_format():
    with pytest.raises(ValueError):
        FuseTable({**TABLE, "w": {"nope": 1.0}})
    with pytest.raises(ValueError):
        FuseTable({**TABLE, "format": "fuse-score/0"})


def test_merge_cell_fuse_is_shadow_only():
    """给了打分表：只多一个 `fuse`；`cands`、`p`、`p_src`、次序与不给时逐项相同。没有 `agree` 的格不出 `fuse`、落盘逐字节同。"""
    m = NS(id="b:1:1:1", slot=1, sub=None, char=None, cov=0.99, candidates=CANDS, agree=AGREE)
    a = merge_cell(m, None, {}, 5, "elastic")
    b = merge_cell(m, None, {}, 5, "elastic", fuse_table=FuseTable(TABLE))
    assert a.fuse == {} and "fuse" not in a.model_dump()
    assert b.fuse["src"] == "fuse:1@t-1" and b.p_src == "" and b.p_other is None
    assert all(c.p is None for c in b.cands)
    da, db = a.model_dump(), b.model_dump()
    assert db.pop("fuse") == b.fuse and da == db
    plain = _rec(candidates=CANDS)                                           # 真 MatchRec、没有 agree
    c = merge_cell(plain, None, {}, 5, "elastic", fuse_table=FuseTable(TABLE))
    assert c.model_dump_json() == merge_cell(plain, None, {}, 5, "elastic").model_dump_json()


def test_params_fuse_only_in_dump_when_set(tmp_path):
    assert "fuse" not in GlyphAnalyzerParams().model_dump() and "fuse_sha" not in GlyphAnalyzerParams().model_dump()
    f = tmp_path / "fuse.json"
    f.write_text(json.dumps(TABLE), encoding="utf-8")
    p = GlyphAnalyzerParams(fuse=str(f))
    d = p.model_dump()
    assert d["fuse"] == str(f) and len(d["fuse_sha"]) == 16
    assert load_table(f).sha == d["fuse_sha"]
    f.write_text(json.dumps({**TABLE, "version": "t-2"}), encoding="utf-8")
    assert GlyphAnalyzerParams(fuse=str(f)).fuse_sha != d["fuse_sha"]         # 表一换指纹就变
