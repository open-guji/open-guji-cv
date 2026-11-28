# -*- coding: utf-8 -*-
"""收尾 `handling_read`（CV4 B1 后半，2026-11-28）：按 4d 产物里的 handling 快照选证据。缺省关逐字节同；开且快照＝现役行为时逐格相同。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import open_guji_cv.steps  # noqa: F401
from helpers import write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.groups import flow
from open_guji_cv.steps import group_decision as gd
from open_guji_cv.steps.seed_admit import SeedAdmitParams
from open_guji_cv.steps.seed_admit_groups import HandlingGate, gated_shape_pass

from test_group_decision import BOOK, COL, PAGE, _cells, _ctx2, _fill


def _h(**k):
    return {"methods": [], "context": True, "aspect": False, "action": "admit", "threshold": None, **k}


def test_default_off_not_in_dump_and_hash():
    assert SeedAdmitParams().handling_read is False
    assert "handling_read" not in SeedAdmitParams().model_dump()
    assert "handling_read" not in SeedAdmitParams().model_dump(context={"hash": True})
    assert SeedAdmitParams(handling_read=True).model_dump()["handling_read"] is True


def test_gate_skip_solvers_and_flags():
    g = HandlingGate({"rr": _h(methods=["rr_shape"]), "jys": _h(action="evidence"), "mb": _h(context=False, action="evidence"),
                      "ry": _h(aspect=True)})
    sk = g.skip_solvers()
    assert "rr" not in sk and "ry" not in sk                       # admit＋context：什么都不去
    assert "ctx" not in sk["jys"] and {"ids", "near_p", "ry_shape"} <= sk["jys"]       # evidence：去图像路，文意留着
    assert "ctx" in sk["mb"] and "ids" in sk["mb"]                 # context false 另去文意
    assert g.aspect_ok("ry") and not g.aspect_ok("rr") and g.aspect_ok("not_in_snapshot")
    assert g.ctx_ok("rr") and not g.ctx_ok("mb") and g.ctx_ok("not_in_snapshot")


def test_gate_blocked_by_methods_and_action():
    g = HandlingGate({"rr": _h(methods=["rr_shape", "pair_clf"]), "jys": _h(methods=[], action="evidence")})
    assert not g.blocked("rr_shape", "人")                         # 组许这个方法、admit
    assert g.blocked("wu_shape", "人")                             # 组的 methods 里没有它
    assert g.blocked("stroke_veto", "已")                          # jys：不许看图
    assert not g.blocked("rr_shape", "山")                         # 字不在快照任何组里 → 不管
    assert not g.blocked("rr_shape", None, "人")                   # 遍前遍后任一字落在许它的组里就行
    g2 = HandlingGate({"rr": _h(methods=["rr_shape"], action="evidence")})
    assert g2.blocked("rr_shape", "人")                            # 方法在、但 action 是只出证据


def _cell(i, **k):
    base = dict(id=i, char="八", admit=False, channel=None, provenance="match", doubts=["x"], evidence={})
    base.update(k)
    return SimpleNamespace(**base)


def test_gated_shape_pass_reverts_blocked_lift_and_keeps_evidence():
    a, b, c = _cell("a", char="人"), _cell("b", char="山"), _cell("c", char="人", admit=True, channel="ref", doubts=[])
    out = [SimpleNamespace(chars=[a, b, c])]

    def run():
        for r, ch in ((a, "八"), (b, "水")):               # a、b 待审被「放行」；c 已放行被改字
            r.evidence = {**r.evidence, "rr_shape": {"char": ch}, "lifted_from": {"char": r.char}}
            r.char, r.admit, r.channel, r.doubts = ch, True, "rr_shape", []
        c.evidence = {"rr_shape": {"char": "八"}, "fixed_from": {"char": "人"}}
        c.char, c.channel = "八", "rr_shape"
        return 2                                           # 净增 2（a、b 升）
    gate = HandlingGate({"rr": _h(methods=["rr_shape"], action="evidence")})
    d = gated_shape_pass(gate, "rr_shape", out, run)
    assert d == 1                                          # a 被退回，只剩 b（山 不在快照任何组里）
    assert (a.admit, a.char, a.channel, a.doubts) == (False, "人", None, ["x"])
    assert a.evidence == {"rr_shape": {"char": "八"}, "handling_hold": ["rr_shape"]}      # 证据留着，lifted_from 去掉
    assert (b.admit, b.char) == (True, "水")
    assert (c.char, c.channel) == ("人", "ref") and "fixed_from" not in c.evidence    # 已放行改字也退回
    # gate 为 None：原样
    a2 = _cell("a")
    assert gated_shape_pass(None, "rr_shape", [SimpleNamespace(chars=[a2])], lambda: 7) == 7


def test_gated_shape_pass_veto_counts_and_none_return():
    a = _cell("a", char="已", admit=True, channel="ref", doubts=[])
    out = [SimpleNamespace(chars=[a])]

    def run():
        a.admit, a.channel, a.doubts = False, None, ["stroke_veto"]
        a.evidence = {"demoted_from": {"channel": "ref"}}
        return 1                                           # 降审数
    gate = HandlingGate({"jys": _h(action="evidence")})
    assert gated_shape_pass(gate, "stroke_veto", out, run, veto=True) == 0
    assert (a.admit, a.channel, a.doubts) == (True, "ref", [])
    assert gated_shape_pass(gate, "hou_shape", [SimpleNamespace(chars=[_cell("z", char="已")])], lambda: None) is None


def test_decide_skips_solvers_without_trace():
    r = SimpleNamespace(id="a:1:1:1", char="日", admit=False, channel=None, provenance="", doubts=[], evidence={})
    cands = [("日", 0.95), ("曰", 0.5)]
    base = flow.FlowConfig(groups=("ry",), delta=0.1, min_cov=0.0, joint=True)
    _, _, t0 = flow.decide("ry", r, cands, "日", base)
    names0 = [t["solver"] for t in t0]
    assert "ctx" in names0
    cfg = flow.FlowConfig(groups=("ry",), delta=0.1, min_cov=0.0, joint=True, skip_solvers={"ry": frozenset({"ctx"})})
    _, _, t1 = flow.decide("ry", r, cands, "日", cfg)
    assert [t["solver"] for t in t1] == [n for n in names0 if n != "ctx"]
    cfg2 = flow.FlowConfig(groups=("ry",), delta=0.1, min_cov=0.0, joint=True, skip_solvers={"rm": frozenset({"ctx"})})   # 别的组：不影响
    assert [t["solver"] for t in flow.decide("ry", r, cands, "日", cfg2)[2]] == names0


@pytest.mark.usefixtures("seed_admit_switches_off")
def test_read_needs_group_decision_product(tmp_path, monkeypatch):
    ctx = _ctx2(tmp_path, monkeypatch, SeedAdmitParams(group_flow=("ry",), handling_read=True, patch_missing="skip"))
    _fill(ctx)
    with pytest.raises(ValueError, match="group_decision"):
        STEPS["char_decide"].run_page(ctx, PAGE)


def _run(tmp_path, monkeypatch, sa_params, gd_params, handling=None, name="a"):
    ctx = _ctx2(tmp_path / name, monkeypatch, sa_params, gd_params)
    _fill(ctx)
    if gd_params is not None:
        gp = STEPS["group_decision"].book_params(gd_params, ctx)
        ctx.params["group_decision"] = gp
        st = STEPS["group_decision"].run_page(ctx, PAGE)["group_decision"]
        if handling is not None:
            st.handling = handling
        write_product(ctx, "group_decision", PAGE, group_decision=st)
    return STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"]


@pytest.mark.usefixtures("seed_admit_switches_off")
def test_finale_registry_initial_values_zero_flips(tmp_path, monkeypatch):
    kw = dict(group_flow=("ry",), fold_groups=("ry",), fold_aspect=(0.85, 1.0), patch_missing="skip")
    off = _run(tmp_path, monkeypatch, SeedAdmitParams(**kw), gd.GroupDecisionParams(enabled=True), name="off")
    on = _run(tmp_path, monkeypatch, SeedAdmitParams(**kw, handling_read=True), gd.GroupDecisionParams(enabled=True), name="on")
    assert _cells(on) == _cells(off) and (on.n_auto, on.n_review) == (off.n_auto, off.n_review)     # 登记表初值＝现役行为：0 翻转


def test_fold_pass_aspect_gate():
    """折叠组：窄字按宽高判 日（整理本说 曰）；gate 关了 aspect 就不用宽高、退回按整理本放 曰；gate 没提到这组或 aspect 开着不变。"""
    from open_guji_cv.steps.seed_admit_groups import _fold_pass
    p = SeedAdmitParams(fold_groups=("ry",), fold_aspect=(0.85, 1.0))

    def run(gate):
        r = _cell("a:1:1:1", char="曰", doubts=["review"], evidence={"group": {"id": "ry", "solvers": []}})
        n = _fold_pass(p, [SimpleNamespace(chars=[r])], {"a:1:1:1": ("曰", None)}, {}, wh={"a:1:1:1": (80, 100)}, gate=gate)
        return n, r.char, (r.evidence.get("fold") or {}).get("via")
    assert run(None) == (1, "日", "aspect")
    assert run(HandlingGate({"ry": _h(aspect=True)})) == (1, "日", "aspect")
    assert run(HandlingGate({"ry": _h(aspect=False)})) == (1, "曰", "ref")
    assert run(HandlingGate({"mb": _h(aspect=False)})) == (1, "日", "aspect")
