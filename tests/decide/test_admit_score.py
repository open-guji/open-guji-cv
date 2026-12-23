# -*- coding: utf-8 -*-
"""证据计分一期：trail 记录、按表重放、LOCKED、untracked。"""
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import admit_score as S
from open_guji_cv.steps.admit_rules import RISKS, LOCKED, rules_for


def _page(*recs):
    return [ColumnAdmit(col=1, chars=list(recs))]


def _rec(i, admit=True, char="日", channel="iron"):
    return AdmitRec(id=f"b:1:1:{i}", slot=i, admit=admit, char=char, channel=channel)


def _demote_pass(out, ids):
    for col in out:
        for r in col.chars:
            if r.id in ids:
                r.admit, r.channel = False, None
    return len(ids)


def test_trail_and_identity():
    out = _page(_rec(1), _rec(2), _rec(3, admit=False, char=None, channel=None))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})

    def up(out):
        r = out[0].chars[2]
        r.admit, r.char, r.channel = True, "曰", "context"
    S.traced("review_lanes", up)(out)
    r1, r2, r3 = out[0].chars
    assert r1.evidence[S.TRAIL] == [["iron_near_pair", "-", "日", None]]
    assert r1.evidence[S.TRAIL_BASE] == [True, "日", "iron"]
    assert S.TRAIL not in r2.evidence
    assert r3.evidence[S.TRAIL] == [["review_lanes", "+", "曰", "context"]]
    rules = rules_for()
    n = S.final_gate([r for c in out for r in c.chars], rules, identity=S.all_hold(rules))
    assert not n                                  # 全 hold：与现行逐格同
    assert (r1.admit, r3.admit) == (False, True)


def test_pass_restores_and_locked():
    out = _page(_rec(1), _rec(2))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})
    S.traced("human_skip", _demote_pass)(out, {"b:1:1:2"})
    recs = [r for c in out for r in c.chars]
    rules = rules_for({"iron_near_pair": "pass", "human_skip": "pass"})
    n = S.final_gate(recs, rules, identity=S.all_hold(rules_for()))
    assert n["changed"] == 1
    assert (recs[0].admit, recs[0].char, recs[0].channel) == (True, "日", "iron")
    assert recs[1].admit is False                 # 人裁 LOCKED，不放开


def test_untracked_detected():
    out = _page(_rec(1))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})
    out[0].chars[0].admit = True                  # 没经过 traced 的改动
    rules = rules_for()
    n = S.final_gate(out[0].chars, rules, identity=S.all_hold(rules))
    assert n["untracked"] == 1 and out[0].chars[0].admit is True


def test_unknown_gate_holds():
    out = _page(_rec(1))
    S.traced("brand_new_gate", _demote_pass)(out, {"b:1:1:1"})
    n = S.final_gate(out[0].chars, rules_for())
    assert n["unknown:brand_new_gate"] == 1 and out[0].chars[0].admit is False


def test_table_covers_installed_passes():
    import open_guji_cv.steps.seed_admit as m
    import open_guji_cv.steps.seed_admit_post as p
    import open_guji_cv.steps.admit_gate as g
    names = {getattr(v, "_admit_traced") for mod in (m, p, g) for v in vars(mod).values()
             if getattr(v, "_admit_traced", None)}
    assert names and not (names - set(RISKS))
    assert LOCKED <= set(RISKS)


def test_review_cell_change_recorded_and_replayed():
    out = _page(_rec(1, admit=False, char="日", channel=None))

    def recharacter(out):
        out[0].chars[0].char = "曰"
    S.traced("pair_form", recharacter)(out)
    r = out[0].chars[0]
    assert r.evidence[S.TRAIL] == [["pair_form", "r", "曰", None]]
    assert S.replay(r, rules_for()) == (False, "曰", None)


def test_nested_pass_recorded_once_under_inner_name():
    inner = S.traced("foreign_hold", _demote_pass)

    def outer(out, ids):
        return inner(out, ids)
    out = _page(_rec(1))
    S.traced("alt_hold", outer)(out, {"b:1:1:1"})
    assert out[0].chars[0].evidence[S.TRAIL] == [["foreign_hold", "-", "日", None]]
    rules = rules_for({"alt_hold": "pass"})
    S.final_gate(out[0].chars, rules)
    assert out[0].chars[0].admit is False         # 放开 alt_hold 不连带外来墨


def test_untracked_without_trail_seen_via_base():
    out = _page(_rec(1), _rec(2))
    S.mark_base(out)
    out[0].chars[1].admit = False                 # 没走 traced、也没有 trail
    rules = rules_for()
    n = S.final_gate([r for c in out for r in c.chars], rules, identity=S.all_hold(rules))
    assert n["untracked"] == 1 and not S._BASE


def test_model_ref_only_traced_and_in_table(tmp_path):
    """CV2 54a768c9 模型切法列那道遍：收进规则表、走记录器，退下的格记 trail，按表重放后结果不变（untracked 0）。"""
    import json
    import sqlite3
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps import char_decide_reasons as CR

    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
        c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
            ("b:9:1:1", "human", json.dumps({"level": "human"})), ("b:9:1:2", "auto", None),
            ("b:9:1:3", "human", json.dumps({"level": "ai"})), ("b:9:1:4", "human", None)])

    def rec(i, ch="match_ref", char="甲"):
        return AdmitRec(id=f"b:1:3:{i}", slot=i, admit=True, channel=ch, provenance="human" if ch == "human" else "align", char=char)

    def chars(ys):
        return NS(columns=[NS(col=3, chars=[NS(slot=i, sub=None, bbox_page=(0, y, 90, y + 90)) for i, y in ys.items()])])
    # 1 人裁；2 框没变；3 框没变但主切法放的是别的字；4–9 框变了：刻例来源 human／auto／ai／没记 level／本格自己／没命中
    res = PageAdmit(page=1, n_auto=9, n_review=0, columns=[ColumnAdmit(col=3, chars=[rec(1, "human")] + [rec(i) for i in range(2, 10)])])
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[rec(5), rec(6, char="乙")])])
    hit = {4: "b:9:1:1", 5: "b:9:1:2", 6: "b:9:1:3", 7: "b:9:1:4", 8: "b:1:3:8", 9: None}
    gm = NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i}", char="甲" if m else None, matched_id=m) for i, m in hit.items()])])
    args = (gm, main, chars({5: 200, 6: 300}), chars({i: i * 100 + (40 if i > 3 else 2) for i in range(1, 10)}), str(db))
    from open_guji_cv.steps import seed_admit as SA
    assert SA.model_ref_only_pass._admit_traced == "model_ref_only" and "model_ref_only" in RISKS
    ctx = NS(log=lambda m: None)
    S.mark_base([res.columns[0]])
    assert SA.model_ref_only_pass(ctx, 1, res, {3}, *args) == 6
    got = {r.slot: r for r in res.columns[0].chars}
    assert got[9].evidence[S.TRAIL] == [["model_ref_only", "-", "甲", None]]
    rules = rules_for()
    n = S.final_gate(res.columns[0].chars, rules, identity=S.all_hold(rules))
    assert n["untracked"] == 0 and [i for i, r in got.items() if r.admit] == [1, 2, 4]
