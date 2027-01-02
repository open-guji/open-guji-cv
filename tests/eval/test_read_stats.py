"""read_stats：自造一册产物，核每个小步的遥测数（`doc/3-识字/数据定义.md` P 层）。"""
import json

from open_guji_cv.eval.read_stats import read_stats, to_rows


def _w(root, step, page, cols):
    d = root / step
    d.mkdir(parents=True, exist_ok=True)
    (d / f"p{page:04d}.json").write_text(json.dumps({step: {"page": page, "columns": [{"col": 1, "chars": cols}]}}), encoding="utf-8")


def test_read_stats_small_vol(tmp_path):
    v = tmp_path / "01"
    _w(v, "glyph_match", 1, [{"id": "a", "verdict": "same", "char": "天"}, {"id": "b", "verdict": "same", "char": "地"},
                              {"id": "c", "verdict": "unsure"}, {"id": "d", "verdict": "diff"}])
    _w(v, "align_ref", 1, [])
    (v / "align_ref" / "p0001.json").write_text(json.dumps({"align_ref": {"coord": [{"id": "a", "ref_char": "天"}, {"id": "b", "ref_char": "人"}]}}))
    _w(v, "glyph_near", 1, [{"id": "a", "group": "x"}, {"id": "a", "group": "y"}])
    _w(v, "glyph_candidate", 1, [{"id": "a", "ran": True, "cands": [["天", 0.9]]}, {"id": "b", "ran": True, "cands": []},
                                  {"id": "c", "ran": False, "cands": []}])
    _w(v, "cell_traits", 1, [{"id": "a", "scores": {"cut": 0.7}}, {"id": "b", "scores": {"cut": 0.1}}])
    _w(v, "glyph_analyzer", 1, [{"id": "a", "cands": [{"char": "天", "p": 0.9}, {"char": "夫", "p": 0.1}], "p_src": "near:m:g@1"},
                                 {"id": "b", "cands": [{"char": "地", "p": None}]}])
    s = read_stats(v)
    g = lambda sec, k: s[(sec, k)].value
    assert g("read_3a", "cells") == 4 and g("read_3a", "same_rate") == 0.5
    assert g("read_3a", "ref_disagree_rate") == 0.5          # same 且有参校字 2 格，错 1
    assert g("read_3b", "trigger_rate") == 0.25              # 一格两组只算一格
    assert g("read_3b", "trigger_rate.x") == 0.25
    assert g("read_3c", "ran_rate") == round(2 / 3, 6) and g("read_3c", "empty_rate") == 0.5
    assert g("read_3d", "bright.cut") == 0.5
    assert g("read_final", "has_p_rate") == 0.5 and g("read_final", "p_src.near:m:g") == 0.5
    assert ("read_3d", "bright_admitted.cut") not in s       # 没有 seed_admit 就不出放行格那一键
    assert {r["section"] for r in to_rows(s)} >= {"read_3a", "read_final"}


def test_missing_steps_emit_nothing(tmp_path):
    assert read_stats(tmp_path / "none") == {}


def test_sparse_3c_expects_only_triggered(tmp_path):
    v = tmp_path / "01"
    d = v / "glyph_candidate"
    d.mkdir(parents=True)
    page = {"glyph_candidate": {"page": 1, "trigger": {"rule": "post_decide_v1", "ids": ["a", "b", "c"], "n_cells": 20},
                                "columns": [{"col": 1, "chars": [{"id": "a", "ran": True, "cands": [["天", 0.9]]},
                                                                 {"id": "b", "ran": True, "cands": []}]}]}}
    (d / "p0001.json").write_text(json.dumps(page), encoding="utf-8")
    s = read_stats(v)
    g = lambda k: s[("read_3c", k)].value
    assert g("triggered_rate") == 0.15          # 3／20
    assert g("missing_rate") == round(1 / 3, 6)  # c 在集合里却没有记录
    assert g("ran_rate") == round(2 / 3, 6)      # 分母＝触发集合，不是全页格
    assert g("empty_rate") == 0.5


def test_alt_cols_read_alt_columns(tmp_path):
    """定字步换用备选切法的列读 alt_columns 同列；其余列读 columns。"""
    import json
    v = tmp_path / "v"
    (v / "glyph_match").mkdir(parents=True)
    (v / "char_decide").mkdir(parents=True)
    (v / "glyph_match/p0001.json").write_text(json.dumps({"glyph_match": {
        "columns": [{"col": 1, "chars": [{"id": "b:1:1:1", "verdict": "same"}]},
                    {"col": 2, "chars": [{"id": "b:1:2:1", "verdict": "unsure"}]}],
        "alt_columns": [{"col": 2, "chars": [{"id": "b:1:2:1", "verdict": "same"}, {"id": "b:1:2:2", "verdict": "same"}]}]}}), encoding="utf-8")
    (v / "char_decide/p0001.json").write_text(json.dumps({"char_decide": {"alt_cols": [2], "columns": []}}), encoding="utf-8")
    s = read_stats(v)
    assert s[("read_3a", "cells")].value == 3                       # 第 1 列 1 格 + 备选第 2 列 2 格
    assert s[("read_3a", "same_rate")].value == 1.0
    (v / "char_decide/p0001.json").write_text(json.dumps({"char_decide": {"alt_cols": [], "columns": []}}), encoding="utf-8")
    s = read_stats(v)
    assert s[("read_3a", "cells")].value == 2 and s[("read_3a", "same_rate")].value == 0.5


def test_read_3d_prefers_char_decide_over_seed_admit(tmp_path):
    """3d bright_admitted 优先读 char_decide（迁出 seed_admit 的册也能出数）。"""
    v = tmp_path / "01"
    _w(v, "cell_traits", 1, [{"id": "a", "scores": {"cut": 0.7}}, {"id": "b", "scores": {"cut": 0.1}}])
    _w(v, "char_decide", 1, [{"id": "a", "admit": True}, {"id": "b", "admit": False}])
    s = read_stats(v)
    assert s[("read_3d", "bright_admitted.cut")].value == 1.0


def test_read_3e_stats(tmp_path):
    v = tmp_path / "01"
    _w(v, "glyph_match", 1, [{"id": "a", "verdict": "unsure"}, {"id": "b", "verdict": "same"},
                              {"id": "c", "verdict": "same"}, {"id": "d", "verdict": "same"}])
    dv = v / "glyph_vis"
    dv.mkdir(parents=True)
    (dv / "p0001.json").write_text(json.dumps({"glyph_vis": {
        "page": 1, "usage": {"calls": 1, "hits": 1},
        "columns": [{"col": 1, "chars": [
            {"id": "a", "cache_hit": True, "trigger": ["near_abstain", "a_margin"]},
            {"id": "b", "cache_hit": False, "trigger": ["near_split"]},
        ]}],
    }}), encoding="utf-8")
    s = read_stats(v)
    assert s[("read_3e", "trigger_rate")].value == 0.5
    assert s[("read_3e", "trigger.near_abstain")].value == 0.25
    assert s[("read_3e", "trigger.a_margin")].value == 0.25
    assert s[("read_3e", "trigger.near_split")].value == 0.25
    assert s[("read_3e", "cache_hit_rate")].value == 0.5
    assert s[("read_3e", "calls")].value == 1


def test_read_3a_and_3b_optional_stats(tmp_path):
    v = tmp_path / "01"
    _w(v, "glyph_match", 1, [
        {"id": "a", "verdict": "same", "char": "天", "agree": {"cands": {"天": {"n": 5}}}},
        {"id": "b", "verdict": "unsure", "candidates": [["𠚩", 0.7]], "agree": {"cands": {"𠚩": {"n": 0}}}},
        {"id": "c", "verdict": "none"},
        {"id": "d", "verdict": "diff"},
    ])
    dn = v / "glyph_near"
    dn.mkdir(parents=True)
    (dn / "p0001.json").write_text(json.dumps({"glyph_near": {
        "page": 1,
        "methods_sha": "abc123def456",
        "columns": [{"col": 1, "chars": [
            {"id": "a", "group": "g1", "methods": [
                {"method": "cnn_small:g1", "sims": {"宫": 0.9, "官": 0.1}, "evidence": {}},
                {"method": "rr_shape:g1", "sims": {"宫": 0.8, "官": 0.2}, "evidence": {"char": "宫", "why": "agree"}},
            ]},
            {"id": "b", "group": "g1", "methods": [
                {"method": "cnn_small:g1", "sims": {"宫": 0.6, "官": 0.4}, "evidence": {}},
                {"method": "rr_shape:g1", "sims": {}, "evidence": {"char": None, "why": "abstain:low_margin"}},
            ]},
            {"id": "c", "group": "g1", "methods": [
                {"method": "cnn_small:g1", "sims": {"宫": 0.3, "官": 0.7}, "evidence": {}},
                {"method": "rr_shape:g1", "sims": {"宫": 0.9, "官": 0.1}, "evidence": {"char": "宫", "why": "agree"}},
            ]},
        ]}],
    }}), encoding="utf-8")
    s = read_stats(v)
    assert s[("read_3a", "abstain_rate")].value == 0.25
    assert s[("read_3a", "lib_miss_rate")].value == 0.5
    assert s[("read_3b", "abstain_rate.cnn_small:g1")].value == 0.0
    assert s[("read_3b", "abstain_rate.rr_shape:g1")].value == round(1 / 3, 6)
    assert s[("read_3b", "agree_rate")].value == 0.5  # cell a agrees (宫==宫), cell c disagrees (官!=宫)
    assert s[("read_3b", "methods_sha")].unit == "text"
    assert s[("read_3b", "methods_sha")].text == "abc123def456"



def test_lib_votes_and_strong_conflict(tmp_path):
    """刻例投票：同一刻例两次当首位、两次都与定字不符＝疑似；异体、人点过的、分低的不算强冲突。"""
    v = tmp_path / "01"
    gm = lambda i, top, cov, k, own=None: {"id": i, "verdict": "unsure", "candidates": [[top, cov]] + ([[own, 0.9]] if own else []), "cand_id": k}
    _w(v, "glyph_match", 1, [gm("a", "太", 0.99, "k1", "大"), gm("b", "太", 0.98, "k1"), gm("c", "天", 0.99, "k2"),
                             gm("d", "上", 0.90, "k3"), gm("e", "太", 0.99, "k1"), gm("f", "上", 0.99, "k4")])
    q = lambda i, ch, channel="witness3", admit=True: {"id": i, "char": ch, "admit": admit, "channel": channel}
    _w(v, "char_decide", 1, [q("a", "大"), q("b", "大", "human"), q("c", "天"), q("d", "去"), q("e", "人", admit=False), q("f", "上")])
    s = read_stats(v)
    assert s[("read_3a", "top1_disagree_rate")].value == 0.5                       # a、b 不符；c、f 符；d 分低、e 没放行不算
    sc = s[("read_3a", "strong_conflict")]
    assert sc.value == 1 and sc.detail["cells"] == [["a", "大", "太", 0.99]]         # b 是人点的
    vs = s[("read_lib", "vote_suspect")]
    assert vs.value == 1 and vs.detail["rows"] == [["k1", 2, 2, {"太→大": 2}]]
    assert s[("read_lib", "vote_exemplars")].value == 3
    _w(v, "glyph_match", 1, [gm("a", "平", 0.97, "k1"), gm("b", "平", 0.96, "k1")])      # 分不高：多半是库里没有真字，不算标错
    assert read_stats(v)[("read_lib", "vote_suspect")].value == 0
    _w(v, "glyph_match", 1, [gm("a", "己", 0.99, "k1"), gm("b", "己", 0.99, "k1")])
    _w(v, "char_decide", 1, [q("a", "已"), q("b", "已")])                                  # 己已巳本来就分不开
    s = read_stats(v)
    assert s[("read_lib", "vote_suspect")].value == 0 and s[("read_3a", "strong_conflict")].value == 0


def test_lib_votes_need_cand_id_and_char_decide(tmp_path):
    v = tmp_path / "01"
    _w(v, "glyph_match", 1, [{"id": "a", "verdict": "same", "char": "天", "cov": 0.99}])
    assert ("read_3a", "strong_conflict") not in read_stats(v)
    _w(v, "char_decide", 1, [{"id": "a", "char": "天", "admit": True, "channel": "align"}])
    s = read_stats(v)
    assert s[("read_3a", "strong_conflict")].value == 0 and ("read_lib", "vote_suspect") not in s      # 旧包没有 cand_id
