"""scripts/eval_near.py 的纯函数（3b 整体 benchmark，CV3，2026-11-28）。数据手造。"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
_spec = importlib.util.spec_from_file_location(
    "eval_near", Path(__file__).resolve().parents[1] / "scripts" / "eval_near.py")
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)


def test_isotonic_monotone_and_not_saturated():
    x = [0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9]
    y = [0, 0, 1, 0, 1, 1, 1, 1]
    kx, ky = ev.isotonic(x, y)
    assert kx == sorted(kx) and len(set(kx)) == len(kx)
    assert ky == sorted(ky)
    assert 0 < ky[0] and ky[-1] < 1                     # (正例+0.5)/(n+1)，不出 0／1
    assert float(np.interp(0.05, kx, ky)) == ky[0]      # 两端外取端点


def test_ece_perfect_and_overconfident():
    assert ev.ece([0.9] * 10, [True] * 9 + [False]) == 0.0
    assert ev.ece([0.99] * 4, [True, True, False, False]) == 0.49
    assert ev.ece([], []) is None


def test_truth_gold_first_and_circular_channel_dropped():
    circ = {"rr_shape"}
    assert ev.truth({"label": {"char": "入", "channel": "human", "gold_char": "人"}}, circ) == "人"
    assert ev.truth({"label": {"char": "入", "channel": "rr_shape"}}, circ) is None
    assert ev.truth({"label": {"char": "入", "channel": "text"}}, circ) == "入"
    assert ev.truth({"label": {"char": "入", "channel": "text"}}, circ, gold_only=True) is None
    assert ev.truth({"label": None}, circ) is None



def test_truth_drops_gold_on_stale_cell_ids():
    """unified.jsonl 的 variant:* 和不带 ~q 的 central:* 人裁挂在旧格号上，当没有人裁、退回放行字（S12）。"""
    circ = set()
    lab = lambda src: {"label": {"char": "明", "channel": "match_ref", "gold_char": "一", "src": src}}
    assert ev.truth(lab("unified.jsonl:variant:yr"), circ) == "明"
    assert ev.truth(lab("unified.jsonl:central:H-M7-ctx-label-1022"), circ) == "明"
    assert ev.truth(lab("unified.jsonl:variant:yr"), circ, gold_only=True) is None
    assert ev.truth(lab("unified.jsonl:central:H-web-vol04-2026-10-22~q"), circ) == "一"
    assert ev.truth(lab("seed_admit:human"), circ) == "一"
    assert ev.gold_of({"gold_char": "一", "src": "unified.jsonl:variant:kou"}) is None
    assert ev.gold_of({"gold_char": "一"}) == "一"

def test_mfold_only_method_merge_not_group_fold():
    class Hou:                                           # 没有 merge：严格比
        chars = ["候", "𠋫"]

    class Cnn:
        merge = {"宮": "宫"}
        classes = ["官", "宫"]

    assert ev.mfold(Hou()) == {}
    assert ev.canon("𠋫", ev.mfold(Hou())) != ev.canon("候", ev.mfold(Hou()))
    assert ev.canon("宮", ev.mfold(Cnn())) == "宫"


def test_pick_of_abstain_and_stroke_veto():
    assert ev.pick_of({"evidence": {"method": "rr_shape", "char": "入"}}) == ("入", False)
    assert ev.pick_of({"evidence": {"method": "pair_shape", "char": None, "why": "abstain:gap"}}) == (None, True)
    assert ev.pick_of({"evidence": {"method": "stroke_veto", "cls": "千"}}) == ("千", False)
    assert ev.pick_of({"evidence": {}, "sims": {"甲": 0.2, "乙": 0.7}}) == ("乙", False)
    assert ev.pick_of({"evidence": {"error": "x"}}) == (None, True)


def test_calib_path_file_and_dir(tmp_path):
    assert ev.calib_path("config/groups/rr_shape.json", tmp_path).name == "rr_shape.calib.tmp.json"   # 临时表：旧 cv 不读的名字
    assert ev.calib_path("models/glyph_near_gong", tmp_path) == tmp_path / "models/glyph_near_gong/calib.tmp.json"
    assert ev.calib_path("config/groups/rr_shape.json", tmp_path, tmp=False).name == "rr_shape.calib.json"
    assert ev.calib_path("models/glyph_near_gong", tmp_path, tmp=False) == tmp_path / "models/glyph_near_gong/calib.json"


# ── near_knn_pick=settle（bench 判字口径，2026-11-29）──────────────────────

def test_check_params_defaults_and_rejects():
    import pytest
    assert ev.check_params(None) == {"near_knn_pick": "settle"}                 # 11-29 CV0 定缺省 settle
    assert ev.check_params({"near_knn_pick": "vote"}) == {"near_knn_pick": "vote"}
    for bad in ({"near_knn_pick": "x"}, {"nope": 1}):
        with pytest.raises(SystemExit):
            ev.check_params(bad)


def test_pick_of_settle_overrides_vote():
    o = {"evidence": {"method": "near_knn"}, "sims": {"甲": 0.3, "乙": 0.7}}
    assert ev.pick_of(o) == ("乙", False)                                        # 没补 settle（vote 口径）
    assert ev.pick_of({**o, "settle": {"char": None, "why": "abstain:low_margin"}}) == (None, True)
    assert ev.pick_of({**o, "settle": {"char": "甲", "why": "agree"}}) == ("甲", False)


def test_knn_settle_top2_and_skip(tmp_path):
    """3a 前两个字当候选调 near_knn_settle；skip_chars／skip_groups 的格弃权 abstain:skip；方法报错弃权。"""
    import json
    from types import SimpleNamespace as NS
    from open_guji_cv.groups import near_knn, rr_shape
    from open_guji_cv.groups.near_methods import near_knn_measure, near_knn_settle
    from test_glyph_near_near_knn import BASE, _model_dict
    from test_near_knn import box
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_model_dict(BASE), ensure_ascii=False), encoding="utf-8")
    near_knn.load.cache_clear()
    model = near_knn.load(str(f))
    m = NS(model=model)
    g = box(1)
    out = {"sims": {}, "evidence": {"method": "near_knn", **near_knn_measure(rr_shape.features(g)[0], model, ["未", "末", "一"])}}
    cell = {"char": None, "candidates": [("未", 0.9), ("末", 0.8), ("一", 0.1)]}
    want = near_knn_settle(out["evidence"], model, ["未", "末"])
    assert ev.knn_settle(m, out, cell) == {"char": want["char"], "why": want["why"]} and want["char"] == "未"
    m2 = NS(model={**model, "skip_chars": frozenset({"末"})})
    assert ev.knn_settle(m2, out, cell) == {"char": None, "why": "abstain:skip"}
    m3 = NS(model={**model, "skip_groups": frozenset({"dt"})})                    # 大太 同组
    cell3 = {"char": "大", "candidates": [("太", 0.9)]}
    assert ev.knn_settle(m3, out, cell3) == {"char": None, "why": "abstain:skip"}
    assert ev.knn_settle(m, {"evidence": {"error": "patch_missing"}}, cell) == {"char": None, "why": "abstain:error"}
    near_knn.load.cache_clear()


def test_lib_self_hits_counts_patches_that_are_in_the_bank():
    """刻例库方法：查询图原样在库里的格要数出来（test_in_lib）；不是刻例库方法 → None。"""
    import pytest
    cv2 = pytest.importorskip("cv2")
    from types import SimpleNamespace as NS
    from open_guji_cv.groups.rr_shape import features

    def img(seed):
        rng = np.random.default_rng(seed)
        g = np.full((70, 60), 255, np.uint8)
        for _ in range(5):
            x0, y0, x1, y1 = (int(v) for v in rng.integers(5, 55, 4))
            cv2.line(g, (x0, y0), (x1, y1), 0, 4)
        return g

    imgs = [img(s) for s in range(6)]
    F = np.stack([np.asarray(features(g)[0], np.float32) for g in imgs])
    mean = F[:4].mean(0)
    pca = np.linalg.svd(F[:4] - mean, full_matrices=False)[2][:3]
    model = {"pca_mean": mean, "pca": pca, "bank": (F[:4] - mean) @ pca.T}       # 库＝前 4 张
    m = NS(lib=True, model=model)
    cells = [{"id": f"vol04:1:1:{i}"} for i in range(6)]
    r = ev.lib_leak(m, imgs[:4], cells[:4], "vol04")
    assert r == {"test_in_lib": 4, "test_in_lib_how": "exact_patch", "guard_only": True}
    assert ev.lib_leak(m, imgs[4:], cells[4:], "vol04")["test_in_lib"] == 0
    assert ev.lib_leak(m, [], [], "vol04")["guard_only"] is True           # 库不记来源：数到 0 也只当护栏
    assert ev.lib_leak(NS(model=model), imgs, cells, "vol04") is None


def test_lib_leak_counts_by_id_when_lib_records_source():
    """库带 `source` 段：按 id、按册数；这一册一格不在库里且建库扣了人裁，才不只当护栏。册号按数值比（vol04＝04＝4）。"""
    from types import SimpleNamespace as NS
    cells = [{"id": "vol04:1:1:1"}, {"id": "vol04:1:1:2"}]

    def lib(ids, human=True):
        vols = {}
        for i in ids:
            vols[i.split(":")[0]] = vols.get(i.split(":")[0], 0) + 1
        return NS(lib=True, model={"source": {"ids": ids, "vols": vols, "excluded": {"human": human}}})

    clean = ev.lib_leak(lib(["06:1:1:1", "07:2:1:1"]), [], cells, "vol04")
    assert clean == {"test_in_lib": 0, "test_in_lib_how": "ids", "lib_cells_from_vol": 0, "lib_excludes_human": True, "guard_only": False}
    hit = ev.lib_leak(lib(["4:1:1:2", "04:9:9:9", "06:1:1:1"]), [], cells, "vol04")
    assert hit["test_in_lib"] == 1 and hit["lib_cells_from_vol"] == 2 and hit["guard_only"] is True
    assert ev.lib_leak(lib(["06:1:1:1"], human=False), [], cells, "vol04")["guard_only"] is True   # 没扣人裁放行格


def test_headline_marks_guard_only_methods():
    mr = {"scored": 3, "decided": 3, "right": 3, "wrong": 0, "acc": 1.0, "abstain_rate": 0.0, "ms_per_cell": 1.0}
    rep = {"books": {"b": {"per_vol": {"1": {"role": "test", "cells": 9, "groups": {
        "men": {"triggered": 3, "methods": {"book_knn": {**mr, "guard_only": True, "test_in_lib": 2}}},
        "rr": {"triggered": 3, "methods": {"rr_shape": mr}}}}}}}}
    hl = {h["method"]: h for h in ev.headline(rep)}
    assert hl["book_knn"]["guard_only"] is True and hl["book_knn"]["test_in_lib"] == 2
    assert "guard_only" not in hl["rr_shape"]
    rep["books"]["b"]["per_vol"]["1"]["groups"]["men"]["methods"]["book_knn"] = {
        **mr, "guard_only": False, "test_in_lib": 0, "test_in_lib_how": "ids", "lib_cells_from_vol": 0}
    h = {x["method"]: x for x in ev.headline(rep)}["book_knn"]
    assert h["guard_only"] is False and h["test_in_lib_how"] == "ids" and h["lib_cells_from_vol"] == 0
