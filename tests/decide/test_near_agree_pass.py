"""3b 近字组结论冲突闸（seed_admit.near_agree_veto，CV4 2026-12-22）：放行字与 3b 近字组 agree 结论是同组另一字 → 退待审。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import near_agree_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(i, ch, admit=True, prov="lib", channel="match_ref"):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence={}, doubts=[])


def _nr(i, group, char, why="agree", sims=None, method="flow_shape", solver="bars"):
    ev = {"char": char, "why": why, "group": group, "method": "flow_shape", "solvers": [[solver, char, 0.17, why]]}
    return NS(id=i, group=group, methods=[NS(method=f"{method}:{group}", evidence=ev, sims=sims if sims is not None else {"土": 0.0, "士": 1.0})])


def _ctx(chars, alt=frozenset()):
    pn = NS(columns=[NS(chars=chars)])
    return NS(product=lambda kind, page: pn, log=lambda m: None, alt_cols=lambda page: alt)


P = SeedAdmitParams()


def test_demotes_conflict_only():
    a, same, human, notin = _rec("b:1:1:7", "土"), _rec("b:1:1:8", "士"), _rec("b:1:1:9", "土", prov="human", channel="human"), _rec("b:1:1:10", "天")
    ctx = _ctx([_nr("b:1:1:7", "ts", "士"), _nr("b:1:1:8", "ts", "士"), _nr("b:1:1:9", "ts", "士"), _nr("b:1:1:10", "ts", "士")])
    n = near_agree_pass(ctx, 1, [NS(col=1, chars=[a, same, human, notin])], P)
    assert n == 1 and not a.admit and a.channel is None and a.provenance == ""
    assert a.doubts == ["near_agree_conflict"] and a.evidence["near_agree"] == {"group": "ts", "char": "士", "solver": "bars", "score": 0.17, "method": "flow_shape:ts"}
    assert a.evidence["demoted_from"]["by"] == "near_agree"
    assert same.admit and human.admit and notin.admit            # 同字、人裁、放行字不在该组候选里：不动


def test_abstain_conflict_and_alt_cols_untouched():
    a, b, c = _rec("b:1:1:7", "土"), _rec("b:1:1:8", "土"), _rec("b:1:2:1", "土")
    ctx = _ctx([_nr("b:1:1:7", "ts", None, why="abstain"), _nr("b:1:1:8", "ts", "士", why="conflict"), _nr("b:1:2:1", "ts", "士")], alt=frozenset({2}))
    n = near_agree_pass(ctx, 1, [NS(col=1, chars=[a, b]), NS(col=2, chars=[c])], P)
    assert n == 0 and a.admit and b.admit and c.admit            # 3b 弃权／平局不算 agree；备选切法列 3b 没算，不判


def test_out_of_group_abstain_still_vetoes():
    """3b 组外弃权（3a 首位不在组里，sims 空）：解法留痕还在，放行字是组员时照旧拦；不是组员的不动。"""
    a, b = _rec("b:1:1:7", "土"), _rec("b:1:1:8", "十")
    nrs = [_nr("b:1:1:7", "ts", "士", sims={}), _nr("b:1:1:8", "ts", "士", sims={})]
    for nr in nrs:
        nr.methods[0].evidence.update(char=None, why="out_of_group")
    assert near_agree_pass(_ctx(nrs), 1, [NS(col=1, chars=[a, b])], P) == 1 and not a.admit and b.admit


def test_ids_solver_and_other_groups_not_counted():
    """ids（结构码）解法、未列的组（ss）不判：土／十 放对而 3b 说错的格不能退。"""
    a, b = _rec("b:1:1:7", "土"), _rec("b:1:1:8", "十")
    ctx = _ctx([_nr("b:1:1:7", "ts", "士", solver="ids"), _nr("b:1:1:8", "ss", "士", solver="ss_bars", sims={"十": 0.0, "士": 1.0})])
    assert near_agree_pass(ctx, 1, [NS(col=1, chars=[a, b])], P) == 0 and a.admit and b.admit
    # 把组、解法写进参数就判（证据够了才扩）
    p2 = SeedAdmitParams(near_agree_groups=("ts", "ss"), near_agree_solvers=("bars", "ss_bars"))
    assert near_agree_pass(ctx, 1, [NS(col=1, chars=[a, b])], p2) == 1 and a.admit and not b.admit


def test_variant_pair_not_counted(monkeypatch):
    """语义相同的异体对（呂／吕）不算冲突。"""
    from open_guji_cv.clustering import variants as V
    monkeypatch.setattr(V.VariantMap, "semantic", lambda self, ch: "呂" if ch in "呂吕" else ch)
    a = _rec("b:1:1:7", "吕")
    ctx = _ctx([_nr("b:1:1:7", "ts", "呂", sims={"呂": 1.0, "吕": 0.0})])
    assert near_agree_pass(ctx, 1, [NS(col=1, chars=[a])], P) == 0 and a.admit


def test_param_default_on_and_not_in_dump():
    assert P.near_agree_veto is True and "near_agree_veto" not in P.model_dump(mode="json", context={"hash": True})
    assert "near_agree_veto" in SeedAdmitParams(near_agree_veto=False).model_dump(mode="json", context={"hash": True})
    d = P.model_dump(mode="json", context={"hash": True})
    assert "near_agree_groups" not in d and "near_agree_solvers" not in d
    assert SeedAdmitParams(near_agree_groups=("ts", "ss")).model_dump(mode="json", context={"hash": True})["near_agree_groups"] == ["ts", "ss"]


def test_no_glyph_near_product_is_noop():
    def boom(kind, page):
        raise FileNotFoundError(kind)
    a = _rec("b:1:1:7", "土")
    assert near_agree_pass(NS(product=boom, log=lambda m: None, alt_cols=lambda p: frozenset()), 1, [NS(col=1, chars=[a])], P) == 0 and a.admit
