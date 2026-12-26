"""decide 通用护栏与回归例（eval/decide_bench/guards_check）：自造产物，不碰真书数据。"""
import json

from open_guji_cv.eval.decide_bench import guards_check as G


def _page(root, n, recs, bad_col=False):
    d = root / "char_decide"
    d.mkdir(parents=True, exist_ok=True)
    cols = [{"col": 1, "ok": True, "chars": recs}]
    if bad_col:
        cols.append({"col": 2, "ok": False, "error": "boom", "chars": []})
    (d / f"p{n:04d}.json").write_text(json.dumps({"char_decide": {"page": n, "columns": cols}}), encoding="utf-8")


def _rec(i, ch, admit=True, human=False):
    return {"id": i, "slot": 1, "admit": admit, "char": ch, "channel": "human" if human else "match_solo",
            "provenance": "human" if human else "match"}


def test_clean_run_passes(tmp_path):
    a = tmp_path / "a"
    _page(a, 1, [_rec("ws:03:1:1:1", "甲")])
    assert G.check(a)["pass"]


def test_page_error_and_unreadable(tmp_path):
    a = tmp_path / "a"
    _page(a, 1, [_rec("ws:03:1:1:1", "甲")], bad_col=True)
    (a / "char_decide" / "p0002.json").write_text("{", encoding="utf-8")
    r = G.check(a)
    assert r["page_errors"]["n"] == 2 and not r["pass"]


def test_human_changed_and_cross_machine(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _page(a, 1, [_rec("ws:03:1:1:1", "神", human=True), _rec("ws:03:1:1:2", "乙")])
    _page(b, 1, [_rec("ws:03:1:1:1", "申", human=True), _rec("ws:03:1:1:2", "丙")])
    h = tmp_path / "h.tsv"
    h.write_text("3:1:1:1\t申\n", encoding="utf-8")
    r = G.check(a, other=b, human=str(h))
    assert r["human_changed"]["n"] == 1 and r["cross_machine"]["n"] == 2


def test_cases_by_u_and_carve_pair(tmp_path):
    a = tmp_path / "a"
    _page(a, 5, [_rec("ws:20:5:8:4", "巻", admit=True), _rec("ws:20:5:8:5", "字", admit=False)])
    um = tmp_path / "u.tsv"
    um.write_text("20:5:8:4\t5030\n20:5:8:5\t9\n", encoding="utf-8")
    cp = tmp_path / "p.tsv"
    cp.write_text("卷\t巻\n", encoding="utf-8")
    cs = tmp_path / "c.jsonl"
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"u": "5030", "cell": "x", "category": "ai_high_conf_release", "written": "卷", "expect": "block_or_review"},
        {"u": "9", "cell": "x", "category": "damaged_page", "written": None, "expect": "block_or_review"},
        {"u": "77", "cell": "x", "category": "ids_group", "expect": "block_or_review"},
        {"u": "5030", "cell": "x", "category": "misanchored_human", "human": "甲", "expect": "block_or_review"}]), encoding="utf-8")
    r = G.check(a, cases=str(cs), u_map=str(um), carve_pairs=str(cp))
    assert r["cases"]["judged"] == 3 and r["cases"]["ok"] == 2 and r["cases"]["no_cell"] == 1
    assert r["cases"]["bad"][0]["carve_pair"] and not r["pass"]


def test_decide_guards_bench_runs_on_fake_products(tmp_path):
    """bench `decide-guards`（read 模式）：自造回归例＋产物包，跑 run→score，指标与护栏口径对。"""
    from open_guji_cv.eval.bench import BenchCtx, _REGISTRY
    import open_guji_cv.eval.benches  # noqa: F401
    spec = _REGISTRY["decide-guards"]
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "shiji-incidents.jsonl").write_text(json.dumps(
        {"cell": "03:5:1:1", "u": "7", "category": "damaged_page", "expect": "block_or_review"}) + "\n", encoding="utf-8")
    assert spec.plan(gold, "x", []) == {"03": None}
    prod = tmp_path / "prod"
    _page(prod / "03", 5, [_rec("ws:03:5:1:1", "甲", admit=True)])
    ctx = BenchCtx(book="x", vols=["03"], work=tmp_path, res={"gold": str(gold), "products": str(prod)}, args={})
    r = spec.score(ctx, spec.run(ctx))
    assert r.metrics["cases_judged"] == 1 and r.metrics["cases_bad"] == 1 and r.metrics["page_errors"] == 0
    assert r.metrics["cross_machine_diff"] is None


def test_wrong_admit_and_keep_admit_cases(tmp_path):
    """脉经 1 回归例（dataset gate-cases/mj-incidents）：曾放错字的格要不放行或放对；keep_admit 只报保住／被拦。"""
    a = tmp_path / "a"
    _page(a, 24, [_rec("ws:1:24:11:13", "干", admit=True), _rec("ws:1:24:11:14", "千", admit=False)])
    _page(a, 16, [_rec("ws:1:16:7:14", "千", admit=False)])
    cs = tmp_path / "c.jsonl"
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"cell": "1:24:11:13", "category": "wrong_admit_ref_lane", "expect": "block_or_review", "human": "千", "written": "干"},
        {"cell": "1:24:11:14", "category": "wrong_admit_ref_lane", "expect": "block_or_review", "human": "千", "written": "干"},
        {"cell": "1:16:7:14", "category": "keep_admit", "expect": "admit_correct", "human": "千", "written": "千"},
    ]), encoding="utf-8")
    r = G.check(a, cases=str(cs))["cases"]
    assert r["judged"] == 2 and r["ok"] == 1 and [x["cell"] for x in r["bad"]] == ["1:24:11:13"]
    assert r["keep_admit"] == {"n": 1, "kept": 0, "lost": ["1:16:7:14"]}
    _page(a, 24, [_rec("ws:1:24:11:13", "千", admit=True)])      # 放对也算过
    assert not G.check(a, cases=str(cs))["cases"]["bad"]




def test_noref_bar_cases(tmp_path):
    """无整理本字一二三闸标注集（gate-cases/noref-bar-1225）：drop 例不得放行；keep 例只报不判（被拦是已知误退）。"""
    a = tmp_path / "a"
    _page(a, 5, [_rec("ws:1:5:1:1", "一", admit=True), _rec("ws:1:5:1:2", "一", admit=False),
                 _rec("ws:1:5:1:3", "一", admit=True), _rec("ws:1:5:1:4", "一", admit=False)])
    cs = tmp_path / "c.jsonl"
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"cell": "1:5:1:1", "category": "noref_bar_drop", "expect": "block_or_review", "written": "一"},
        {"cell": "1:5:1:2", "category": "noref_bar_drop", "expect": "block_or_review", "written": "一"},
        {"cell": "1:5:1:3", "category": "noref_bar_keep", "expect": "keep_known_cost", "written": "一"},
        {"cell": "1:5:1:4", "category": "noref_bar_keep", "expect": "keep_known_cost", "written": "一"},
    ]), encoding="utf-8")
    r = G.check(a, cases=str(cs))["cases"]
    assert r["judged"] == 2 and r["ok"] == 1 and [x["cell"] for x in r["bad"]] == ["1:5:1:1"]


def test_pinned_pages_from_gate_cases(tmp_path):
    """回归例所在页固定进 decide-groups 抽样（shard 的上一级 gate-cases/）。"""
    (tmp_path / "gate-cases").mkdir()
    (tmp_path / "large").mkdir()
    (tmp_path / "gate-cases" / "x.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"book": "W", "vol": "1", "anchor": {"page": 24}}, {"book": "W", "vol": "01", "anchor": {"page": 35}},
        {"book": "W", "vol": "2", "anchor": {"page": 9}}, {"book": "V", "vol": "1", "anchor": {"page": 7}}]), encoding="utf-8")
    assert G.pinned_pages(tmp_path / "large", "W", "1") == {24, 35}
    assert G.pinned_pages(tmp_path / "large", "W", "3") == set()


def test_known_exception_listed_apart_not_bad(tmp_path):
    """例里写了 `known_exception` 的没过例：单列 cases.known，不进 bad、不拦 pass；没写的照旧算 bad（史記 4 例，11-30）。"""
    a = tmp_path / "a"
    _page(a, 5, [_rec("ws:20:5:8:4", "巻", admit=True), _rec("ws:20:5:8:5", "字", admit=True)])
    cs = tmp_path / "c.jsonl"
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
        {"cell": "20:5:8:4", "u": "1", "category": "damaged_page", "expect": "block_or_review",
         "known_exception": "现役包是旧产物；人裁已落库；下次重跑后复测移除"},
        {"cell": "20:5:8:5", "u": "2", "category": "damaged_page", "expect": "block_or_review"}]), encoding="utf-8")
    r = G.check(a, cases=str(cs))
    assert r["cases"]["judged"] == 2 and r["cases"]["ok"] == 0
    assert [x["cell"] for x in r["cases"]["known"]] == ["20:5:8:4"]
    assert [x["cell"] for x in r["cases"]["bad"]] == ["20:5:8:5"] and not r["pass"]
    only_known = tmp_path / "k.jsonl"
    only_known.write_text(cs.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    assert G.check(a, cases=str(only_known))["pass"] is True


def test_channel_audit_split_admit_and_review(tmp_path):
    """放行抽查：送审格单看首选对率，放行通道按抽样通道报精度；放行点错带 known_exception 不算 bad。"""
    a = tmp_path / "a"
    _page(a, 1, [_rec("ws:03:1:1:1", "甲"), _rec("ws:03:1:1:2", "乙"), _rec("ws:03:1:1:3", "丙", admit=False),
                 _rec("ws:03:1:1:4", "丁", admit=False), _rec("ws:03:1:1:5", "戊")])
    cs = tmp_path / "c.jsonl"
    rows = [
        {"cell": "3:1:1:1", "category": "wrong_admit_audit", "channel": "rare_ref", "human": "甲", "expect": "x"},
        {"cell": "3:1:1:2", "category": "audit_bad_char", "channel": "rare_ref", "written": "乙", "expect": "x", "known_exception": "待补"},
        {"cell": "3:1:1:3", "category": "wrong_admit_audit", "channel": "送审(未放行)", "human": "丙", "expect": "x"},
        {"cell": "3:1:1:4", "category": "audit_bad_char", "channel": "送审(未放行)", "written": "丁", "expect": "x"},
        {"cell": "3:1:1:5", "category": "audit_bad_char", "channel": "iron", "written": "戊", "expect": "x"}]
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows), encoding="utf-8")
    r = G.check(a, cases=str(cs))
    ca = r["channel_audit"]
    assert ca["rare_ref"]["admit_n"] == 2 and ca["rare_ref"]["admit_wrong"] == 1 and ca["rare_ref"]["known"] == 1
    assert ca["rare_ref"]["wrong_rate_upper95"] > 0.5
    assert ca["送审(未放行)"]["n"] == 2 and ca["送审(未放行)"]["top1_ok"] == 1 and ca["送审(未放行)"]["wrong_rate_upper95"] is None
    assert [x["cell"] for x in r["cases"]["bad"]] == ["3:1:1:5"] and len(r["cases"]["known"]) == 1


def test_channel_audit_wenyi_listed_apart(tmp_path):
    """经文意缓存读口放行的格（evidence.wenyi，通道名仍是 vis_ruling）在放行抽查里单列 wenyi，不混进抽样时的通道。"""
    a = tmp_path / "a"
    wy = {**_rec("ws:03:1:1:1", "已"), "channel": "vis_ruling", "evidence": {"wenyi": {"char": "已", "group": "jys"}}}
    _page(a, 1, [wy, {**_rec("ws:03:1:1:2", "乙"), "channel": "vis_ruling"}])
    cs = tmp_path / "c.jsonl"
    rows = [{"cell": "3:1:1:1", "category": "wrong_admit_audit", "channel": "送审(未放行)", "human": "已", "expect": "x"},
            {"cell": "3:1:1:2", "category": "wrong_admit_audit", "channel": "vis_ruling", "human": "乙", "expect": "x"}]
    cs.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows), encoding="utf-8")
    ca = G.check(a, cases=str(cs))["channel_audit"]
    assert ca["wenyi"]["admit_n"] == 1 and ca["wenyi"]["admit_wrong"] == 0
    assert ca["vis_ruling"]["admit_n"] == 1 and "送审(未放行)" not in ca


def test_u_miss_count_reported_not_gating(tmp_path, monkeypatch):
    from open_guji_cv.feedback import rulings as R
    a = tmp_path / "03"
    _page(a, 1, [_rec("03:1:1:1", "甲"), _rec("03:1:1:2", "乙")])
    _page(a, 2, [_rec("03:2:1:1", "丙")])
    (tmp_path / "fb" / "uid").mkdir(parents=True)
    (tmp_path / "fb" / "uid" / "03.jsonl").write_text(
        json.dumps({"v": 1, "book": "03", "page": 1, "cells_sha": "s1", "map": {"03:1:1:1": 5, "03:1:1:2": 6}}) + "\n", encoding="utf-8")
    monkeypatch.setattr(R, "page_cells_sha", lambda b, p, st: "s1")
    r = G.check(a, uid_root=str(tmp_path / "fb"))
    assert r["pass"] and (r["u_miss"]["pages"], r["u_miss"]["cells"], r["u_miss"]["total_cells"]) == (1, 1, 3)
    assert r["u_miss"]["reasons"] == {"账里没有这页": 1}
    assert "u_miss" not in G.check(a)


def test_wrong_admit_gold_folds_gong(tmp_path):
    """殿本官宫金标 wrong_admit_gold：不放行不算错；放行必须＝金标字，宮宫同字。"""
    a = tmp_path / "a"
    _page(a, 1, [_rec("ws:06:1:1:1", "官"), _rec("ws:06:1:1:2", "宮"), _rec("ws:06:1:1:3", "官"), _rec("ws:06:1:1:4", "官", admit=False)])
    cases = tmp_path / "c.jsonl"
    cases.write_text("\n".join(json.dumps({"cell": c, "category": "wrong_admit_gold", "expect": "gold", "human": g})
                               for c, g in [("06:1:1:1", "官"), ("06:1:1:2", "宫"), ("06:1:1:3", "宫"), ("06:1:1:4", "宫")]), encoding="utf-8")
    r = G.check(a, cases=str(cases))
    assert r["cases"]["judged"] == 4 and [x["cell"] for x in r["cases"]["bad"]] == ["6:1:1:3"]


def test_vis_ctx_hit_counted(tmp_path):
    a = tmp_path / "a"
    rs = [dict(_rec("ws:03:1:1:1", "甲"), evidence={"vis_ruling": {"ctx_hit": "new"}}),
          dict(_rec("ws:03:1:1:2", "乙"), evidence={"vis_ruling": {"ctx_hit": "old"}}),
          dict(_rec("ws:03:1:1:3", "丙"), evidence={"vis_ruling": {"ctx_hit": "new", "ctx_old_char": "丁"}})]
    _page(a, 1, rs)
    r = G.check(a)
    assert r["pass"] and r["vis_ctx_hit"] == {"new": 2, "old": 1, "old_share": 0.3333, "diff": 1}
