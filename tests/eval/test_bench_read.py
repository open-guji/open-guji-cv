"""第三步识字 bench（eval/benches/read.py）的打分口径：自造脚本输出与分片，不跑脚本、不碰真书数据。"""
from __future__ import annotations

import json

from open_guji_cv.eval import bench as B
from open_guji_cv.eval.benches import read as R


def _ctx(tmp_path, book=R.SIKU, gold=None, guards=None, args=None):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    ds = tmp_path / "ds"
    (ds / "guards").mkdir(parents=True, exist_ok=True)
    if guards is not None:
        import yaml
        (ds / "guards" / "read.yaml").write_text(yaml.safe_dump({"guards": guards}, allow_unicode=True), encoding="utf-8")
    res = {"dataset": str(ds)}
    if gold is not None:
        res["gold"] = str(gold)
    return B.BenchCtx(book, [], work, res, args=args or {}, env={"cv": "t"})


def _jsonl(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _advset_out(way="cov", near_bad=("q1",), var_bad=()):
    return {"sim_model": None, "headline": {"way": way, "near_false_same": len(near_bad), "near_false_same_rate": len(near_bad) / 3,
                                             "variant_false_same": len(var_bad)},
            "result": {way: {"形近": {"n_query": 3, "partner_false_same": 0, "by_split": {"dev": 0, "test": len(near_bad)}},
                             "异体": {"n_query": 1}}},
            "flips": {f"{way}|形近": [f"{q}|甲→乙|c9" for q in near_bad], f"{way}|异体": [f"{q}|甲→丙|c8" for q in var_bad]}}


def test_registered_and_suites():
    ids = {s.id for s in B.all_specs()}
    assert {"read-3a-advset", "read-3a-damaged", "read-3b-near"} <= ids
    assert {s.id for s in B.expand(["@read-3a"])} == {"read-3a-advset", "read-3a-damaged", "read-3a-pairs", "read-normalize",
                                                         "read-3a-e2e", "read-3a-nearform", "read-3a-sim",
                                                         "read-3a-openset"}
    s = B.get("read-3a-advset")
    assert s.gold_rel("995ejelvk0") == "glyph-match/advset-qtw" and s.gold_rel("99k3i35yww") is None
    assert B.get("read-3a-damaged").gold_rel("995ejelvk0") is None        # 全唐文没有残损集 → no_gold


def test_advset_items_and_dataset_guard(tmp_path):
    gold = tmp_path / "g"
    _jsonl(gold / "items.jsonl", [{"query_id": q} for q in ("q1", "q2", "q3", "q2")])
    pred = tmp_path / "advset.json"
    pred.write_text(json.dumps(_advset_out(var_bad=("q3",)), ensure_ascii=False), encoding="utf-8")
    g = [{"bench": "read-3a-advset", "ws": R.SIKU, "metric": "形近误认", "dir": "max", "limit": 0},
         {"bench": "read-3a-advset", "ws": "988g3f0wsu", "metric": "形近误认", "dir": "max", "limit": 9},
         {"bench": "read-3a-damaged", "ws": R.SIKU, "metric": "误放", "dir": "max", "limit": 0}]
    ctx = _ctx(tmp_path, gold=gold, guards=g)
    r = R.apply_dataset_guards(R.advset_score(ctx, pred), ctx)        # 框架 execute 里这一步自动做
    assert r.metrics["形近误认"] == 1 and r.n == 3
    assert [(x["id"], x["ok"], x["variant_same"]) for x in r.items] == [("q1", False, False), ("q2", True, False),
                                                                        ("q3", True, True)]
    assert r.status == "regressed" and [x["metric"] for x in r.guards] == ["形近误认"]   # 只取本 bench、本书那条
    ctx.book = "988g3f0wsu"
    assert R.apply_dataset_guards(R.advset_score(ctx, pred), ctx).status == "ok"


def test_missing_metric_is_not_a_pass(tmp_path):
    gold = tmp_path / "g"
    _jsonl(gold / "items.jsonl", [{"query_id": "q1"}])
    pred = tmp_path / "advset.json"
    pred.write_text(json.dumps(_advset_out(), ensure_ascii=False), encoding="utf-8")
    ctx = _ctx(tmp_path, gold=gold, guards=[{"bench": "read-3a-advset", "ws": R.SIKU, "metric": "没这个",
                                             "dir": "max", "limit": 5}])
    r = R.apply_dataset_guards(R.advset_score(ctx, pred), ctx)
    assert r.status == "regressed" and r.guards[0]["status"] == "unverified"


def test_damaged_items(tmp_path):
    gold = tmp_path / "g"
    _jsonl(gold / "items.jsonl", [{"query_id": "a", "kind": "残笔"}, {"query_id": "b", "kind": "细笔"},
                                  {"query_id": "c", "kind": "对照"}])
    way = "cov"
    pred = tmp_path / "mp.json"
    pred.write_text(json.dumps({"headline": {"way": way, "false_same": 1},
                                "result": {way: {"全部": {"n": 3, "rank1_rate": 1 / 3, "accept_rate": 1 / 3}}},
                                "flips": {way: ["a|甲→乙（误放）", "b|甲→丙"]}}, ensure_ascii=False), encoding="utf-8")
    r = R.damaged_score(_ctx(tmp_path, gold=gold, guards=[]), pred)
    assert r.metrics["误放"] == 1 and r.metrics["全部 首位"] == 33.33
    assert [(x["id"], x["ok"], x["false_same"]) for x in r.items] == [("a", False, True), ("b", False, False),
                                                                     ("c", True, False)]


def test_near_score_and_plan(tmp_path):
    gold = tmp_path / "bench3b"
    gold.mkdir()
    (gold / "bench.json").write_text(json.dumps({"books": {"96mid1ogzk": {"ws": R.SIKU, "vols": {
        "vol04": {"role": "test"}, "vol06": {"role": "fit"}}}}}), encoding="utf-8")
    assert R.near_plan(gold, R.SIKU, []) == {"vol04": None}
    assert R.near_plan(gold, "988g3f0wsu", []) == {}
    ctx = _ctx(tmp_path, gold=gold, guards=[])
    _jsonl(ctx.work / "near-rows.jsonl", [{"id": "96mid1ogzk:gong:cnn_small:c1", "ok": True},
                                          {"id": "96mid1ogzk:gong:cnn_small:c2", "ok": False, "wrong": True}])
    pred = tmp_path / "near.json"
    pred.write_text(json.dumps({"books": {"96mid1ogzk": {"models": {"cnn_small:gong": {"fingerprint": "x"},
                                                                    "rr_shape:rr": {"error": "missing_model"}},
                                                         "skipped_methods": []}},
                                "headline": [{"method": "cnn_small", "group": "gong", "decided": 2, "right": 1, "wrong": 1,
                                              "triggered": 5, "coverage": {"rate": 0.5}}],
                                "methods_sha": {"96mid1ogzk": "s"}}), encoding="utf-8")
    r = B.apply_guards(B.get("read-3b-near"), R.near_score(ctx, pred))
    assert r.metrics["组内误判"] == 1 and r.metrics["准确率"] == 50.0 and r.metrics["缺模型"] == 1
    assert r.metrics["by_method"]["cnn_small:gong"]["coverage"] == 0.5 and r.n == 2
    assert r.status == "regressed"                                          # 缺模型 ≤ 0 护栏
    # 刻例库方法（book_knn、near_knn）只当护栏：误判照数，判对／准确率不算它们（CV0 2026-12-01，库含 test 册与人裁放行格）
    d = json.loads(pred.read_text(encoding="utf-8"))
    d["headline"].append({"method": "book_knn", "group": "men", "decided": 10, "right": 9, "wrong": 1, "triggered": 12,
                          "guard_only": True, "test_in_lib": 7})
    pred.write_text(json.dumps(d), encoding="utf-8")
    r = R.near_score(ctx, pred)
    assert r.metrics["组内误判"] == 2 and r.metrics["判对"] == 1 and r.metrics["判出"] == 2 and r.metrics["准确率"] == 50.0
    assert r.metrics["只当护栏的方法"] == ["book_knn:men"] and r.metrics["test_in_lib"] == 7
    assert r.metrics["by_method"]["book_knn:men"]["guard_only"] is True and "guard_only" not in r.metrics["by_method"]["cnn_small:gong"]


def test_skip_marker_gives_skipped(tmp_path):
    ctx = _ctx(tmp_path, gold=tmp_path)
    pred = R._skip(ctx, "缺模型 x")
    r = R.advset_score(ctx, pred)
    assert r.status == "skipped" and r.reason == "缺模型 x"


def _book_ws(tmp_path, body: str):
    ws = tmp_path / "ws"
    (ws / "books").mkdir(parents=True)
    (ws / "books" / "1.yaml").write_text("id: '1'\ntitle: t\nraw_dir: raw\n" + body, encoding="utf-8")
    return ws


def test_sim_model_reads_book_config(tmp_path):
    """CV0 11-30：bench 按书的真实配置跑。相似度模型读书配置，不在 bench 里按书写死。"""
    ws = _book_ws(tmp_path, "params:\n  glyph_match:\n    knn_k: 7\n    sim_model: {path: models/x/model.pt, fuse: mean}\n")
    c = _ctx(tmp_path, book="995ejelvk0")
    c.res["ws"] = str(ws)
    cfg, src = R._sim_cfg(c)
    assert cfg == {"path": "models/x/model.pt", "fuse": "mean"} and src == "book:995ejelvk0/1"
    kv = c.real_kv("glyph_match")
    assert kv["knn_k"] == 7 and "db_path" not in kv and "sim_model_sha" not in kv
    # 没给工作区：照实记 step-default，用 Step 缺省的模型（2026-12-02 起通用底座），不偷偷套某本书的模型
    assert R._sim_cfg(_ctx(tmp_path, book="995ejelvk0")) == (
        {"path": "models/glyph_sim_base_v1/model.pt", "fuse": "mean"}, "step-default")
    # 书配置写 false＝只覆盖分
    ws2 = _book_ws(tmp_path / "w2", "params:\n  glyph_match:\n    sim_model: false\n")
    c2 = _ctx(tmp_path, book="995ejelvk0")
    c2.res["ws"] = str(ws2)
    assert R._sim_cfg(c2)[0] is None
    # 点名仍可用
    assert R._sim_cfg(_ctx(tmp_path, args={"sim_model": "cov"})) == (None, "arg:sim_model")
    assert R._sim_cfg(_ctx(tmp_path, args={"sim_model": "models/y.pt"}))[0]["path"] == "models/y.pt"


def test_no_per_book_model_tables_in_read_benches():
    """守卫：识字 bench 里不许再出现按书写死的相似度模型路径（书换模型后 bench 会量旧的）。"""
    import inspect
    src = inspect.getsource(R)
    assert "models/glyph_sim" not in src.replace("如 models/glyph_sim", "")


def test_pairs_score(tmp_path):
    ctx = _ctx(tmp_path, guards=[])
    _jsonl(ctx.work / "pairs-rows.jsonl", [{"id": "a|b", "ok": True}, {"id": "a|c", "ok": False}])
    pred = tmp_path / "pairs.json"
    pred.write_text(json.dumps({"cov_high": 0.99, "n_pairs": 2, "n_pairs_excluded": 0,
                                "knn": {"precision": 0.99912, "recall": 0.1095, "fp": 3},
                                "random": {"fp": 0}, "best_operating_point": {"recall": 0.2055, "cov_high": 0.985}}),
                    encoding="utf-8")
    r = R.pairs_score(ctx, pred)
    assert r.metrics["knn 精度"] == 99.91 and r.metrics["knn 误放"] == 3 and r.metrics["random 误放"] == 0
    assert r.metrics["P≥0.999 最大召回"] == 20.55 and r.n == 2 and r.primary == "knn 精度"


def test_normalize_score(tmp_path):
    pred = tmp_path / "n.json"
    pred.write_text(json.dumps({"gate": {"n": 4, "passed": 3, "failed": [{"sample": "002"}], "ok": False},
                                "known_defect": {"n": 1, "changed": []},
                                "samples": [{"sample": "001", "passed": True, "status": "verified"},
                                            {"sample": "002", "passed": False, "status": "verified"},
                                            {"sample": "003", "status": "known_defect"}]}), encoding="utf-8")
    r = B.apply_guards(B.get("read-normalize"), R.normalize_score(_ctx(tmp_path, guards=[]), pred))
    assert r.metrics["回归门失败"] == 1 and r.metrics["回归门通过率"] == 75.0 and r.status == "ok"
    assert [x["ok"] for x in r.items] == [True, False, True]


def test_deprecated_legacy_ids_are_registered():
    for i in ("match_triplets", "match_pairs", "guard_ceiling", "db_match", "db_match_books", "rare_char", "zero_shot",
              "zero_shot_fusion", "oov", "degradation", "struct_rerank", "struct_heads"):
        s = B.get(i)
        assert s.deprecated and s.owner == "CV3"


def test_l7_benches_registered():
    for i in ("read-final", "read-3d-traits", "read-3e-vis"):
        s = B.get(i)
        assert s.owner == "CV3" and not s.deprecated and "read" in s.suites
    assert B.get("read-final").gold_rel(R.SIKU) == "char-candidates"
    assert B.get("read-3d-traits").gold_rel(R.SIKU) == "char-segmentation/frame-end-crop"
    assert B.get("read-3e-vis").gold_rel("995ejelvk0") == "glyph-near/bench3b"


def test_final_score(tmp_path):
    ctx = _ctx(tmp_path, guards=[])
    u = [{"id": "B:1", "layer": "B", "rank": 1, "rank_a": 1, "gold_eq_ref": True},
         {"id": "B:2", "layer": "B", "rank": 7, "rank_a": None, "gold_eq_ref": False},
         {"id": "B:3", "layer": "B", "rank": None, "rank_a": None, "gold_eq_ref": False},
         {"id": "A:1", "layer": "A", "rank": 2, "rank_a": None}]
    e = [{"id": "x:1", "p": 0.9, "ok_p": True, "p_in_scope": True, "tmp": [], "multi_p": False, "rank": 1},
         {"id": "x:2", "p": 0.9, "ok_p": False, "p_in_scope": False, "tmp": [{"p": 0.8, "ok": True, "in_scope": True}],
          "multi_p": False, "rank": 2}]
    pred = tmp_path / "final.json"
    pred.write_text(json.dumps({"u": u, "e": e, "e_skip": None}), encoding="utf-8")
    r = R.final_score(ctx, pred)
    m = r.metrics
    assert m["未定格 n"] == 3 and m["未定格 前1"] == 33.33 and m["未定格 前10"] == 66.67
    assert m["未定格·非参校 n"] == 2 and m["难格 前10"] == 100.0
    assert m["p 覆盖格"] == 2 and m["ECE"] == 0.4 and m["ECE(组内)"] == 0.1      # 组外真字的高 p 拉大整步 ECE
    assert m["ECE(临时表·组内)"] == 0.2 and r.primary == "未定格 前10"
    assert [x["ok"] for x in r.items] == [True, True, False, True, True, False]
    pred.write_text(json.dumps({"u": u, "e": None, "e_skip": "没取中心库"}), encoding="utf-8")
    assert R.final_score(ctx, pred).metrics["ECE 跳过"] == "没取中心库"


def test_traits_score(tmp_path):
    z = {"cut": 0.0, "border": 0.0, "residue": 0.0, "stain": 0.0, "merged": 0.0, "blank": 0.0}
    rows = [{"id": "F:a", "set": "fec", "label": "frame", "img": {**z, "border": 0.8}, "ref": None},
            {"id": "F:b", "set": "fec", "label": "clean", "img": z, "ref": z},
            {"id": "F:c", "set": "fec", "label": "cut", "img": z, "ref": {**z, "cut": 0.6}},
            {"id": "K:a", "set": "card", "label": "char", "img": {**z, "border": 0.7}, "ref": None},
            {"id": "K:b", "set": "card", "label": "char", "img": z, "ref": None},
            {"id": "K:c", "set": "card", "label": "seg", "img": z, "ref": None}]
    pred = tmp_path / "t.json"
    pred.write_text(json.dumps(rows), encoding="utf-8")
    m = R.traits_score(_ctx(tmp_path, guards=[]), pred).metrics
    assert m["border 检出"] == 100.0 and m["border 误报"] == 0.0 and m["cut 检出(参照)"] == 100.0
    assert m["卡·误报率"] == 50.0 and m["卡·cut 检出"] is None and m["卡·误报 by_key"]["border"] == 1


def test_vis_score(tmp_path):
    rows = [{"id": f"b:01:{i}", "groups": ["zy"], "trigger": ["near_abstain"], "cands": ["之", "矣"], "truth": "之",
             "gold": i == 0, "img": None, "in_cands": i != 2} for i in range(3)]
    rows.append({"id": "b:01:9", "groups": ["zy"], "trigger": ["near_split"], "cands": ["之"], "truth": None, "gold": False,
                 "img": None, "in_cands": None})
    rows.append({"_n_cells": 2000, "_groups": ["zy"]})
    pred = tmp_path / "v.jsonl"
    pred.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    m = R.vis_score(_ctx(tmp_path, guards=[]), pred).metrics
    assert m["触发格"] == 4 and m["每千格触发"] == 2.0 and m["by_mark"] == {"near_abstain": 3, "near_split": 1}
    assert m["最小测试集 n"] == 3 and m["其中人裁"] == 1 and m["真字在候选里"] == 66.67 and m["待问"] == 3
    assert m["答对率"] is None


def test_vis_score_reads_frozen_answers(tmp_path):
    """答对率缺省读分片里冻结的 vis3e/answers.jsonl；图、提示词、候选对不上的答案不认。"""
    import cv2
    import numpy as np

    from open_guji_cv.groups import vis_img as V
    shard = tmp_path / "shard"
    (shard / "b" / "01").mkdir(parents=True)
    g = np.full((20, 20), 255, np.uint8)
    g[5:15, 9:11] = 0
    cv2.imwrite(str(shard / "b" / "01" / "c.png"), g)
    rows = [{"id": f"b:01:{i}", "groups": ["zy"], "trigger": ["near_abstain"], "cands": ["之", "矣"], "truth": "之",
             "gold": False, "img": "c.png", "in_cands": True} for i in range(3)]
    rows.append({"_n_cells": 1000, "_groups": ["zy"]})
    pred = tmp_path / "v.jsonl"
    pred.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    base = {"img_sha": V.img_sha(g), "prompt_sha": V.prompt_sha("vis-img-1"), "cands": ["之", "矣"], "other": False}
    ans = [{**base, "id": "b:01:0", "char": "之"}, {**base, "id": "b:01:1", "char": "矣"},
           {**base, "id": "b:01:2", "char": "之", "cands": ["之", "乏"]}]          # 候选变了：不认
    (shard / "vis3e").mkdir()
    (shard / R.VIS_ANSWERS).write_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in ans), encoding="utf-8")
    ctx = _ctx(tmp_path, guards=[])
    ctx.res["gold"] = str(shard)
    m = R.vis_score(ctx, pred).metrics
    assert m["已有答案"] == 2 and m["答案来自冻结"] == 2 and m["答案来自缓存"] == 0 and m["待问"] == 1
    assert m["答对率"] == 50.0


def test_lib_benches_registered_and_plan(tmp_path):
    for i in ("read-3a-e2e", "read-3a-nearform", "read-3a-sim"):
        s = B.get(i)
        assert s.owner == "CV3" and "glyph_lib" in s.needs and s.plan is not None
    sh = tmp_path / "samples" / R.E2E_SHARD[R.SHIJI]
    sh.mkdir(parents=True)
    (sh / "rare.jsonl").write_text("".join(json.dumps({"id": f"v2:{v}:1:1:1"}) + "\n" for v in ("01", "01", "02")),
                                   encoding="utf-8")
    assert B.get("read-3a-e2e").plan(tmp_path, R.SHIJI, []) == {"01": None}
    assert B.get("read-3a-e2e").plan(tmp_path, R.SHIJI, ["07"]) == {"07": None}
    (tmp_path / "items.jsonl").write_text(json.dumps({"id": "003:114:7:3"}) + "\n", encoding="utf-8")
    assert B.get("read-3a-nearform").plan(tmp_path, R.QTW, []) == {"003": None}


def test_e2e_score(tmp_path):
    ctx = _ctx(tmp_path, book=R.SHIJI, guards=[])
    sh = R._e2e_shard(ctx)
    d = {sh: {"headline": {"n_ans": 10, "n_novel": 2, "same_prec": 0.99, "same_cov": 0.8, "same_err": 1, "rank1": 0.9,
                           "rank5": 0.95, "auroc": 0.97, "novel_false_same_n": 0, "novel_false_same_variant_n": 0, "recall@P0.999": {"recall": 0.5}},
              "hard_pair": {"rank1": 0.5}, "perturb": {"shift3": {"perturbed": {"rank1": 0.8}}}}}
    pred = tmp_path / "work" / "e2e.json"
    pred.write_text(json.dumps(d), encoding="utf-8")
    rows = [{"id": "a", "variant": "orig", "answerable": True, "verdict": "same", "char": "之", "gold": "之"},
            {"id": "b", "variant": "orig", "answerable": False, "verdict": "same", "char": "乎", "gold": "乏"},
            {"id": "a", "variant": "shift3", "answerable": True, "verdict": "unsure", "char": None, "gold": "之"}]
    (tmp_path / "work" / f"e2e-rows.{sh}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows),
                                                          encoding="utf-8")
    r = R.e2e_score(ctx, pred)
    assert r.metrics["same 精度"] == 99.0 and r.metrics["novel 误放"] == 0 and r.metrics["novel 误放·同形异码"] == 0 and r.metrics["扰动 rank1"] == {"shift3": 80.0}
    assert [(x["id"], x["ok"]) for x in r.items] == [("a", True), ("b", False)]


def test_openset_score(tmp_path):
    ctx = _ctx(tmp_path, book=R.SHIJI, guards=[])
    sh = R._e2e_shard(ctx)
    part = lambda n, v, o: {"n": n, "false_same_n": v + o, "false_same": (v + o) / n, "variant_n": v, "other_n": o}
    d = {sh: {"headline": {"same_prec": 0.99, "same_cov": 0.25},
              "openset": {**part(200, 2, 3), "by_lib_n": {"1-5": part(20, 0, 1), "6-20": part(80, 1, 1), "21+": part(100, 1, 1)},
                          "by_via": {"consensus": 4, "matcher": 1},
                          "pairs": [{"pair": "之→乏", "n": 2, "variant": False}, {"pair": "德→徳", "n": 2, "variant": True}]}}}
    pred = tmp_path / "work" / "openset.json"
    pred.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    rows = [{"id": "a", "variant": "orig", "verdict": "same", "char": "之", "gold": "之"},
            {"id": "a", "variant": "openset", "verdict": "same", "char": "乏", "gold": "之", "via": "consensus", "lib_n": 30},
            {"id": "b", "variant": "openset", "verdict": "unsure", "char": None, "gold": "乎", "via": None, "lib_n": 2}]
    (tmp_path / "work" / f"openset-rows.{sh}.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    r = R.openset_score(ctx, pred)
    assert r.metrics["库外误认"] == 3 and r.metrics["异体同形误认"] == 2 and r.metrics["长尾误认"] == 1 and r.metrics["长尾 n"] == 20
    assert r.metrics["字对"] == {"之→乏": 2} and r.metrics["库外误认率"] == 1.5
    assert [(x["id"], x["ok"]) for x in r.items] == [("a", False), ("b", True)]


def test_match_bench_holdout_and_openset_metrics():
    """库外模拟的两块纯逻辑：摘字头（包 `_same_cell_rows`，折叠组一起摘、出 with 复原）与分桶统计。"""
    import importlib.util
    import sys
    from pathlib import Path
    sp = Path(__file__).resolve().parents[2] / "scripts"
    sys.path.insert(0, str(sp))
    try:
        spec = importlib.util.spec_from_file_location("eval_match_bench_t", sp / "eval_match_bench.py")
        M = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(M)
    finally:
        sys.path.remove(str(sp))

    class Fake:
        _chars = ["之", "乏", "己", "已", "之"]

        def _same_cell_rows(self, cid):
            return [0] if cid == "q" else []
    m = Fake()
    hold = M._HoldOut(m)
    assert set(m._same_cell_rows("q")) == {0}
    with hold.char("之"):
        assert set(m._same_cell_rows("q")) == {0, 4} and set(m._same_cell_rows("x")) == {0, 4}
    with hold.char("己"):                      # 己已巳 折叠成一组，一起摘
        assert set(m._same_cell_rows("x")) == {2, 3}
    assert set(m._same_cell_rows("x")) == set()
    M._HZ = False                              # 不依赖汉字库：异体一律判否
    row = lambda v, c, n, via=None, hard=False: {"verdict": v, "gold": "之", "char": c, "lib_n": n, "via": via, "hard": hard}
    o = M.openset_metrics([row("same", "乏", 3, "consensus:0.97"), row("unsure", None, 3), row("same", "乏", 40),
                           row("diff", None, 10, hard=True)])
    assert o["n"] == 4 and o["false_same_n"] == 2 and o["other_n"] == 2 and o["variant_n"] == 0
    assert o["by_lib_n"]["1-5"]["n"] == 2 and o["by_lib_n"]["1-5"]["false_same_n"] == 1 and o["by_lib_n"]["21+"]["false_same_n"] == 1
    assert o["by_via"] == {"consensus": 1, "matcher": 1} and o["pairs"][0] == {"pair": "之→乏", "n": 2, "variant": False}
    assert o["no_hard"]["n"] == 3
    # e2e 报表：novel 误放与 same 错格里「同形异码」单列，只报不扣
    M._is_variant = lambda a, b: {a, b} == {"渺", "𣺌"}
    e = lambda ans, v, g, c: {"answerable": ans, "verdict": v, "gold": g, "char": c, "cand": [(c, 0.99)] if c else [], "ms": 1.0, "n_verified": 1}
    h = M.metrics([e(False, "same", "𣺌", "渺"), e(False, "same", "乏", "之"), e(False, "unsure", "乏", None),
                   e(True, "same", "渺", "𣺌"), e(True, "same", "之", "之")])
    assert h["novel_false_same_n"] == 2 and h["novel_false_same_variant_n"] == 1
    assert h["novel_false_same_variant_pairs"] == ["𣺌→渺"] and h["same_err"] == 1 and h["same_err_variant"] == 1


def test_final_calib_dir_defaults_to_frozen(tmp_path):
    shard = tmp_path / "ds" / R.NEAR_SHARD
    ctx = _ctx(tmp_path)
    assert R._final_calib_dir(ctx, shard) is None                         # 测试集没冻表：不加 --calib-dir
    (shard / R.FINAL_CALIB).mkdir(parents=True)
    assert R._final_calib_dir(ctx, shard) == str(shard / R.FINAL_CALIB)
    assert R._final_calib_dir(_ctx(tmp_path, args={"calib_dir": "/x"}), shard) == "/x"
    assert R._final_calib_dir(_ctx(tmp_path, args={"calib_dir": ""}), shard) is None


def test_final_and_traits_fetch_crop_shards():
    """char-candidates 的格图在三书人裁分片里：干净机只稀疏检出 gold，这些分片要列进 gold_extra（11-28 执行机跑崩）。"""
    for bid in ("read-final", "read-3d-traits"):
        ex = set(B.get(bid).gold_extra)
        assert set(R.RARE.values()) | set(R.RARE_FIRSTSEEN.values()) <= ex, bid
    assert R.NEAR_SHARD in B.get("read-final").gold_extra
    assert R.FINAL_GOLD in B.get("read-3d-traits").gold_extra


def test_glyph_lib_recorded_in_env(tmp_path):
    """用字形库的读字 bench 把库号与库文件 sha 记进结果 env（CV0 2026-12-01）：manager 传 res.glyph_lib 优先，
    没传按 env.glyph_pin 在工作区找，`--arg db=` 盖的库号记 None。"""
    import hashlib
    ws = tmp_path / "ws"
    (ws / "output").mkdir(parents=True)
    g28, cur = ws / "output" / "glyph-g28.db", ws / "output" / "glyph.db"
    g28.write_bytes(b"g28")
    cur.write_bytes(b"current")
    sha = lambda b: hashlib.sha256(b).hexdigest()[:16]

    c = _ctx(tmp_path)                                                       # manager 传的（多册钉不同带 by_vol）
    c.res["glyph_lib"] = {"pin": 28, "db": str(g28),
                          "by_vol": {"02": {"pin": 28, "db": str(g28)}, "42": {"pin": None, "db": str(cur)}}}
    assert R._glyph_db(c) == str(g28)
    assert c.env["glyph_lib"] == {"pin": 28, "sha": sha(b"g28"), "file": "glyph-g28.db", "src": "res",
                                  "by_vol": {"02": {"pin": 28, "sha": sha(b"g28"), "file": "glyph-g28.db"},
                                             "42": {"pin": None, "sha": sha(b"current"), "file": "glyph.db"}}}

    c = _ctx(tmp_path)                                                       # 老 manager：只有 env.glyph_pin
    c.res["ws"] = str(ws)
    c.env["glyph_pin"] = {"02": 28}
    assert R._glyph_db(c) == str(g28)
    assert c.env["glyph_lib"] == {"pin": 28, "sha": sha(b"g28"), "file": "glyph-g28.db", "src": "env.glyph_pin"}
    c.env["glyph_pin"] = {"02": None}                                        # 没钉：现行库
    assert R._glyph_db(c) == str(cur) and c.env["glyph_lib"]["pin"] is None and c.env["glyph_lib"]["sha"] == sha(b"current")

    c = _ctx(tmp_path, args={"db": str(cur)})                                # --arg db= 盖：库号不知道
    c.res["glyph_lib"] = {"pin": 28, "db": str(g28)}
    assert R._glyph_db(c) == str(cur)
    assert c.env["glyph_lib"] == {"pin": None, "sha": sha(b"current"), "file": "glyph.db", "src": "arg"}

    c = _ctx(tmp_path)                                                       # 没库：不记
    c.res["ws"] = str(ws)
    c.env["glyph_pin"] = {"02": 99}
    assert R._glyph_db(c) is None and "glyph_lib" not in c.env


def test_rare_score_reports_train_overlap(tmp_path):
    """dataset 打标 train_overlap 的格（疑与模型训练例同一物理字）不计分，剔掉数在 metrics 单报（CV0 2026-12-01）。"""
    c = _ctx(tmp_path)
    pred = c.work / "oov.json"
    _jsonl(c.work / "oov-rows.jsonl", [{"id": "a", "ok": True}])
    pred.write_text(json.dumps({"n": 3, "n_train_overlap": 57, "ckpt": "r5", "charset": "x",
                                "result": {"emb": {"top1": 50.0, "top10": 90.0},
                                           "emb_unseen": {"top1": 40.0, "top10": 80.0}}}), encoding="utf-8")
    r = R.rare_score(c, pred)
    assert r.metrics["剔训练重叠"] == 57 and r.metrics["unseen top10"] == 80.0
    pred.write_text(json.dumps({"n": 3, "result": {"emb": {"top1": 50.0, "top10": 90.0}}}), encoding="utf-8")
    assert R.rare_score(c, pred).metrics["剔训练重叠"] == 0                # 旧脚本输出没有这个键


def test_e2e_eval_set_switch(tmp_path):
    """缺省读 12-24 重冻版 r1224；--arg eval_set=old 读 11-05 旧版；别的值报错。"""
    assert R._e2e_shard(_ctx(tmp_path, book=R.SHIJI)) == "005-shiji-human-r1224"
    assert R._e2e_shard(_ctx(tmp_path, book=R.SHIJI, args={"eval_set": "old"})) == "005-shiji-human"
    assert R._e2e_shard(_ctx(tmp_path, book=R.QTW, args={"eval_set": "r1224"})) == "006-qtw-human-r1224"
    import pytest
    with pytest.raises(ValueError):
        R._e2e_shard(_ctx(tmp_path, book=R.SIKU, args={"eval_set": "x"}))
