"""d4 证据一致（decide_bench/d4_evidence.py）与形近字组 benchmark 打分（decide_bench/group_score.py）：自造小数据守口径（CV4 11-28）。"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from open_guji_cv.eval.decide_bench import d4_evidence as E
from open_guji_cv.eval.decide_bench import group_score as G


def _page(root: Path, name: str, cells: list, step="char_decide", extra=None):
    d = root / step
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps({step: {"page": 1, **(extra or {}), "columns": [{"col": 1, "chars": cells}]}}), encoding="utf-8")


def _c(i, ch="人", admit=True, ev=None, **kw):
    return {"id": f"v:1:1:{i}", "char": ch, "admit": admit, "channel": "rr_shape", "evidence": ev or {}, **kw}


def test_evidence_diff_agree_and_fields(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    same = _c(1, ev={"rr_shape": {"char": "入", "score": 0.9}})
    _page(a, "p0001.json", [same, _c(2, ev={"rr_shape": {"char": "人"}}), _c(3)])
    _page(b, "p0001.json", [same, _c(2, ev={"rr_shape": {"char": "八"}}), _c(3)])
    r = E.evidence_diff(a, b)
    assert (r["pages"], r["cells"], r["diff_cells"]) == (1, 3, 1)
    assert r["agree_rate"] == round(1 - 1 / 3, 6)
    assert (r["method_cells"], r["method_diff_cells"], r["method_agree_rate"]) == (2, 1, 0.5)      # 只算带看图方法证据的格
    assert r["by_field"] == {"evidence.rr_shape": 1}
    assert r["examples"][0]["id"] == "v:1:1:2"


def test_evidence_diff_page_level_and_only_one_side(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    _page(a, "p0001.json", [_c(1), _c(2)], extra={"n": 1})
    _page(b, "p0001.json", [_c(1)], extra={"n": 2})
    r = E.evidence_diff(a, b)
    assert r["diff_cells"] == 0 and r["page_diff_pages"] == 1 and r["only_ref"] == 1 and r["only_act"] == 0
    assert r["by_field"] == {"page.n": 1}


def test_evidence_diff_reads_old_seed_admit_dir(tmp_path):
    a = tmp_path / "A"
    _page(a, "p0001.json", [_c(1)], step="seed_admit")
    assert E.evidence_diff(a, a)["cells"] == 1


def test_summarize_trace_buckets(tmp_path):
    t = tmp_path / "t.jsonl"
    lines = [
        {"k": "tally", "page": 1, "method": "rr_shape", "3b": 3, "local": 1, "alt": 0, "why": None},
        {"k": "tally", "page": 2, "method": "rr_shape", "3b": 0, "local": 4, "alt": 2, "why": "mismatch"},
        {"k": "tally", "page": 1, "method": "near_knn(near)", "3b": 2, "local": 2, "alt": 0, "why": None},
        {"k": "tally", "page": 1, "method": "near_knn(gap)", "3b": 1, "local": 0, "alt": 1, "why": None},
        {"k": "why", "page": 1, "method": "near_knn", "why": "nopack"},        # 另一进程记的原因，按（页，方法）并回
        {"k": "tally", "page": 3, "method": "book_knn", "3b": 0, "local": 2, "alt": 0, "why": "nomodel"},
    ]
    t.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    s = E.summarize_trace(t)
    rr = s["methods"]["rr_shape"]
    assert (rr["cells"], rr["3b"], rr["local"], rr["untriggered"], rr["mismatch"], rr["alt"]) == (10, 3, 7, 1, 4, 2)
    assert rr["local_share"] == 0.7
    nk = s["methods"]["near_knn"]                                          # near／gap 两段并成 near_knn；page 1 的 local 归 nopack
    assert (nk["cells"], nk["3b"], nk["nopack"], nk["alt"], nk["untriggered"]) == (6, 3, 2, 1, 0)
    assert s["methods"]["book_knn"]["nomodel"] == 2
    assert s["cells"] == 10 + 6 + 2 and s["from_3b"] == 6 and s["by_why"]["mismatch"] == 4
    assert E.summarize_trace(tmp_path / "none.jsonl")["local_share"] is None      # 没追踪文件＝不假装 0


def test_missing_from_products(tmp_path):
    _page(tmp_path, "p0001.json", [_c(1), _c(2, ev={"patch_missing": ["rr_shape", "near_knn"]}), _c(3, ev={"patch_missing": ["rr_shape"]}), _c(4)])
    m = E.missing_from_products(tmp_path)
    assert (m["cells"], m["missing_cells"], m["missing_rate"]) == (4, 2, 0.5)
    assert m["by_method"] == {"rr_shape": 2, "near_knn": 1}


def test_d4_metrics_merge(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    _page(a, "p0001.json", [_c(1, ev={"rr_shape": {"char": "入"}})])
    _page(b, "p0001.json", [_c(1, ev={"rr_shape": {"char": "入"}})])
    t = tmp_path / "t.jsonl"
    t.write_text(json.dumps({"k": "tally", "page": 1, "method": "rr_shape", "3b": 1, "local": 0, "alt": 0, "why": None}) + "\n", encoding="utf-8")
    m = E.d4_metrics([a], [b], t)
    assert m["d4_ev_agree_rate"] == 1.0 and m["d4_ev_method_agree_rate"] == 1.0 and m["d4_ev_local_share"] == 0.0
    assert m["d4_ev_missing_rate"] == 0.0
    assert "d4_ev_agree_rate" not in E.d4_metrics([], [b], t)                # 没参照不出逐格一致


def test_trace_shim_writes_tally_and_why(tmp_path):
    """垫片：假 `open_guji_cv.steps.seed_admit_shapes` 模块，import 后三个函数被包住，追踪文件里有 tally 与 why。"""
    shim = Path(E.__file__).parent / "d4_trace"
    pkg = tmp_path / "fake" / "open_guji_cv" / "steps"
    pkg.mkdir(parents=True)
    (tmp_path / "fake" / "open_guji_cv" / "__init__.py").write_text("")
    (pkg / "__init__.py").write_text("")
    (pkg / "seed_admit_shapes.py").write_text(
        "def _gd_near(ctx, page, method):\n    return None\n"
        "def _near_from_3b(ctx, page, method, model_path, by_pair=False, use_gd=True):\n"
        "    ctx.product('glyph_near', page)\n    return {}\n"
        "def _near_by_model_from_3b(ctx, page, method, use_gd=True):\n    return {}\n"
        "def _log_tally(ctx, page, method, tally):\n    ctx.log('x')\n", encoding="utf-8")
    trace = tmp_path / "trace.jsonl"
    code = (
        "from open_guji_cv.steps import seed_admit_shapes as m\n"
        "class Ctx:\n    log=staticmethod(lambda s: None)\n"
        "    def product(self, k, p): raise FileNotFoundError\n"
        "c=Ctx()\nassert m._near_from_3b(c, 5, 'rr_shape', 'x.json') == {}\n"
        "m._log_tally(c, 5, 'rr_shape', {'3b': 0, 'local': 2, 'alt': 0})\n")
    env = {**os.environ, "GUJI_D4_TRACE": str(trace), "PYTHONPATH": os.pathsep.join([str(shim), str(tmp_path / "fake")])}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]
    recs = [json.loads(x) for x in trace.read_text(encoding="utf-8").splitlines()]
    assert {x["k"] for x in recs} == {"tally", "why"}
    assert [x for x in recs if x["k"] == "tally"][0]["why"] == "nopack"
    assert E.summarize_trace(trace)["methods"]["rr_shape"]["nopack"] == 2
    # 没设环境变量：垫片什么都不做
    r2 = subprocess.run([sys.executable, "-c", "import sys; assert not any(type(f).__name__=='_Finder' and type(f).__module__!='_virtualenv' for f in sys.meta_path)"],
                        env={k: v for k, v in env.items() if k != "GUJI_D4_TRACE"}, capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr[-300:]


# ---------------------------------------------------------------- group_score
GROUPS = {"rr": {"name": "入人八", "kind": "near_form", "members": frozenset("人入八")},
          "jys": {"name": "己已巳", "kind": "near_form", "members": frozenset("己已巳")},
          "zz": {"name": "无数据", "kind": "variant", "members": frozenset("甲乙")}}


def test_score_groups_outcomes_and_wrong_admit_split():
    cells = [dict(id="a", char="入", admit=True), dict(id="b", char="人", admit=True), dict(id="c", char="管", admit=True),
             dict(id="d", char="八", admit=False), dict(id="e", char="人", admit=False), dict(id="f", char="入", admit=True, channel="human"),
             dict(id="g", char="己", admit=True), dict(id="h", char=None, admit=False)]
    labels = {"a": {"shape": "入"}, "b": {"shape": "入"}, "c": {"shape": "入"}, "d": {"shape": "八"}, "e": {"shape": "入"},
              "f": {"shape": "入"}, "g": {"reading": "已", "shape": "己"}, "h": {"shape": "人"}, "gone": {"shape": "人"}}
    r = G.score_groups(cells, labels, GROUPS)
    rr, jys = r["by_group"]["rr"], r["by_group"]["jys"]
    assert (rr["n"], rr["放对"], rr["放错字"], rr["wrong_admit"], rr["drift"]) == (5, 1, 1, 1, 1)   # b 组内混淆；c 管→组外＝drift
    assert (rr["拦住·首选对"], rr["拦住·首选错"], rr["absent"]) == (1, 2, 1)                  # d 对；e、h(无首选) 错；gone 不在产物
    assert rr["abstain_rate"] == round(3 / 5, 4) and rr["top1_ok_rate"] == round(2 / 5, 4)
    assert (jys["n"], jys["wrong_admit"]) == (1, 1)                    # 己已巳按文意：reading 已，机器放 己 → 组内混淆（不折叠）
    assert r["no_data"] == ["zz"] and r["small_n"] == ["jys", "rr"]
    t = G.totals(r["by_group"])
    assert t["wrong_admit"] == 2 and t["drift"] == 1 and t["group_cells"] == 6


def test_score_groups_variant_is_not_wrong():
    g = {"v": {"name": "v", "kind": "variant", "members": frozenset("甲乙")}}
    r = G.score_groups([dict(id="a", char="乙", admit=True)], {"a": {"shape": "甲"}}, g, is_var=lambda x, y: {x, y} == {"甲", "乙"})
    assert r["by_group"]["v"]["放成异体"] == 1 and r["by_group"]["v"]["wrong_admit"] == 0
    assert r["by_group"]["v"]["top1_ok_rate"] == 1.0 and r["by_group"]["v"]["top1_exact_rate"] == 0.0


def test_load_labels_filters(tmp_path):
    p = tmp_path / "u.jsonl"
    rows = [{"id": "vol01:1:1:1", "book": "vol01", "kind": "shape", "form": "入"}, {"id": "vol01:1:1:1", "book": "vol01", "kind": "reading", "form": "人"},
            {"id": "vol02:1:1:1", "book": "vol02", "kind": "shape", "form": "八"}, {"id": "vol01:1:1:2", "book": "vol01", "kind": "cut", "form": None},
            {"id": "vol01:1:1:3", "book": "vol01", "kind": "shape", "form": None}]
    p.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")
    assert G.load_labels(p, ["vol01"]) == {"vol01:1:1:1": {"shape": "入", "reading": "人"}}
    assert set(G.load_labels(p)) == {"vol01:1:1:1", "vol02:1:1:1"}
    assert G.load_labels(tmp_path / "none.jsonl") == {}


def test_decide_groups_bench_registered_and_scores(tmp_path):
    from open_guji_cv.eval import bench as B
    spec = B.get("decide-groups")
    assert spec.primary == "wrong_admit" and spec.gold_rel("96mid1ogzk") == "decide-bench/small"
    ds = tmp_path / "ds"
    (ds / "char-groups/labels").mkdir(parents=True)
    (ds / "char-groups/labels/unified.jsonl").write_text(
        json.dumps({"id": "vol01:1:1:1", "book": "vol01", "kind": "shape", "form": "入"}) + "\n", encoding="utf-8")
    root = tmp_path / "exp" / "vol01"
    _page(root, "p0001.json", [{"id": "vol01:1:1:1", "char": "人", "admit": True, "channel": "x"}])
    rows = tmp_path / "bench-A.jsonl"      # 锚定行：金标入、机器放成人（组内混淆）；另一行金标管、机器放總（组外）
    rows.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"id": "w:vol01:1:1:1", "truth": "入", "algo": "人", "outcome": "放错字", "rule": "admit:x"},
        {"id": "w:vol01:1:1:2", "truth": "八", "algo": "八", "outcome": "放对", "rule": "admit:x"},
        {"id": "w:vol01:1:1:3", "truth": "入", "algo": None, "outcome": "缺格", "rule": None}]), encoding="utf-8")
    pred = tmp_path / "runs.json"
    pred.write_text(json.dumps({"roots": [str(root)], "anchored": [str(rows)]}), encoding="utf-8")
    r = spec.score(B.BenchCtx("96mid1ogzk", ["vol01"], tmp_path, {"dataset": str(ds)}), pred)
    assert r.metrics["wrong_admit"] == 1 and r.metrics["gold_cells"] == 2 and r.metrics["by_group"]["rr"]["n"] == 2
    assert r.metrics["unified_labelled"] == 1 and r.metrics["unified_judged"] >= 0
    assert r.items[0]["ok"] is not None


def test_decide_d4_arg_validated():
    from open_guji_cv.eval.benches import decide as D
    from open_guji_cv.eval.bench import BenchCtx
    with pytest.raises(ValueError):
        D._d4(BenchCtx("b", [], Path("."), {}, args={"d4": "bad"}))
    assert D._d4(BenchCtx("b", [], Path("."), {}, args={"d4": "compare"})) == "compare"
    assert D._d4(BenchCtx("b", [], Path("."), {})) == ""
    env = D._d4_env(BenchCtx("b", [], Path("/w"), {}))
    assert env["GUJI_D4_TRACE"] == "/w/d4-trace.jsonl" and "d4_trace" in env["PYTHONPATH"]


def test_group_pages_picks_most_group_cells_deterministically(tmp_path):
    """decide-groups 抽样：组内格最多的 N 页（格数降序、页号升序），只认本书本册，结果按页号排好。"""
    import json
    src = open("open_guji_cv/eval/decide_bench/run.py", encoding="utf-8").read()
    ns: dict = {}
    start = src.index("def _group_pages")
    end = src.index("_vn = lambda")
    exec("import json\nfrom pathlib import Path\n"
         "from open_guji_cv.eval.decide_bench.guards_check import pinned_pages as _pinned_pages\n" + src[start:end], ns)
    from open_guji_cv.groups.registry import FLOW_GROUPS
    ch = sorted({c for g in FLOW_GROUPS.values() for c in g.members})[0]
    rows = [("w", "1", 5, ch)] * 3 + [("w", "1", 2, ch)] * 3 + [("w", "1", 9, ch)] + [("w", "2", 1, ch)] * 5 + [("w", "1", 7, "非")] * 4
    (tmp_path / "items.jsonl").write_text("".join(json.dumps(
        {"anchor": {"ws": w, "book": b, "page": p}, "expected": {"char": c}}) + "\n" for w, b, p, c in rows), encoding="utf-8")
    assert ns["_group_pages"](tmp_path, "w", "1", 2) == [2, 5]          # 5、2 各 3 格并列→页号小的先；9 只 1 格
    assert ns["_group_pages"](tmp_path, "w", "1", 10) == [2, 5, 9]      # 7 页没有组内字、别的册不算
