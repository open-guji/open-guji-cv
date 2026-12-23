"""decide-bench 评测脚本（open_guji_cv/eval/decide_bench）在干净环境能起、cell-state 分片构建可重复（验收标准 S11、S12）。"""
import json
import subprocess
import sys

import pytest

MODS = ["run", "score", "dyn", "gate_bench"]


@pytest.mark.parametrize("m", MODS)
def test_help_runs(m):
    r = subprocess.run([sys.executable, "-m", f"open_guji_cv.eval.decide_bench.{m}", "--help"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]


def test_build_cell_state_synthetic(tmp_path):
    ds = tmp_path
    (ds / "decide-bench/small").mkdir(parents=True)
    (ds / "char-segmentation/instances").mkdir(parents=True)
    small = [
        {"id": "w1:03:1:1:1", "anchor": {"ws": "w1", "book": "03", "page": 1, "bbox": [0, 0, 1, 1]}, "expected": {"char": "字"},
         "label_origin": "human", "status": "active", "source_events": ["e1"]},
        {"id": "w1:03:1:1:2", "anchor": {"ws": "w1", "book": "03", "page": 1, "bbox": [0, 0, 1, 1]}, "expected": {"char": ""},
         "label_origin": "human", "status": "active"},
    ]
    inst = [{"id": "vol01:4:1:20", "anchor": {"book": "vol01", "page": 4, "col": 1, "slot": 20}, "expected": {"quality": "not_text"},
             "status": "active", "label_origin": "human"}]
    (ds / "decide-bench/small/items.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in small) + "\n", encoding="utf-8")
    (ds / "char-segmentation/instances/items.jsonl").write_text(json.dumps(inst[0]) + "\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "open_guji_cv.eval.decide_bench.build_cell_state", "--dataset", str(ds)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0
    a = (ds / "decide-bench/cell-state/w1/items.jsonl").read_bytes()
    rows = [json.loads(x) for x in a.decode().splitlines()]
    assert [r["expected"]["state"] for r in rows] == ["char"]          # 空字的格不收
    other = [d for d in (ds / "decide-bench/cell-state").iterdir() if d.is_dir() and d.name != "w1"]   # instances 的 non_char 归到殿本子目录
    assert len(other) == 1
    assert json.loads((other[0] / "items.jsonl").read_text())["expected"]["state"] == "non_char"
    subprocess.run(cmd, check=True, capture_output=True)
    assert (ds / "decide-bench/cell-state/w1/items.jsonl").read_bytes() == a   # 重跑逐字节相同


# ---------------------------------------------------------------- score.py：缺格率与退出码（11-28 CV4 修）
def _make_run(tmp_path, n_gold, n_cells):
    """自造：n_gold 个金标格，产物只有前 n_cells 格，都放行、字对。"""
    root = tmp_path / "run" / "v1"
    (root / "char_decide").mkdir(parents=True)
    chars = [{"id": f"v1:1:1:{i}", "char": "字", "admit": True, "channel": "match_ref", "evidence": {}} for i in range(1, n_cells + 1)]
    (root / "char_decide" / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}), encoding="utf-8")
    items = [{"id": f"w:v1:1:1:{i}", "anchor": {"ws": "w", "book": "v1", "page": 1, "key_at_freeze": f"v1:1:1:{i}"},
              "expected": {"char": "字"}, "status": "active", "book_title": "书"} for i in range(1, n_gold + 1)]
    ip = tmp_path / "items.jsonl"
    ip.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n", encoding="utf-8")
    return ip, root


def _score(ip, root, *extra):
    cmd = [sys.executable, "-m", "open_guji_cv.eval.decide_bench.score", "--items", str(ip), "--run", f"v1={root}", "--no-substeps", *extra]
    return subprocess.run(cmd, capture_output=True, text=True)


def test_score_large_missing_is_not_a_pass(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=2)         # 缺格 80%：wrong_admit=0 不能算通过
    r = _score(ip, root)
    assert r.returncode == 3, r.stdout + r.stderr
    assert "不算通过" in r.stdout and "✓" not in r.stdout.split("wrong_admit")[1].splitlines()[0]
    assert _score(ip, root, "--max-missing", "1.0").returncode == 0
    last = [x for x in r.stdout.splitlines() if x.strip()][-1]          # 缺格数与页号打在最后一行（任务库 reason 只截尾）
    assert last.startswith("缺格明细") and "8 格／1 页" in last and "v1p1×8" in last


def test_score_max_missing_env_default(tmp_path, monkeypatch):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=2)
    monkeypatch.setenv("GUJI_BENCH_MAX_MISSING", "1.0")                  # 任务库 --env 改缺省；不设时仍 1%
    assert _score(ip, root).returncode == 0


def test_score_complete_run_passes(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=10)
    r = _score(ip, root)
    assert r.returncode == 0 and "wrong_admit = 0  ✓" in r.stdout


# ---------------------------------------------------------------- 统一接口里的 decide／decide-gate
def test_decide_registered_and_sections(tmp_path, monkeypatch):
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    assert B.get("decide").primary == "wrong_admit" and B.get("decide-gate").owner == "CV4"
    assert {g.metric for g in B.get("decide").guards} >= {"wrong_admit", "missing_rate", "flip_worse"}
    rows = [{"id": "a", "book": "书", "truth": "字", "algo": "字", "rule": "admit:x", "outcome": "放对", "a4": "对", "group_mode": None,
             "c4_flag": False, "c4_mark": False, "c4_excl": False, "ctx_char": "字", "ctx_src": "context", "errloc": "—"},
            {"id": "b", "book": "书", "truth": "字", "algo": "他", "rule": "admit:group", "outcome": "放错字", "a4": "错位",
             "group_mode": "lift", "c4_flag": True, "c4_mark": True, "c4_excl": False, "ctx_char": None, "ctx_src": None, "errloc": "4c"},
            {"id": "c", "book": "书", "truth": "字", "algo": None, "rule": None, "outcome": "缺格", "a4": "—", "group_mode": None,
             "c4_flag": False, "c4_mark": False, "c4_excl": False, "ctx_char": None, "ctx_src": None, "errloc": "切分"}]
    pred = tmp_path / "p.jsonl"
    pred.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    ctx = B.BenchCtx(book="w", vols=[], work=tmp_path, res={})
    monkeypatch.setattr(D, "_vols", lambda c: ["v1"])          # 不读 dataset
    r = D.score(ctx, pred)
    m = r.metrics
    assert m["wrong_admit"] == 1 and m["missing"] == 1 and m["a4_misaligned"] == 1 and m["c4_missed_char"] == 1
    assert m["d4_group_wrong_admit"] == 1 and m["b4_context_precision"] == 1.0 and m["errloc"] == {"4c": 1, "切分": 1}
    B.apply_guards(B.get("decide"), r)
    assert r.status == "regressed"      # 放错字 1、缺格率 33%


def test_decide_dianben_id_alias(tmp_path):
    from open_guji_cv.eval.benches import decide as D
    old = D.DATASET_WS["96mid1ogzk"]                      # dataset 分片里殿本的旧写法
    assert "96mid1ogzk" in D.BOOKS and old not in D.BOOKS
    (tmp_path / "bench.yaml").write_text(f"books:\n  - {{ws: {old}, vol: vol01}}\n  - {{ws: 988g3f0wsu, vol: '03'}}\n", encoding="utf-8")
    assert D._book_vols(tmp_path, "96mid1ogzk", []) == ["vol01"]
    assert D._book_vols(tmp_path, "988g3f0wsu", []) == ["03"]


def test_rough_metrics_new_wrong_vs_frozen_baseline():
    from open_guji_cv.eval.benches import decide as D
    base = {"variants": {"A": {"review_rate_body": 0.0120, "wrong_cells": ["v:1:1:1", "v:1:1:2"]}}}
    cur = {"cells_body": 1000, "review_rate_body": 0.0145, "labelled_judged": 90, "wrong_admits": 3,
           "wrong_cells": ["v:1:1:1", "v:1:1:2", "v:2:2:2"], "label_drift": 0, "label_missing": 1}
    m, why = D.rough_metrics({"labels": 100, "variants": {"A": cur}, "frozen_baseline": base})
    assert m["wrong_admit"] == 1 and m["new_wrong_cells"] == ["v:2:2:2"] and m["known_wrong"] == 2     # 基线本来就错的不算这次的账
    assert m["review_rate_diff"] == 0.0025 and len(why) == 2                                          # 新增错放＋送审率回归
    assert m["missing_rate"] == 0.01


def test_rough_metrics_ab_uses_variant_new_wrong():
    from open_guji_cv.eval.benches import decide as D
    a = {"cells_body": 10, "review_rate_body": 0.1, "labelled_judged": 5, "wrong_admits": 1, "wrong_cells": ["x"], "label_drift": 0, "label_missing": 0}
    b = {**a, "wrong_admits": 1, "wrong_cells": ["y"], "new_wrong": ["y"], "review_rate_diff": 0.0}
    m, why = D.rough_metrics({"labels": 5, "variants": {"A": a, "B": b}})
    assert m["wrong_admit"] == 1 and m["known_wrong"] == 0 and why == ["新增错放 1 格"]
    b2 = {**b, "new_wrong": [], "wrong_cells": ["x"]}
    assert D.rough_metrics({"labels": 5, "variants": {"A": a, "B": b2}})[1] == []


def test_rough_set_routing(tmp_path):
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    rb = tmp_path / "rough-bench"
    rb.mkdir()
    (rb / "bench.yaml").write_text("books: [vol04, vol05]\n", encoding="utf-8")
    ctx = B.BenchCtx(book="96mid1ogzk", vols=[], work=tmp_path, res={"dataset": tmp_path}, args={"set": "rough"})
    assert D._vols(ctx) == ["vol04", "vol05"]
    assert D._book_vols(rb, "988g3f0wsu", []) == []                       # 粗校只有殿本
    assert set(D.plan(tmp_path / "decide-bench" / "small", "96mid1ogzk", [])) >= {"vol04", "vol05"}


def test_group_check_metrics(tmp_path):
    from open_guji_cv.eval.benches import decide as D
    assert D.group_check_metrics(tmp_path / "none.json")["d4_human_checked"] is None        # 缺数据不假装 0
    (tmp_path / "g.json").write_text(json.dumps({"checked": 10, "mismatch": 3, "drift": 2, "mismatch_cells": []}), encoding="utf-8")
    m = D.group_check_metrics(tmp_path / "g.json")
    assert (m["d4_human_checked"], m["d4_human_mismatch"], m["d4_human_mismatch_real"]) == (10, 3, 1)


def test_rough_snapshot_fetch_skips_present_and_fails_loudly(tmp_path, monkeypatch):
    from open_guji_cv.eval.benches import decide as D
    snap = tmp_path / "snap"
    (snap / "vol05" / "char_decide").mkdir(parents=True)               # vol05 已有，不取
    calls = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def fake(cmd, **kw):
        calls.append(cmd)
        return R()
    monkeypatch.setattr(D.subprocess, "run", fake)
    D._fetch_rough_snapshots({"snapshot_packs": {"vol04": "L4", "vol05": "L5"}}, snap, str(tmp_path))
    assert len(calls) == 1 and calls[0][calls[0].index("fetch") + 1] == "vol04" and "L4" in calls[0]
    R.returncode, R.stderr = 1, "boom"
    try:
        D._fetch_rough_snapshots({"snapshot_packs": {"vol09": "L9"}}, snap, str(tmp_path))
    except RuntimeError as e:
        assert "vol09" in str(e)
    else:
        raise AssertionError


def test_rough_metrics_no_frozen_baseline_is_not_regression():
    from open_guji_cv.eval.benches import decide as D
    cur = {"wrong_cells": ["a", "b"], "wrong_admits": 2, "review_rate_body": 0.01, "cells_body": 100,
           "labelled_judged": 10, "label_drift": 0, "label_missing": 0}
    m, why = D.rough_metrics({"labels": 10, "variants": {"A": cur}, "frozen_baseline": None})
    assert m["wrong_admit"] == 0 and m["known_wrong"] == 2 and m["baseline_found"] is False and not why


def test_lm_coverage_counts_ran_and_missing(tmp_path):
    from open_guji_cv.eval.benches import decide as D
    assert D.lm_coverage(tmp_path) is None
    d = tmp_path / "exp" / "e" / "A" / "vol01" / "context_rank"
    d.mkdir(parents=True)
    import json
    chars = [{"ran": True, "why": ""}, {"ran": False, "why": "no_lm"}, {"ran": False, "why": "no_lm"},
             {"ran": False, "why": "same"}, {"ran": False, "why": "pool<2"}]
    (d / "p0001.json").write_text(json.dumps({"context_rank": {"columns": [{"chars": chars}]}}), encoding="utf-8")
    m = D.lm_coverage(tmp_path)
    assert m["b4_lm_ran_cells"] == 1 and m["b4_lm_missing_cells"] == 2 and m["b4_lm_ran_rate"] == 0.3333


def test_cell_state_metrics_recall_precision(tmp_path):
    import json
    from open_guji_cv.eval.benches import decide as D
    g = tmp_path / "items.jsonl"
    rows = [{"anchor": {"key_at_freeze": "v:1:1:1"}, "expected": {"state": "char"}},
            {"anchor": {"key_at_freeze": "v:1:1:2"}, "expected": {"state": "char"}},
            {"anchor": {"book": "v", "page": 1, "col": 1, "slot": 3}, "expected": {"state": "non_char"}},
            {"anchor": {"book": "v", "page": 1, "col": 1, "slot": 4}, "expected": {"state": "non_char"}},
            {"anchor": {"key_at_freeze": "v:9:9:9"}, "expected": {"state": "char"}}]
    g.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    d = tmp_path / "exp" / "e" / "A" / "v" / "cell_state"
    d.mkdir(parents=True)
    cells = [{"id": "v:1:1:1", "state": "char"}, {"id": "v:1:1:2", "state": "occluded",
                                                   "evidence": {"occluded": {"default": "字", "density": 41.2}}},
             {"id": "v:1:1:3", "state": "occluded"}, {"id": "v:1:1:4", "state": "char"}]
    (d / "p0001.json").write_text(json.dumps({"cell_state": {"cells": cells}}), encoding="utf-8")
    m = D.cell_state_metrics(tmp_path, g)
    assert m["c4_state_char_n"] == 2 and m["c4_state_char_recall"] == 0.5 and m["c4_state_missed_char_ids"] == ["v:1:1:2"]
    # 被印压但证据里带对位默认字的 occluded 格（v:1:1:2）在 covered 口径里算字：召回 1.0，原口径仍 0.5
    assert m["c4_state_char_recall_covered"] == 1.0 and m["c4_state_covered_char_n"] == 1
    assert m["c4_state_nonchar_n"] == 2 and m["c4_state_nonchar_recall"] == 0.5
    assert m["c4_state_nonchar_precision"] == 0.5 and m["c4_state_missing"] == 1
    assert D.cell_state_metrics(tmp_path, tmp_path / "nope.jsonl") is None


def test_decide_gate_score_counts_human_conflict(tmp_path, monkeypatch):
    """decide-gate：fail human_conflict 的放行格数进指标 human_conflict_cells（护栏要 0）；旧报告没 hits 记 None。"""
    import json
    from types import SimpleNamespace
    from open_guji_cv.eval.benches import decide_gate as G
    g = {"per_book": {"史記": {"wrong": 0, "right": 10, "pages": 2}},
         "hits": {"史記": {"human_conflict": {"algo_unlabeled": 3, "right": 1}, "human_conflict_unanchored": {"right": 5}, "ref_shift": {"wrong": 2}}}}
    p = tmp_path / "gate.json"
    p.write_text(json.dumps(g), encoding="utf-8")
    ctx = SimpleNamespace(work=tmp_path, book="988g3f0wsu", vols=["03"], args={}, res={})
    ctx.work = tmp_path
    monkeypatch.setattr(G.D, "_vols", lambda c: ["03"])
    assert G.score(ctx, p).metrics["human_conflict_cells"] == 4
    assert G.score(ctx, p).metrics["human_conflict_unanchored_cells"] == 5
    del g["hits"]
    p.write_text(json.dumps(g), encoding="utf-8")
    assert G.score(ctx, p).metrics["human_conflict_cells"] is None


def test_cell_state_metrics_boxed_human_layers(tmp_path):
    """0.2.0 人标格只有页号＋原图框：按 row_segment 的 quad_page IoU≥0.5 绑格，分层报召回；漏检的「压」格列出来。"""
    import json
    from open_guji_cv.eval.benches import decide as D
    g = tmp_path / "items.jsonl"
    def box(x0, y0, x1, y1, verdict, stratum, w=1.0, st=None):
        return {"anchor": {"book": "vol01", "page": 1, "bbox": [x0, y0, x1, y1]},
                "expected": {"state": st or verdict, "human_verdict": verdict}, "stratum": stratum, "stratum_weight": w}
    rows = [box(0, 0, 10, 10, "seal", "4c-标注页-seal"), box(20, 0, 30, 10, "pressed", "4c-标注页-occluded"),
            box(40, 0, 50, 10, "pressed", "4c-标注页-char_rand", 9.0), box(60, 0, 70, 10, "ok", "4c-标注页-char_rand", 9.0),
            box(80, 0, 90, 10, "ok", "4c-标注页-char_rand", 9.0)]            # 最后一格没有对应切分格 → unbound
    g.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    base = tmp_path / "exp" / "e" / "A" / "01"
    (base / "row_segment").mkdir(parents=True)
    (base / "cell_state").mkdir()
    q = lambda x0: [[x0, 0], [x0 + 10, 0], [x0 + 10, 10], [x0, 10]]                                 # noqa: E731
    cells = [{"slot": i + 1, "quad_page": q(20 * i), "kind": "char"} for i in range(4)]
    (base / "row_segment" / "p0001.json").write_text(json.dumps({"cells": {"columns": [{"col": 1, "cells": cells}]}}), encoding="utf-8")
    st = ["seal", "occluded", "char", "char"]
    (base / "cell_state" / "p0001.json").write_text(json.dumps({"cell_state": {"cells": [
        {"id": f"01:1:1:{i + 1}", "state": s} for i, s in enumerate(st)]}}), encoding="utf-8")
    m = D.cell_state_metrics(tmp_path, g)
    assert m["c4_h_seal_recall"] == 1.0 and m["c4_h_occ_flagged"] == 1.0
    assert m["c4_h_rand_press_n"] == 1 and m["c4_h_rand_press_flagged"] == 0 and m["c4_h_press_missed_ids"] == ["01:1:1:3"]
    assert m["c4_h_rand_press_rate_w"] == 0.5 and m["c4_h_unbound"] == 1


def test_ab_params_runs_b_arm_only(tmp_path, monkeypatch):
    """small／large 带 params（guji bench ab 的 B 臂）：只起 run.py 的 `--b-only`，产物按 A 的文件名读；不带 params 命令不变。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    sh = tmp_path / "decide-bench" / "small"
    sh.mkdir(parents=True)
    (sh / "bench.yaml").write_text("books:\n  - {ws: w1, vol: '01'}\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(D, "_call", lambda cmd, ctx, log, env=None: calls.append(cmd))
    monkeypatch.setattr(D, "_group_check", lambda *a, **k: None)
    res = {"dataset": tmp_path, "ws": tmp_path}
    ctx = B.BenchCtx(book="w1", vols=[], work=tmp_path, res=res, args={"set": "small"}, params={"seed_admit": {"x": 1}})
    out = D.run(ctx)
    assert out.name == "bench-A.jsonl" and "--b-only" in calls[0] and "--params" in calls[0]
    ctx2 = B.BenchCtx(book="w1", vols=[], work=tmp_path, res=res, args={"set": "small"})
    D.run(ctx2)
    assert "--b-only" not in calls[1] and "--params" not in calls[1]


def test_score_covered_cells_go_to_own_tier(tmp_path):
    """被裁定覆盖档：覆盖格的放错字不进主分（wrong_admit 只数没覆盖的），行里带 covered；缺快照的工作区记 unknown 且不剔。"""
    from open_guji_cv.feedback.rulings import RulingStore
    from open_guji_cv.eval.decide_bench import ruling_cover as RC
    ip, root = _make_run(tmp_path, n_gold=3, n_cells=3)
    # 把金标 1 号格改成「放错字」：产物字≠金标字
    pj = root / "char_decide" / "p0001.json"
    d = json.loads(pj.read_text(encoding="utf-8"))
    d["char_decide"]["columns"][0]["chars"][0]["char"] = "错"
    pj.write_text(json.dumps(d), encoding="utf-8")
    fb = tmp_path / "fb"
    RulingStore(fb).put("O", "ctx-m1", "L", "R", char="字", conf="high", why="", model="m", cell="v1:1:1:1")
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps(RC.snapshot(fb)), encoding="utf-8")
    r = _score(ip, root, "--cover", f"w={snap}", "--out", str(tmp_path / "o.jsonl"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "wrong_admit = 0  ✓" in r.stdout and "model 1" in r.stdout
    rows = [json.loads(l) for l in (tmp_path / "o.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["covered"] for x in rows] == ["model", None, None]
    r2 = _score(ip, root, "--cover", f"zz={snap}")                      # 快照不是这个工作区的：unknown，放错字照算
    assert "wrong_admit = 1" in r2.stdout


def test_maijing_default_set_routing(tmp_path):
    """脉经不在 small 里：decide／decide-gate／decide-groups 不带 --arg set 时落到 decide-bench/maijing（CV0 12-02）；别的书照旧 small。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D, decide_gate as DG, decide_groups as DR  # noqa: F401
    mj = tmp_path / "decide-bench" / "maijing"
    mj.mkdir(parents=True)
    (mj / "bench.yaml").write_text("books:\n  - {ws: 99k3i35yww, vol: '1'}\n", encoding="utf-8")
    ctx = B.BenchCtx(book="99k3i35yww", vols=[], work=tmp_path, res={"dataset": tmp_path}, args={})
    assert D._shard(ctx) == mj and D._vols(ctx) == ["1"]
    assert DR._sets(ctx) == ["maijing"]
    assert D._shard(B.BenchCtx(book="988g3f0wsu", vols=[], work=tmp_path, res={"dataset": tmp_path}, args={})).name == "small"
    for bid in ("decide", "decide-gate", "decide-groups"):
        g = B.get(bid).gold
        assert g["99k3i35yww"] == "decide-bench/maijing" and g["988g3f0wsu"] == "decide-bench/small"
    assert "1" in D.plan(tmp_path / "decide-bench" / "small", "99k3i35yww", [])


# ---------------------------------------------------------------- 缺件拒跑与失败判定（CV4 12-02，CV0 定）
def _seed_old(root):
    """冻结快照里带进来的旧 seed_admit（人裁通道）：不许被当成现行收尾的结果读。"""
    (root / "seed_admit").mkdir(parents=True)
    chars = [{"id": f"v1:1:1:{i}", "char": "字", "admit": True, "channel": "human", "evidence": {}} for i in range(1, 11)]
    (root / "seed_admit" / "p0001.json").write_text(json.dumps({"seed_admit": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}), encoding="utf-8")


def test_score_char_decide_dir_empty_is_error_not_fallback(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=10)
    (root / "char_decide" / "p0001.json").unlink()            # 目录在、页全空（3c 全失败，下游没写）
    _seed_old(root)
    r = _score(ip, root)
    assert r.returncode != 0 and "char_decide" in (r.stdout + r.stderr) and "human_leak" not in r.stdout, r.stdout + r.stderr


def test_score_fallback_only_when_step_absent_and_marked(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=10)
    import shutil
    shutil.rmtree(root / "char_decide")                        # 变体里根本没有这一步（旧册）：才读 seed_admit，并标 fallback
    _seed_old(root)
    r = _score(ip, root)
    assert "fallback=seed_admit" in r.stderr and "fallback = 1" in r.stdout
    out = tmp_path / "o.jsonl"
    _score(ip, root, "--out", str(out))
    assert all(json.loads(l)["fallback"] for l in out.read_text(encoding="utf-8").splitlines())


def test_score_missing_page_cells_count_as_missing(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=6)       # 本步缺的格记缺格，进缺格率（不是放错也不是放对）
    r = _score(ip, root, "--max-missing", "1.0")
    assert "缺格 4／10" in r.stdout


def test_variant_problems_all_pages_failed_step(tmp_path):
    from open_guji_cv.eval.decide_bench.env_check import variant_problems
    root = tmp_path / "A" / "v1"
    (root / "glyph_candidate").mkdir(parents=True)
    (root / "glyph_candidate" / "_manifest.jsonl").write_text(
        "".join(json.dumps({"key": f"p{i:04d}", "status": "failed", "error": "No module named 'torch'"}) + "\n" for i in range(1, 4)), encoding="utf-8")
    (root / "char_decide").mkdir()                              # 下游一页没写
    bad = variant_problems(root, "char_decide")
    assert any("glyph_candidate 全部 3 页失败" in b and "torch" in b for b in bad)
    assert any("char_decide 一页产物都没有" in b for b in bad)
    # 部分页失败、有页成功：不判整步失败
    (root / "glyph_candidate" / "_manifest.jsonl").write_text(
        json.dumps({"key": "p0001", "status": "ok"}) + "\n" + json.dumps({"key": "p0002", "status": "failed"}) + "\n", encoding="utf-8")
    (root / "char_decide" / "p0001.json").write_text("{}", encoding="utf-8")
    assert variant_problems(root, "char_decide") == []


def test_require_deps_refuses_without_torch(monkeypatch):
    from open_guji_cv.eval.decide_bench import env_check as E
    monkeypatch.delenv(E.ALLOW_ENV, raising=False)
    monkeypatch.setattr(E, "missing_deps", lambda: ["没装 torch"])
    with pytest.raises(SystemExit) as ei:
        E.require_deps()
    assert ei.value.code == 2
    E.require_deps(allow=True)                                  # 放行只提醒
    monkeypatch.setenv(E.ALLOW_ENV, "1")
    E.require_deps()


def test_missing_deps_ignores_rare_bench_index(monkeypatch):
    """3c 用按书字表的索引，不是 read-rare 的 unicode-cjk-ab 那份：后者缺了不拦（CV0 12-03，v0.10.27 重标误拦）；只拦 CNN 权重缺。"""
    from open_guji_cv.eval.decide_bench import env_check as E
    from open_guji_cv.clustering import cnn_candidates as C
    from open_guji_cv.eval.benches import read as R
    monkeypatch.setattr(E, "_have", lambda m: True)
    monkeypatch.setattr(R, "_rare_index_missing", lambda: "缺向量模板索引 emb_x.npz")
    monkeypatch.setattr(R, "rare_index_missing", lambda: "缺向量模板索引 emb_x.npz")

    class _Cnn:
        available = True
        def __init__(self, *_a, **_k): pass
    monkeypatch.setattr(C, "CnnCandidates", _Cnn)
    assert E.missing_deps() == []
    _Cnn.available = False
    assert any("CNN 权重" in m for m in E.missing_deps())


def test_run_py_refuses_when_deps_missing(tmp_path):
    """run.py 起跑即查依赖：缺件退出码 2，不降级跑（用 GUJI 缺件环境变量无法造缺 torch，这里把 find_spec 打成没有）。"""
    code = ("import importlib.util as u, sys; _f = u.find_spec; u.find_spec = lambda n, *a, **k: None if n in ('torch', 'joblib') else _f(n, *a, **k); "
            "sys.argv = ['run', '--shard', 'x', '--ws', 'w=x', '--work', 'x', '--name', 'n']; "
            "import runpy; runpy.run_module('open_guji_cv.eval.decide_bench.run', run_name='__main__')")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={k: v for k, v in __import__("os").environ.items() if k != "GUJI_ALLOW_MISSING_DEPS"})
    assert r.returncode == 2 and "拒跑" in r.stderr, r.stdout + r.stderr


def test_gate_bench_missing_pages_and_empty_dir(tmp_path):
    ip, root = _make_run(tmp_path, n_gold=10, n_cells=10)
    base = tmp_path / "base.jsonl"
    rows = [{"id": f"v1:1:1:{i}", "book": "书", "truth": "字", "algo": "字", "rule": "admit:match_ref", "outcome": "放对"} for i in range(1, 11)]
    base.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    (root / "char_decide" / "p0001.json").unlink()
    r = subprocess.run([sys.executable, "-m", "open_guji_cv.eval.decide_bench.gate_bench", "--run", f"v1={root}", "--baseline", str(base)],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "char_decide" in (r.stdout + r.stderr)


def test_scorers_bump_score_rev():
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D, decide_gate as DG, decide_groups as DR  # noqa: F401
    assert B.get("decide").score_rev >= 5 and B.get("decide-groups").score_rev >= 5 and B.get("decide-gate").score_rev >= 6


def test_uid_gaps_reports_uncovered_pages(monkeypatch, tmp_path):
    """身份账没覆盖现行切分的页要列出来；册没有账不算缺口；只差 @alt 给提示（CV0 2026-12-03）。"""
    import json
    from open_guji_cv.eval.decide_bench import uid_cover as U
    from open_guji_cv.feedback import bindings as B
    from open_guji_cv.feedback.rulings import UidLedger
    (tmp_path / "uid").mkdir()
    (tmp_path / "uid" / "B1.jsonl").write_text(
        json.dumps({"book": "B1", "page": 1, "cells_sha": "S1+P1", "map": {"1:1:1": 5}}) + "\n"
        + json.dumps({"book": "B1", "page": 2, "cells_sha": "S2@alt3+P2", "map": {"1:1:1": 6}}) + "\n", encoding="utf-8")
    shas = {1: ("S1", "P1"), 2: ("S2", "P2"), 3: ("S3", "P3")}
    monkeypatch.setattr(B, "page_state", lambda book, page, store, cells_from=None: shas[page])
    led = UidLedger(tmp_path)
    gaps = U.uid_gaps("B1", [1, 2, 3], None, ledger=led)
    assert [g["page"] for g in gaps] == [2, 3]
    assert gaps[0]["alt_sibling"] == "S2@alt3+P2" and gaps[1]["alt_sibling"] is None
    assert "2 页" in U.format_gaps("B1", gaps)
    assert U.uid_gaps("无账册", [1], None, ledger=led) == []


def test_variant_problems_tolerates_missing_upstream_of_off_optional_step(tmp_path):
    """起跑步早于 3e 时 exp 会点名跑没开的 glyph_vis（缺 glyph_near 全页失败）：optional_off_steps 对「上游缺失」放行，别的失败照判。"""
    from open_guji_cv.eval.decide_bench.env_check import optional_off_steps, variant_problems
    root = tmp_path / "B" / "v1"
    (root / "glyph_vis").mkdir(parents=True)
    (root / "glyph_vis" / "_manifest.jsonl").write_text(
        "".join(json.dumps({"key": f"p{i:04d}", "status": "failed", "error": "上游缺失: ['glyph_near']"}) + "\n" for i in range(1, 4)), encoding="utf-8")
    (root / "char_decide").mkdir()
    (root / "char_decide" / "p0001.json").write_text("{}", encoding="utf-8")
    off = optional_off_steps({"glyph_ocr": {"enabled": True}})
    assert "glyph_vis" in off and "glyph_ocr" not in off
    assert variant_problems(root, "char_decide") != []                       # 缺省行为不变
    assert variant_problems(root, "char_decide", off) == []
    # 打开了的步骤、或别的错误原因，仍判失败
    assert variant_problems(root, "char_decide", optional_off_steps({"glyph_vis": {"enabled": True}})) != []
    (root / "glyph_vis" / "_manifest.jsonl").write_text(
        "".join(json.dumps({"key": f"p{i:04d}", "status": "failed", "error": "No module named 'torch'"}) + "\n" for i in range(1, 4)), encoding="utf-8")
    assert variant_problems(root, "char_decide", off) != []


def test_decide_bench_from_step_arg(tmp_path):
    """`--arg from` 把分片起跑步提前（拷分片、原分片不动）；`from_b` 只在带 params 的 B 臂生效；非法组合报错。"""
    import yaml
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    shard = tmp_path / "shard"
    shard.mkdir()
    (shard / "bench.yaml").write_text(yaml.safe_dump({"from": "align_ref", "to": "seed_admit", "books": []}), encoding="utf-8")
    (shard / "items.jsonl").write_text("", encoding="utf-8")
    work = tmp_path / "w"
    work.mkdir()

    def ctx(args, params=None):
        return B.BenchCtx("995ejelvk0", [], work, {}, params=params, args=args)
    assert D._from_step(ctx({})) == ""
    assert D._from_step(ctx({"from": "glyph_ocr"})) == "glyph_ocr"
    assert D._from_step(ctx({"from_b": "glyph_ocr"})) == ""                          # A 臂（无 params）不动
    assert D._from_step(ctx({"from_b": "glyph_ocr"}, {"glyph_ocr": {"enabled": True}})) == "glyph_ocr"
    with pytest.raises(ValueError):
        D._from_step(ctx({"from": "glyph_ocr", "from_b": "glyph_ocr"}))
    with pytest.raises(ValueError):
        D._from_step(ctx({"from": "不存在的步"}))
    with pytest.raises(ValueError):
        D._from_step(ctx({"from": "char_decide"}))
    sh = D._with_from(ctx({}), shard, "glyph_ocr")
    assert yaml.safe_load((sh / "bench.yaml").read_text(encoding="utf-8"))["from"] == "glyph_ocr"
    assert yaml.safe_load((shard / "bench.yaml").read_text(encoding="utf-8"))["from"] == "align_ref"


def test_require_deps_checks_emb_pack_only_when_3c_on(monkeypatch):
    """变体打开 3c 时起跑就查全字表向量包（缺字体取回致规格对不上 → 找不到包，12-07 白跑 1425 页）；没开 3c 不查。"""
    from open_guji_cv.eval.decide_bench import env_check as E
    monkeypatch.delenv(E.ALLOW_ENV, raising=False)
    monkeypatch.setattr(E, "missing_deps", lambda: [])
    monkeypatch.setattr(E, "emb_pack_problem", lambda: "没有与本机规格相符的全字表向量包")
    E.require_deps()                                            # 没开 3c：不拦
    with pytest.raises(SystemExit) as ei:
        E.require_deps(need_3c=True)
    assert ei.value.code == 2
    E.require_deps(allow=True, need_3c=True)                    # 放行只提醒
    assert E.wants_glyph_candidate('{"glyph_candidate": {"enabled": true}}', None)
    assert not E.wants_glyph_candidate('{"seed_admit": {"x": 1}}', None, "不是json")
