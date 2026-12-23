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
