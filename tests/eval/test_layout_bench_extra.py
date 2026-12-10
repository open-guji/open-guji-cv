"""版面三个 bench 的口径（自造数据）：layout_bench 按套书汇总、survey_bench（1a）、seal_bench（1c）。"""
from __future__ import annotations

import json

from open_guji_cv.eval import layout_bench as lb
from open_guji_cv.eval import seal_bench as sb
from open_guji_cv.eval import survey_bench as vb


def _doc(xs, w=1000, h=1500):
    return {"width": w, "height": h, "vlines": [{"pts": [[x, 0], [x, h]], "state": "intact", "gaps": []} for x in xs],
            "top": {"pts": [[0, 50], [w, 50]]}, "bottom": {"pts": [[0, h - 50], [w, h - 50]]},
            "n_cols": len(xs) - 1, "page_type": "body", "policy": "standard"}


def _write_pred(root, book, page, xs):
    d = root / book / "border_detect"
    d.mkdir(parents=True, exist_ok=True)
    borders = {"vlines": [{"pts": [[x, 0], [x, 1500]]} for x in xs]}
    (d / f"p{page:04d}.json").write_text(json.dumps({"borders": borders}), encoding="utf-8")


def test_series_of_and_buckets():
    assert [lb.series_of(b) for b in ("vol01", "sj05", "qtw190", "mj03", "zz9")] == ["殿本", "史記", "全唐文", "脈經", None]
    # 偏差分档：6px 只进 >5，12px 进 >5 与 >10，25px 三档全进
    g = _doc([900, 700, 500, 300, 100])
    items = [{"id": "vol01:1", "anchor": {"book": "vol01", "page": 1}, "status": "active", "expected": g}]
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _write_pred(td, "vol01", 1, [906, 712, 525, 300, 100])
        _orig = lb.pred_doc
        lb.pred_doc = lambda products, b, p, ec=None: _doc([906, 712, 525, 300, 100])
        try:
            rep = lb.run_series(td, items)
        finally:
            lb.pred_doc = _orig
    a = rep["series"]["殿本"]
    assert a["line_gt_px"] == {">5": 3, ">10": 2, ">20": 1}
    md = lb.series_markdown(rep)
    assert "| 殿本 | 1 |" in md and "| 史記 | 无金标页" in md


def test_survey_bench_flags_odd_pages_and_false_alarm():
    base = lambda pg, w=1800, h=2600: {"id": f"b1:{pg}", "anchor": {"book": "b1", "page": pg}, "status": "active",
                                       "input": {"width": w, "height": h}, "label_origin": "human",
                                       "expected": {"odd": False, "kind": None}}
    items = [base(i) for i in range(1, 6)]
    wide = base(6, 3700, 2600)
    wide["expected"] = {"odd": True, "kind": "双叶横拼(1×2)"}
    items.append(wide)
    rep = vb.run(items)
    s = rep["summary"]["human/全部"]
    assert s["recall"] == 1.0 and s["false_alarm"] == 0 and s["kind_acc"] == 1.0
    assert rep["flips"] == []
    # 把正常页预期标成异常再把宽页标成正常：两处翻转，且有漏报与误报
    items[0]["expected"] = {"odd": True, "kind": "偏小(标签/残页)"}
    wide["expected"] = {"odd": False, "kind": None}
    rep = vb.run(items)
    assert set(rep["flips"]) == {"b1:1", "b1:6"}
    assert rep["summary"]["human/全部"]["false_alarm"] == 1


def test_survey_bench_skips_books_with_few_pages():
    items = [{"id": f"b2:{i}", "anchor": {"book": "b2", "page": i}, "input": {"width": 10, "height": 10},
              "expected": {"odd": False, "kind": None}} for i in (1, 2)]
    assert vb.run(items)["skipped_books"] == ["b2"]


def test_seal_iou_match_and_draft_excluded(tmp_path):
    assert sb.iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0
    assert sb.iou([0, 0, 10, 10], [20, 20, 30, 30]) == 0.0
    d = tmp_path / "mj01" / "seal_detect"
    d.mkdir(parents=True)
    (d / "p0003.json").write_text(json.dumps({"seals": {"page": 3, "width": 1, "height": 1, "seals": [
        {"kind": "crisp", "bbox": [0, 0, 100, 100], "score": 1, "source": "template"}]}}), encoding="utf-8")
    items = [
        {"id": "mj01:3", "anchor": {"book": "mj01", "page": 3}, "label_origin": "human",
         "expected": {"seals": [{"kind": "crisp", "bbox": [10, 10, 100, 100]}, {"kind": "stain", "bbox": [500, 500, 600, 600]}]}},
        {"id": "mj01:9", "anchor": {"book": "mj01", "page": 9}, "label_origin": "draft", "expected": {"seals": []}},
    ]
    rep = sb.run(tmp_path, items)
    s = rep["summary"]["脈經"]
    assert s["matched"] == 1 and s["gold_seals"] == 2 and s["missed_seals"] == ["mj01:3#1"]
    assert s["kind_acc"] == 1.0 and s["precision@iou0.5"] == 1.0
    assert rep["pending_draft"] == ["mj01:9"]


# ── 统一接口（eval/benches/layout.py）──────────────────────────────

def test_layout_benches_registered_and_alias_mapping():
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import layout as L
    ids = {s.id for s in B.all_specs()}
    assert {"layout", "page-survey", "seal-box"} <= ids
    assert [L.vol_of(a) for a in ("vol01", "sj05", "qtw005", "mj01", "mj03")] == ["vol01", "05", "005", "1", "03"]
    assert B.get("layout").gold_rel("siku-zongmu") == "layout/items.jsonl"


def _gold_file(tmp_path, rows):
    p = tmp_path / "items.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return p


def test_layout_plan_and_score(tmp_path, monkeypatch):
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import layout as L
    g = _doc([900, 700, 500, 300, 100])
    rows = [{"id": "sj05:3", "anchor": {"book": "sj05", "page": 3}, "status": "active", "expected": g},
            {"id": "sj20:4", "anchor": {"book": "sj20", "page": 4}, "status": "active", "expected": g},
            {"id": "vol01:9", "anchor": {"book": "vol01", "page": 9}, "status": "active", "expected": g}]
    gold = _gold_file(tmp_path, rows)
    assert L.plan_layout(gold, "988g3f0wsu", []) == {"05": [3], "20": [4]}
    assert L.plan_layout(gold, "988g3f0wsu", ["20"]) == {"20": [4]}
    assert L.plan_layout(gold, "siku-zongmu", []) == {"vol01": [9]}
    # 预测：第一页一条线偏 12px，第二页全对
    docs = {("05", 3): _doc([912, 700, 500, 300, 100]), ("20", 4): g}
    monkeypatch.setattr(lb, "pred_doc", lambda products, v, p, ec=None: docs.get((v, p)))
    ctx = B.BenchCtx("988g3f0wsu", [], tmp_path, {"gold": str(gold)})
    r = L.score_layout(ctx, tmp_path)
    assert r.metrics["lines_gold"] == 10 and r.metrics["lines_gt5px"] == 1 and r.metrics["lines_gt10px"] == 1
    assert r.metrics["line_ok_rate"] == 0.9 and r.metrics["lines_missed"] == 0
    assert {i["id"]: i["ok"] for i in r.items} == {"sj05:3": False, "sj20:4": True}


def test_survey_and_seal_benches_report_no_gold_properly(tmp_path):
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import layout as L
    rows = [{"id": "mj01:3", "anchor": {"book": "mj01", "page": 3}, "label_origin": "draft", "status": "active",
             "expected": {"seals": []}}]
    gold = _gold_file(tmp_path, rows)
    assert L.plan_seal(gold, "99k3i35yww", []) == {}                     # 只有待核底稿＝没金标
    base = lambda pg, w=1800: {"id": f"mj01:{pg}", "anchor": {"book": "mj01", "page": pg}, "status": "active",
                               "input": {"width": w, "height": 2600}, "label_origin": "rule",
                               "expected": {"odd": False, "kind": None}}
    sg = _gold_file(tmp_path, [base(i) for i in range(1, 6)])
    ctx = B.BenchCtx("99k3i35yww", [], tmp_path, {"gold": str(sg)})
    r = L.score_survey(ctx, L.run_survey(ctx))
    assert r.metrics["agree"] == 1.0 and r.metrics["false_alarm"] == 0 and "rule" in r.reason
    # 经 execute 跑一遍并对自己：翻转为 0
    spec = B.get("page-survey")
    r1 = B.execute(spec, ctx)
    out = B.write_result(tmp_path / "r1", r1)
    r2 = B.execute(spec, ctx, against=out)
    assert r2.metrics["flip_worse"] == 0 and r2.status == "ok"


def test_legacy_ported_benches_registered_and_plan(tmp_path):
    """11-28 P2：page-type／bottom-border／unsupported-layout／page-geometry 原生登记；plan 排除页表已没有的页。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import layout_legacy as ll
    for i in ("page-type", "bottom-border", "unsupported-layout", "page-geometry"):
        s = B.get(i)
        assert s.owner == "CV1" and s.plan is not None
    gold = tmp_path / "expected.json"
    gold.write_text(json.dumps([{"book": "vol01", "page": "3", "page_type": "body"},
                                {"book": "vol01", "page": "205", "page_type": "colophon"}]), encoding="utf-8")
    (tmp_path / "pagemap_old_to_new.json").write_text(json.dumps({"map": {"vol01": {"3": 1}}}), encoding="utf-8")
    assert ll.plan_pt(gold, "siku-zongmu", []) == {"vol01": [1]}      # 旧页 3→现行 1；205 不在对照表＝现行图里没有
    assert ll.plan_pt(gold, "988g3f0wsu", []) == {}                    # 只有殿本金标
    fz = tmp_path / "f.jsonl"
    fz.write_text(json.dumps({"book": "vol02", "page": 9, "y_left_abs": 1, "y_right_abs": 2}) + "\n", encoding="utf-8")
    assert ll.plan_bb(fz, "siku-zongmu", []) == {"vol02": [9]}


def test_unsupported_and_pagetype_fail_cleanly_without_inputs(tmp_path):
    from types import SimpleNamespace
    from open_guji_cv.eval.benches import layout_legacy as ll
    gold = tmp_path / "expected.json"
    gold.write_text(json.dumps([{"book": "vol01", "page": "3", "page_type": "body", "policy": "standard"}]),
                    encoding="utf-8")
    ctx = SimpleNamespace(book="96mid1ogzk", vols=[], args={}, work=tmp_path, res={"gold": gold, "ws": tmp_path,
                                                                                  "products": tmp_path})
    r = ll.score_unsupported(ctx, tmp_path)
    assert r.status == "failed" and "产物" in r.reason


def test_skip_policy_gold_page_does_not_count_vlines_or_cols():
    """金标页策略是 skip（年表、表格页）：竖线、列数不计，页型对错（policy）照计（SJ 11-29，史記 10:8/10:9）。"""
    from open_guji_cv.eval import layout_metrics as lm
    vl = lambda x: {"pts": [[x, 0.0], [x, 1000.0]], "state": "intact", "gaps": []}
    gold = {"width": 1000, "height": 1000, "vlines": [vl(100.0), vl(900.0)], "top": None, "bottom": None,
            "n_cols": 1, "page_type": "table", "policy": "skip", "tags": []}
    pred = {"width": 1000, "height": 1000, "vlines": [vl(x) for x in range(100, 1000, 100)], "top": None, "bottom": None,
            "n_cols": 8, "page_type": "body", "policy": "standard"}
    r = lm.page_metrics(gold, pred)
    assert r["vlines"] is None and r["n_cols"] is None
    assert r["policy"]["wrong_keep"] is True            # 页型判错照计
    body = dict(gold, policy="standard", page_type="body")
    assert lm.page_metrics(body, pred)["vlines"] is not None


def test_guard_overrides_per_book():
    """殿本已登记基线按书覆盖护栏阈值（CV1 11-30）：殿本 lost_pages 2／missed_seals 1／above_pages_30 6 不红，多一个就红；别的书仍是 0。"""
    from open_guji_cv.eval import bench as B
    reg = B.REGISTRY if hasattr(B, "REGISTRY") else None
    get = (lambda i: reg[i]) if reg is not None else B.get
    def run(bid, book, m):
        spec = get(bid)
        r = B.BenchResult(bid, book, [], dict(m), spec.primary)
        return B.apply_guards(spec, r).status
    assert run("page-type", "siku-zongmu", {"lost_pages": 2}) == "ok"
    assert run("page-type", "siku-zongmu", {"lost_pages": 3}) == "regressed"
    assert run("page-type", "99k3i35yww", {"lost_pages": 1}) == "regressed"
    assert run("seal-box", "siku-zongmu", {"missed_seals": 1}) == "ok"
    assert run("seal-box", "siku-zongmu", {"missed_seals": 2}) == "regressed"
    assert run("bottom-border", "siku-zongmu", {"above_pages_30": 6}) == "ok"
    assert run("bottom-border", "siku-zongmu", {"above_pages_30": 7}) == "regressed"


def test_seal_guard_ratio_thresholds():
    """史記／汉书 seal-box 改比例门槛（CV0 12-01）：recall 下限＋overreach_rate 上限；个数不再卡；别的书仍按个数。"""
    from open_guji_cv.eval import bench as B
    reg = B.REGISTRY if hasattr(B, "REGISTRY") else None
    spec = reg["seal-box"] if reg is not None else B.get("seal-box")
    def run(book, m):
        return B.apply_guards(spec, B.BenchResult("seal-box", book, [], dict(m), spec.primary)).status
    ok = {"recall@iou0.5": 0.9875, "overreach_rate": 0.3797, "missed_seals": 1, "overreach_seals": 30}
    assert run("988g3f0wsu", ok) == "ok"
    assert run("988g3f0wsu", dict(ok, **{"recall@iou0.5": 0.975})) == "ok"          # 再漏 1 个印仍放行
    assert run("988g3f0wsu", dict(ok, **{"recall@iou0.5": 0.9625})) == "regressed"
    assert run("988g3f0wsu", dict(ok, overreach_rate=0.3924)) == "ok"              # 多 1 个压出去的框仍放行
    assert run("988g3f0wsu", dict(ok, overreach_rate=0.40)) == "regressed"
    assert run("988g89tszv", {"recall@iou0.5": 1.0, "overreach_rate": 0.4286, "missed_seals": 0, "overreach_seals": 3}) == "ok"
    assert run("988g89tszv", {"recall@iou0.5": 0.8571, "overreach_rate": 0.5714, "missed_seals": 1, "overreach_seals": 4}) == "ok"
    assert run("988g89tszv", {"recall@iou0.5": 0.7143, "overreach_rate": 0.4286, "missed_seals": 2, "overreach_seals": 3}) == "regressed"
    assert run("988g89tszv", {"recall@iou0.5": 1.0, "overreach_rate": 0.60, "missed_seals": 0, "overreach_seals": 3}) == "regressed"
    assert run("siku-zongmu", {"recall@iou0.5": 0.9, "overreach_rate": 0.0, "missed_seals": 1, "overreach_seals": 0}) == "ok"
    # 全唐文：recall 只记录，extra／overreach 为实门
    assert run("995ejelvk0", {"recall@iou0.5": 0.0, "missed_seals": 92, "extra_seals": 0, "overreach_seals": 0, "overreach_rate": 0.0}) == "ok"
    assert run("995ejelvk0", {"recall@iou0.5": 0.0, "missed_seals": 92, "extra_seals": 1, "overreach_seals": 0, "overreach_rate": 0.0}) == "regressed"
    assert run("995ejelvk0", {"recall@iou0.5": 0.0, "missed_seals": 92, "extra_seals": 0, "overreach_seals": 1, "overreach_rate": 1.0}) == "regressed"
    assert run("other-book", {"recall@iou0.5": 1.0, "overreach_rate": 0.0, "missed_seals": 0, "overreach_seals": 1}) == "regressed"


def test_seal_run_params_clear_book_overrides_keep_other_keys():
    """seal-box 现跑清空书级 seal_detect.overrides（人核结果不是算法配置），其余参数照旧（CV0 11-30）。"""
    from open_guji_cv.eval.benches.layout import seal_run_params
    given = {"seal_detect": {"unified": True}, "cell_shrink": {"x": 1}}
    out = seal_run_params(given)
    assert out["seal_detect"] == {"unified": True, "overrides": {}} and out["cell_shrink"] == {"x": 1}
    assert given["seal_detect"] == {"unified": True}                       # 不改调用方的字典
    assert seal_run_params(None) == {"seal_detect": {"overrides": {}}}


def test_seal_run_params_replace_book_level_overrides_in_resolved_params():
    """运行覆盖按字段合并：`overrides: {}` 整个换掉册配置里写的那份，册配置的其他 seal_detect 字段不动。"""
    from types import SimpleNamespace as NS
    from unittest import mock

    from open_guji_cv.core import pipeline as pl
    from open_guji_cv.eval.benches.layout import seal_run_params
    book = NS(params={"seal_detect": {"stain_fit": False, "overrides": {90: [{"kind": "crisp", "bbox": [1, 2, 3, 4]}]}}})
    with mock.patch.object(pl, "base_params", return_value={}):
        r = pl.resolve_params(None, book, seal_run_params(None))["seal_detect"]
    assert r.overrides == {} and r.stain_fit is False


def test_score_seal_reports_overreach_rate(tmp_path):
    """seal-box 指标里带 pred_seals 与 overreach_rate（压出去的框 ÷ 预测框；无预测框为 0.0）。"""
    from types import SimpleNamespace as NS
    from unittest import mock

    from open_guji_cv.eval.benches import layout as L
    rep = {"summary": {"全部": {"recall@iou0.5": 1.0, "precision@iou0.5": 1.0, "gold_seals": 4, "pred_seals": 4,
                              "overreach_seals": ["a#0", "b#0"], "missed_seals": [], "extra_seals": [], "pages": 4}}}
    ctx = NS(res={"gold": "g"}, book="b", vols=[], args={})
    with mock.patch.object(L, "_items", return_value=[]), mock.patch.object(L.sb, "run", return_value=rep):
        r = L.score_seal(ctx, tmp_path)
    assert r.metrics["pred_seals"] == 4 and r.metrics["overreach_rate"] == 0.5
    rep["summary"]["全部"].update(pred_seals=0, overreach_seals=[])
    with mock.patch.object(L, "_items", return_value=[]), mock.patch.object(L.sb, "run", return_value=rep):
        assert L.score_seal(ctx, tmp_path).metrics["overreach_rate"] == 0.0

def test_run_override_null_drops_lower_layer_key():
    """运行覆盖里值为 null = 去掉下层同名键（回 Step 默认），和册配置层一致；以前报 ValidationError（GM2 #19245）。"""
    from types import SimpleNamespace as NS
    from unittest import mock

    from open_guji_cv.core import pipeline as pl
    book = NS(params={"seal_detect": {"stain_fit": False, "overrides": {90: [{"kind": "crisp", "bbox": [1, 2, 3, 4]}]}}})
    with mock.patch.object(pl, "base_params", return_value={}):
        r = pl.resolve_params(None, book, {"seal_detect": {"overrides": None}})["seal_detect"]
    assert r.overrides == {} and r.stain_fit is False          # overrides 回 Step 默认，其余册配置照旧


def test_layout_change_suite_and_dianben_sha(tmp_path):
    """第一步产物变更预设组 @layout-change（CV1 12-10 复盘）：版面各 bench＋cut-2d／cut-gate＋殿本逐字节同。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import layout as L
    ids = {s.id for s in B.expand(["@layout-change"])}
    assert {"layout", "page-survey", "page-type", "cut-2d", "cut-gate", "layout-dianben-sha"} <= ids
    rows = [{"id": "vol01:9", "anchor": {"book": "vol01", "page": 9}, "status": "active", "expected": {}},
            {"id": "vol01:10", "anchor": {"book": "vol01", "page": 10}, "status": "active", "expected": {}},
            {"id": "vol01:11", "anchor": {"book": "vol01", "page": 11}, "status": "active", "expected": {}}]
    gold = _gold_file(tmp_path, rows)
    main, pred = tmp_path / "main", tmp_path / "run"
    for root, pages in ((main, {9: b"a", 10: b"b", 11: b"c"}), (pred / "products", {9: b"a", 10: b"X"})):
        d = root / "vol01" / "border_detect"
        d.mkdir(parents=True)
        for p, body in pages.items():
            (d / f"p{p:04d}.json").write_bytes(body)
    ctx = B.BenchCtx(next(k for k, v in L.PREFIX.items() if v == "vol"), [], tmp_path, {"gold": str(gold), "products": str(main)})
    r = L.score_dianben_sha(ctx, pred)
    assert {i["id"]: i["ok"] for i in r.items} == {"vol01:9:border_detect": True, "vol01:10:border_detect": False,
                                                    "vol01:11:border_detect": False}
    assert r.metrics["same"] == 1 and r.metrics["changed"] == 1 and r.metrics["missing"] == 1
