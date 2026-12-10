"""benchmark 统一接口（eval/bench.py）：登记、金标定位、护栏、翻转清单、结果落盘。自造数据。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from open_guji_cv.eval import bench as B


def _spec(**kw):
    def run(ctx):
        return ctx.work

    def score(ctx, pred):
        items = json.loads((pred / "items.json").read_text(encoding="utf-8"))
        acc = sum(x["ok"] for x in items) / len(items)
        return B.BenchResult("t", ctx.book, ctx.vols, {"acc": acc, "bad": len(items) - sum(x["ok"] for x in items)},
                             "acc", items=items)
    d = dict(id="t", title="t", steps=("s",), owner="CV0", gold="x/y", needs=("gold",), primary="acc",
             run=run, score=score)
    d.update(kw)
    return B.BenchSpec(**d)


def _ctx(tmp_path, items):
    w = tmp_path / "w"
    w.mkdir(exist_ok=True)
    (w / "items.json").write_text(json.dumps(items), encoding="utf-8")
    return B.BenchCtx("bk", ["01"], w, {}, env={"cv": "x"})


def test_spec_validates_needs_and_mode():
    with pytest.raises(ValueError):
        _spec(needs=("gold", "nope"))
    with pytest.raises(ValueError):
        _spec(mode="other")


def test_gold_rel_forms():
    assert _spec(gold="cut/").gold_rel("bk") == "cut/bk"
    s = _spec(gold={"bk": "a/b", "bv": {"01": "c/01", "02": "c/02"}})
    assert s.gold_rel("bk") == "a/b" and s.gold_rel("bv", "02") == "c/02" and s.gold_rel("bv") == "c/01"
    assert s.gold_rel("zz") is None and s.gold_books() == ["bk", "bv"]
    assert _spec().gold_books() is None


def test_guards_and_status(tmp_path):
    s = _spec(guards=(B.Guard("bad", "max", 0), B.Guard("missing", "max", 0)))
    r = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": True}, {"id": 2, "ok": False}]))
    assert r.status == "regressed" and r.n == 2
    st = {g["metric"]: g["status"] for g in r.guards}
    assert st == {"bad": "regressed", "missing": "unverified"}
    r = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": True}]))
    assert r.status == "ok"


def test_against_flips_and_self_zero(tmp_path):
    s = _spec(guards=(B.Guard("flip_worse", "max", 0),))
    before = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": True}, {"id": 2, "ok": False}, {"id": 3, "ok": True}]))
    out = B.write_result(tmp_path / "r0", before)
    assert json.loads((out / "result.json").read_text(encoding="utf-8"))["schema"] == B.SCHEMA
    same = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": True}, {"id": 2, "ok": False}, {"id": 3, "ok": True}]), against=out)
    assert same.against["worse"] == same.against["better"] == 0 and same.status == "ok"
    now = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": False}, {"id": 2, "ok": True}, {"id": 3, "ok": True}]), against=out)
    assert now.metrics["flip_worse"] == 1 and now.metrics["flip_better"] == 1 and now.status == "regressed"
    rep = (B.write_result(tmp_path / "r1", now) / "report.md").read_text(encoding="utf-8")
    assert "变坏 1" in rep


def test_registry_has_samples_and_suites():
    ids = [s.id for s in B.all_specs()]
    assert {"cut-2d", "decide"} <= set(ids)
    assert "cut-2d" in [s.id for s in B.expand(["@cut"])]
    with pytest.raises(KeyError):
        B.get("nope")
    with pytest.raises(KeyError):
        B.expand(["@nope"])
    for s in B.all_specs():
        assert s.owner and (s.deprecated or (s.primary and s.steps))     # deprecated 的只留理由，不跑


def test_decide_score(tmp_path):
    from open_guji_cv.eval.benches import decide
    p = tmp_path / "a.jsonl"
    rows = [{"id": "a", "outcome": "放对"}, {"id": "b", "outcome": "放错字"}, {"id": "c", "outcome": "拦住·首选对"},
            {"id": "d", "outcome": "拦住·首选错"}]
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    (tmp_path / "decide-bench" / "small").mkdir(parents=True)
    (tmp_path / "decide-bench" / "small" / "bench.yaml").write_text("books:\n- {ws: bk, vol: '01'}\n", encoding="utf-8")
    ctx = B.BenchCtx("bk", [], tmp_path, {"dataset": str(tmp_path)})
    r = decide.score(ctx, p)
    assert r.metrics["wrong_admit"] == 1 and r.metrics["admit_rate"] == 0.5 and r.metrics["review_top1_ok"] == 0.5
    assert r.metrics["missing_rate"] == 0.0
    assert [x["ok"] for x in r.items] == [True, False, True, False] and r.vols == ["01"]
    r = B.apply_guards(B.get("decide"), r)
    assert r.status == "regressed"


def test_flip_guard_na_without_against_and_cmp_skip(tmp_path):
    s = _spec(guards=(B.Guard("flip_worse", "max", 0), B.Guard("nope", "max", 0)))
    r = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": True}]))
    st = {g["metric"]: g["status"] for g in r.guards}
    assert st == {"flip_worse": "n/a", "nope": "unverified"}
    out = B.write_result(tmp_path / "r0", r)
    now = B.execute(s, _ctx(tmp_path, [{"id": 1, "ok": False, "cmp_skip": True}]), against=out)
    assert now.against["worse"] == 0


def test_registry_doc_lists_every_bench_id():
    """doc/bench登记表.md 的「bench id」列要列全登记了、未 deprecated 的 bench（CV0 11-28）。"""
    import re
    from pathlib import Path
    doc = (Path(__file__).resolve().parents[2] / "doc" / "bench登记表.md").read_text(encoding="utf-8")
    # 只读第一张表（登记表本身）；文末「口径变更」等别的表各有各的列
    rows, started = [], False
    for ln in doc.splitlines():
        if ln.startswith("| ") and " bench id " in ln.split("|"):
            started = True
        if started:
            if not ln.startswith("|"):
                break
            if ln.startswith("| "):
                rows.append(ln.split("|"))
    col = rows[0].index(" bench id ")
    listed = {x for r in rows[1:] for x in re.findall(r"`([^`]+)`", r[col])}
    live = {s.id for s in B.all_specs() if not s.deprecated}
    assert not live - listed, f"登记表「bench id」列漏了: {sorted(live - listed)}"
    assert not listed - {s.id for s in B.all_specs()}, f"登记表写了没登记的 bench: {sorted(listed - {s.id for s in B.all_specs()})}"


def test_needs_accepts_bench5b():
    from open_guji_cv.eval import bench as B
    B.BenchSpec(id="t-5b", title="t", steps=("glyph_match",), owner="CV3", gold="x", needs=("bench5b",),
                primary="acc", run=lambda c: c.work, score=lambda c, p: None)


def test_dataset_guards_applied_by_framework(tmp_path):
    """dataset guards/*.yaml 按 bench＋书登记的护栏由 execute 统一判，且只判一次（CV3 提议，11-28）。"""
    ds = tmp_path / "ds"
    (ds / "guards").mkdir(parents=True)
    (ds / "guards" / "t.yaml").write_text(
        "guards:\n  - {bench: t, ws: bk, metric: bad, dir: max, limit: 0}\n"
        "  - {bench: t, ws: other, metric: bad, dir: max, limit: 99}\n", encoding="utf-8")
    ctx = _ctx(tmp_path, [{"id": 1, "ok": True}, {"id": 2, "ok": False}])
    ctx.res["dataset"] = str(ds)
    r = B.execute(_spec(), ctx)
    dg = [g for g in r.guards if g.get("src") == "dataset guards"]
    assert len(dg) == 1 and dg[0]["status"] == "regressed" and r.status == "regressed"
    B.apply_dataset_guards(r, ctx)
    assert len([g for g in r.guards if g.get("src") == "dataset guards"]) == 1


def test_cost_per_book():
    s = _spec(cost={"qtw": "heavy", "default": "light"})
    assert s.cost_of("qtw") == "heavy" and s.cost_of("siku") == "light" and s.cost_of() == "heavy"
    assert _spec().cost_of("x") == "light"
    with pytest.raises(ValueError):
        _spec(cost={"qtw": "slow"})


def _spec_m(metrics, primary="acc", n=None, **kw):
    def score(ctx, pred):
        return B.BenchResult("t", ctx.book, ctx.vols, dict(metrics), primary, n=n if n is not None else 10)
    return _spec(score=score, primary=primary, **kw)


def test_trust_check_primary_none_fails(tmp_path):
    r = B.execute(_spec_m({"acc": None}), _ctx(tmp_path, []))
    assert r.status == "failed" and "主指标 acc 没出数" in r.reason and r.trust["ok"] is False
    r = B.execute(_spec_m({"acc": None}, primary_none_ok="无坏样本时无定义"), _ctx(tmp_path, []))
    assert r.status == "ok" and r.trust["ok"]


def test_trust_check_zero_samples(tmp_path):
    r = B.execute(_spec_m({"acc": None}, n=0, primary_none_ok="x"), _ctx(tmp_path, []))
    assert r.status == "failed" and "0 个样本" in r.reason
    r = B.execute(_spec_m({"acc": 619}, n=0), _ctx(tmp_path, []))   # 有数没报 n 的不算
    assert r.status == "ok"


def test_trust_check_missing_rate(tmp_path):
    # 汉书 cut-2e-frame：246 格全缺，iou90 0.0 不许当 ok
    r = B.execute(_spec_m({"acc": 0.0, "missing": 246}, n=246), _ctx(tmp_path, []))
    assert r.status == "failed" and "缺样本率 100.00%" in r.reason and r.metrics["missing_rate"] == 1.0
    r = B.execute(_spec_m({"acc": 0.9, "missing": 2}, n=150), _ctx(tmp_path, []))
    assert r.status == "ok" and r.metrics["missing_rate"] == round(2 / 150, 4)
    r = B.execute(_spec_m({"acc": 0.9, "missing_rate": 0.3}), _ctx(tmp_path, []))
    assert r.status == "failed"
    r = B.execute(_spec_m({"acc": 0.9, "missing_rate": 0.3}, max_missing=None), _ctx(tmp_path, []))
    assert r.status == "ok"
    assert r.to_json()["trust"]["max_missing"] is None


def test_trust_check_keeps_regressed_reason(tmp_path):
    s = _spec_m({"acc": 0.5, "bad": 3, "missing": 9}, n=10, guards=(B.Guard("bad", "max", 0),))
    r = B.execute(s, _ctx(tmp_path, []))
    assert r.status == "failed" and "原 regressed" in r.reason


def test_real_params_reads_book_config(tmp_path):
    """bench 按书真实配置取参数（不写死）：册配置 params 盖 Step 默认，--params 再盖册配置。"""
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    (books / "01.yaml").write_text("id: '01'\nraw_dir: raw\nparams:\n  glyph_match:\n    knn_k: 7\n", encoding="utf-8")
    ctx = B.BenchCtx("bk", ["01"], tmp_path / "w", {"data": str(tmp_path / "data")})
    p = ctx.real_params("glyph_match")
    assert p.knn_k == 7 and p.knn_per_char == type(p)().knn_per_char
    ctx.params = {"glyph_match": {"knn_per_char": 1}}
    p = ctx.real_params("glyph_match", "01")
    assert (p.knn_k, p.knn_per_char) == (7, 1)


def test_real_kv_equals_resolve_params(tmp_path):
    """`eval/book_cfg` 的合并（不建对象）与生产 `resolve_params` 相等：同一份册配置＋运行覆盖，各 Step 建出的参数对象一样。"""
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.pipeline import pipeline_for, resolve_params
    from open_guji_cv.core.step import STEPS
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    (books / "01.yaml").write_text(
        "id: '01'\nraw_dir: raw\nnorm_stroke: 3\nparams:\n  glyph_match:\n    knn_k: 7\n    consensus_margin: null\n"
        "  cell_traits: {enabled: true, residue_touch: true}\n  column_warp: {tight_rule_band: true}\n", encoding="utf-8")
    ov = {"glyph_match": {"knn_per_char": 1}, "cell_shrink": {"speck_clean": {}}, "near_knn_pick": "vote"}   # 末项是 bench 自己的平铺旋钮
    ctx = B.BenchCtx("bk", [], tmp_path / "w", {"data": str(tmp_path / "data")}, params=ov)
    book = load_book("01", books)
    want = resolve_params(pipeline_for(book), book, {k: v for k, v in ov.items() if k in STEPS})
    for sid in ("glyph_match", "cell_traits", "cell_shrink", "column_band", "column_warp", "row_segment"):
        exp = want.get(sid) or STEPS[sid].spec.params()
        if sid == "glyph_match":                      # 册级 norm_stroke 并进参数（同 run_page）
            exp = exp.model_copy(update={"norm_stroke": 3})
        assert ctx.real_params(sid) == exp, sid
        assert STEPS[sid].spec.params(**ctx.real_kv(sid)) == exp, sid
    assert ctx.config_src() == "book:bk/01"           # vols 为空：取 books/ 里第一册
    assert "db_path" not in ctx.real_kv("glyph_match")


def test_real_params_missing_model_names_it(tmp_path):
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    (books / "01.yaml").write_text("id: '01'\nraw_dir: raw\nparams:\n  glyph_match:\n    sim_model: {path: models/nope/model.pt}\n",
                                   encoding="utf-8")
    ctx = B.BenchCtx("bk", ["01"], tmp_path / "w", {"data": str(tmp_path / "data")})
    assert ctx.real_kv("glyph_match")["sim_model"]["path"] == "models/nope/model.pt"      # 读名字不要文件在
    with pytest.raises(FileNotFoundError, match="models/nope/model.pt"):
        ctx.real_params("glyph_match")


def test_needs_config_without_books_fails(tmp_path):
    """要书配置的 bench 没拿到 books/ 不许按 Step 缺省代跑（殿本 read-3a-e2e config_src=step-default，11-30）。"""
    ran = []
    s = _spec(needs=("gold", "config"), run=lambda ctx: ran.append(1))
    r = B.execute(s, B.BenchCtx("bk", ["01"], tmp_path / "w", {}))
    assert r.status == "failed" and "没取到书配置" in r.reason and not ran


def test_config_vol_follows_aliases(tmp_path):
    from open_guji_cv.eval.book_cfg import config_vol
    books = tmp_path / "books"
    books.mkdir()
    (books / "01.yaml").write_text("id: '01'\nraw_dir: raw\n", encoding="utf-8")
    (books / "02.yaml").write_text("id: '02'\nraw_dir: raw\naliases: [vol02]\n", encoding="utf-8")
    assert config_vol(books, ["vol02"]) == "02"
    assert config_vol(books, ["02"]) == "02"
    assert config_vol(books, ["zz"]) == "01"


def test_frozen_config_drift_recorded(tmp_path):
    """冻结包打包时 vs 现在，书层显式写的参数变了 → env.frozen_config_drift 点名册与步（CV0 12-01，汉书 vline_track
    书层关后 after-layout 冻结包仍是开着的版面）；cv 缺省变了、书层没写的字段不算；只记不判 failed。"""
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.engine import param_parts
    from open_guji_cv.core.step import STEPS
    sp = STEPS["glyph_match"].spec
    d0 = param_parts(sp.params(knn_k=7), sp.soft_params, sp.path_params)
    old = {k: [h] for k, h in d0.items()}
    old["knn_per_char"] = ["stale-default"]                 # 打包时缺省不同、书层没写：不算
    fz = tmp_path / "frozen"
    fz.mkdir()
    (fz / "abc.json").write_text(json.dumps({"fingerprint": "abc", "pages": [{"vol": "01", "page": 3}],
                                             "sources": {"01": {"param_parts": {"glyph_match": old, "nope_step": {"x": ["y"]}}}}}),
                                 encoding="utf-8")
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    y = books / "01.yaml"
    y.write_text("id: '01'\nraw_dir: raw\nparams:\n  glyph_match: {knn_k: 7}\n", encoding="utf-8")
    w = tmp_path / "w"
    w.mkdir()
    (w / "items.json").write_text(json.dumps([{"id": 1, "ok": True}]), encoding="utf-8")
    res = {"data": str(tmp_path / "data"), "frozen": str(fz)}
    s = _spec(needs=("gold", "config"))
    r = B.execute(s, B.BenchCtx("bk", ["01"], w, res))
    assert r.status == "ok" and "frozen_config_drift" not in r.env
    y.write_text("id: '01'\nraw_dir: raw\nparams:\n  glyph_match: {knn_k: 9}\n", encoding="utf-8")
    r = B.execute(s, B.BenchCtx("bk", ["01"], w, res))
    assert r.status == "ok" and r.env["frozen_config_drift"] == {"01": ["glyph_match"]}
    r = B.execute(_spec(), B.BenchCtx("bk", ["01"], w, res))          # 不要书配置的 bench 不查
    assert "frozen_config_drift" not in r.env
    (fz / "abc.json").write_text(json.dumps({"fingerprint": "abc", "pages": [{"vol": "01", "page": 3}],
                                             "steps": {"glyph_match": {"params_hash": ["zz"]}}}), encoding="utf-8")
    r = B.execute(s, B.BenchCtx("bk", ["01"], w, res))               # 旧包没记 param_parts：不报
    assert "frozen_config_drift" not in r.env

def test_trust_check_human_leak(tmp_path):
    """被评产物吃过同批人裁（metrics.human_leak>0）→ failed（CV0 12-01，CV4 定字评测 vis_ruling 读人判裁定）。"""
    r = B.execute(_spec_m({"acc": 0.99, "human_leak": 3}, n=10), _ctx(tmp_path, []))
    assert r.status == "failed" and "人裁泄漏 3 格" in r.reason
    r = B.execute(_spec_m({"acc": 0.99, "human_leak": 0}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok"


def test_trust_check_corpus_drift_warn(tmp_path, monkeypatch):
    """起跑设了 GUJI_CORPUS_DRIFT=warn → failed（CV0 12-04，总管定：bench 不用 warn 绕 CorpusDrift）。"""
    monkeypatch.setenv("GUJI_CORPUS_DRIFT", "warn")
    r = B.execute(_spec_m({"acc": 0.99}, n=10), _ctx(tmp_path, []))
    assert r.status == "failed" and "GUJI_CORPUS_DRIFT=warn" in r.reason and r.env["corpus_drift_warn"] is True
    monkeypatch.delenv("GUJI_CORPUS_DRIFT")
    r = B.execute(_spec_m({"acc": 0.99}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok" and "corpus_drift_warn" not in r.env


def test_bench_sources_no_drift_warn_default():
    """bench 代码不许缺省设 GUJI_CORPUS_DRIFT=warn（CV0 12-04）。"""
    root = Path(B.__file__).resolve().parent
    bad = [str(p.relative_to(root)) for p in root.rglob("*.py")
           if p.name != "bench.py" and "GUJI_CORPUS_DRIFT" in p.read_text(encoding="utf-8")]
    assert not bad, bad


def test_trust_check_fallback(tmp_path):
    """本步没出产物、读快照旧产物顶替（metrics.fallback_cells>0）→ failed（CV0 12-02）。"""
    r = B.execute(_spec_m({"acc": 0.99, "fallback_cells": 5}, n=10), _ctx(tmp_path, []))
    assert r.status == "failed" and "回退旧产物 5 格" in r.reason
    r = B.execute(_spec_m({"acc": 0.99, "fallback_cells": 0}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok"


def test_trust_check_uid_gap(tmp_path):
    """身份账没覆盖现行切分（uid_gap_pages>0）且本次带 strict_uid → failed；没带 strict 只记不判（CV4 12-03）。"""
    r = B.execute(_spec_m({"acc": 0.99, "uid_gap_pages": 4, "uid_gap_strict": True}, n=10), _ctx(tmp_path, []))
    assert r.status == "failed" and "身份账没覆盖现行切分 4 页" in r.reason
    r = B.execute(_spec_m({"acc": 0.99, "uid_gap_pages": 4, "uid_gap_strict": False}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok"
    r = B.execute(_spec_m({"acc": 0.99, "uid_gap_pages": 0, "uid_gap_strict": True}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok"


def test_score_rev_in_env(tmp_path):
    """计分口径版本写进结果 env（manager 自动升基线时比，GM2 12-01）。"""
    r = B.execute(_spec(), _ctx(tmp_path, [{"id": 1, "ok": True}]))
    assert r.env["score_rev"] == 1
    r = B.execute(_spec(score_rev=2), _ctx(tmp_path, [{"id": 1, "ok": True}]))
    assert r.env["score_rev"] == 2 and r.to_json()["env"]["score_rev"] == 2


def test_trust_check_uid_gone_ruled(tmp_path):
    """bench 副本两段走：旧 u 接不上又挂裁定（uid_gone_ruled>0）→ failed，不分 strict；gone 没挂裁定只记数（CV0 12-03）。"""
    r = B.execute(_spec_m({"acc": 0.99, "uid_gone_ruled": 2, "uid_gone_cells": 80,
                           "uid_gone_ruled_cells": [{"u": 11748, "page": 11}]}, n=10), _ctx(tmp_path, []))
    assert r.status == "failed" and "身份账接不上的裁定 2 格" in r.reason and "u11748(p11)" in r.reason
    r = B.execute(_spec_m({"acc": 0.99, "uid_gone_ruled": 0, "uid_gone_cells": 80, "uid_new_cells": 2}, n=10), _ctx(tmp_path, []))
    assert r.status == "ok"


def _uid_row(id_, page, lineage, src="advance"):
    return {"id": id_, "page": page, "src": src, "lineage": lineage}


def test_uid_two_stage_gone_ruled_reported(tmp_path):
    """旧 u 挂了裁定、换切法后 advance 接不上 → 必须报成缺口（uid_gone_ruled）；没挂裁定的 gone、新号不算缺口。"""
    from open_guji_cv.eval.decide_bench.uid_cover import advance_delta, ruled_refs
    from open_guji_cv.eval.benches.decide import uid_gone_metrics
    before = [_uid_row("a", 11, [], src="init")]
    after = before + [_uid_row("b", 11, [{"u": 100, "gone": True}, {"u": 101, "gone": True}, {"u": 900, "new": True}]),
                      _uid_row("c", 11, [{"u": 102, "gone": True}], src="alt-view"),        # 别名行不算
                      _uid_row("d", 12, [{"u": 101, "revived": True}])]                     # 别页配回的不算 gone
    d = advance_delta(before, after)
    assert d == {"gone": {100: 11}, "new": {900: 11}}
    fb = tmp_path / "feedback"
    (fb / "events").mkdir(parents=True)
    (fb / "uid").mkdir()
    (fb / "events" / "H-web.jsonl").write_text(json.dumps({"kind": "human", "payload": {"u": 100, "v": "未"}}) + "\n", encoding="utf-8")
    (fb / "uid" / "1.jsonl").write_text(json.dumps({"u": 100}) + "\n", encoding="utf-8")    # 账自己不算裁定
    refs = ruled_refs(fb, d["gone"])
    assert refs == {100: ["events/H-web.jsonl"]}
    w = tmp_path / "work"
    (w / "small").mkdir(parents=True)
    (w / "small" / "uid_gone-bench.json").write_text(json.dumps(
        {"ws/1/A": {"gone": 1, "new": 1, "ruled": [{"u": 100, "page": 11, "refs": refs[100]}]}}), encoding="utf-8")
    m = uid_gone_metrics(w)
    assert m["uid_gone_ruled"] == 1 and m["uid_gone_cells"] == 1 and m["uid_new_cells"] == 1
    assert m["uid_gone_ruled_cells"][0]["vol"] == "ws/1/A"
    assert uid_gone_metrics(tmp_path / "nowhere") == {}


def test_ruled_refs_filters_by_volume(tmp_path):
    """u 按册独立计数（脉经 1、2 册号大面积重叠）：传 vol 时别册的裁定不算这册 u 的裁定（脉经 12-04 u11884 假阳性）。"""
    from open_guji_cv.eval.decide_bench.uid_cover import ruled_refs
    fb = tmp_path / "feedback"
    (fb / "notes").mkdir(parents=True)
    (fb / "events").mkdir()
    (fb / "uid").mkdir()
    (fb / "notes" / "1.jsonl").write_text(json.dumps({"book": "1", "u": 7, "cell": "3:1:1"}) + "\n", encoding="utf-8")
    (fb / "notes" / "2.jsonl").write_text(json.dumps({"book": "2", "u": 7, "cell": "50:1:19a"}) + "\n", encoding="utf-8")
    (fb / "events" / "keyed.jsonl").write_text(                              # 靠 key 第一段认册
        json.dumps({"key": "2:19:3:15", "evidence": {"u": 7}}) + "\n" + json.dumps({"key": "1:19:3:15", "evidence": {"u": 7}}) + "\n",
        encoding="utf-8")
    (fb / "events" / "unknown.jsonl").write_text(json.dumps({"payload": {"u": 7}}) + "\n", encoding="utf-8")   # 看不出册：保守留着
    assert ruled_refs(fb, [7], vol="1") == {7: ["events/keyed.jsonl", "events/unknown.jsonl", "notes/1.jsonl"]}
    assert ruled_refs(fb, [7], vol="2") == {7: ["events/keyed.jsonl", "events/unknown.jsonl", "notes/2.jsonl"]}
    assert set(ruled_refs(fb, [7])[7]) == {"events/keyed.jsonl", "events/unknown.jsonl", "notes/1.jsonl", "notes/2.jsonl"}   # 不传 vol 照旧


def test_ruled_refs_reads_cell_vol_when_no_book_fields(tmp_path):
    """ctx_ruling 只带 payload.cell＝「册:页:列:格」、没有 book／vol／key：按 cell 第一段认册（殿本 12-10：44 册裁定误挂 01 册）。"""
    from open_guji_cv.eval.decide_bench.uid_cover import ruled_refs
    fb = tmp_path / "feedback"
    (fb / "rulings").mkdir(parents=True)
    (fb / "rulings" / "llm.jsonl").write_text(
        json.dumps({"kind": "ctx_ruling", "payload": {"cell": "44:212:9:12", "u": 34217}}) + "\n", encoding="utf-8")
    assert ruled_refs(fb, [34217], vol="01") == {}
    assert ruled_refs(fb, [34217], vol="44") == {34217: ["rulings/llm.jsonl"]}
    (fb / "rulings" / "ev.jsonl").write_text(      # 事件把册放在 target.book／key（zm-ai-confirm 批）
        json.dumps({"kind": "confirm", "payload": {"u": 34218}, "target": {"book": "44", "key": "44:212:9:13"}}) + "\n", encoding="utf-8")
    assert ruled_refs(fb, [34218], vol="01") == {}
    assert ruled_refs(fb, [34218], vol="44") == {34218: ["rulings/ev.jsonl"]}
    (fb / "lists").mkdir()      # 待审单 `<册>.items.jsonl`：文件名第一段是册号，别册的整个文件丢掉
    (fb / "lists" / "44.items.jsonl").write_text(json.dumps({"cell": "212:9:12", "doc": {"u": 34219}}) + "\n", encoding="utf-8")
    assert ruled_refs(fb, [34219], vol="01") == {}
    assert ruled_refs(fb, [34219], vol="44") == {34219: ["lists/44.items.jsonl"]}


def test_bench_skip_in_run_is_skipped_not_raised(tmp_path):
    """run 抛 BenchSkip（缺一份输入、不是跑崩）：execute 写成 skipped、reason 带原文，不抛。"""
    def run(ctx):
        raise B.BenchSkip("缺 splits/testset.yaml")
    r = B.execute(_spec(run=run), _ctx(tmp_path, [{"id": 1, "ok": True}]))
    assert r.status == "skipped" and "splits/testset.yaml" in r.reason and r.n == 0
