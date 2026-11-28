# -*- coding: utf-8 -*-
"""第四步字组流程里只看图的解法先读 3b `flow_solver`（CV4 2026-11-28）：trail 一行逐键同本地现算、没有的格本地现算并计数、指纹不符退回。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.groups import flow
from open_guji_cv.groups.flow import FlowConfig, IMG_SOLVERS, decide
from open_guji_cv.groups.flow_solver import SOLVERS, solver_fingerprint
from open_guji_cv.groups.protocol import GroupVerdict
from open_guji_cv.steps import seed_admit_groups as sag
from open_guji_cv.steps.seed_admit_params import SOLVER_FROM_3B_DEFAULT, SeedAdmitParams


def test_names_in_sync():
    assert set(SOLVERS) == set(IMG_SOLVERS) == set(SOLVER_FROM_3B_DEFAULT)
    assert list(SeedAdmitParams().group_flow_solver_from_3b) == list(SOLVER_FROM_3B_DEFAULT)
    for ctx in (None, {"hash": True}):                                    # 等于缺省时不进参数 dump，写子集才进
        assert "group_flow_solver_from_3b" not in SeedAdmitParams(group_flow=("ts",)).model_dump(context=ctx)
    assert SeedAdmitParams(group_flow=("ts",), group_flow_solver_from_3b=["ids"]).model_dump()["group_flow_solver_from_3b"] == ["ids"]


def _ts_cfg(**kw):
    return FlowConfig(groups=("ts",), **kw)


def test_decide_reads_3b_and_matches_local(monkeypatch):
    r = SimpleNamespace(id="b:1:1:1", char="土")
    ev = {"char": "土", "why": "agree", "ratio": 1.2, "bars": [3, 2]}
    local = GroupVerdict("土", conf=0.9, why="agree", via="bars", extra={"ratio": 1.2, "bars": [3, 2]})
    calls = []
    real = flow._solve

    def fake(name, *a, **k):
        calls.append(name)
        return local if name == "bars" else real(name, *a, **k)
    monkeypatch.setattr(flow, "_solve", fake)
    base = decide("ts", r, [("土", 0.99)], "土", _ts_cfg(), patch_fn=lambda c: None)
    assert "bars" in calls
    calls.clear()
    cfg = _ts_cfg(solver_3b={("b:1:1:1", "ts", "bars"): ev}, solver_3b_on=frozenset({"bars"}), solver_3b_tally={"3b": 0, "local": 0})
    got = decide("ts", r, [("土", 0.99)], "土", cfg, patch_fn=lambda c: None)
    assert "bars" not in calls and got == base and cfg.solver_3b_tally == {"3b": 1, "local": 0}
    assert [list(t.items()) for t in got[2]] == [list(t.items()) for t in base[2]]      # 键序也同
    # 另一格 3b 没有 → 本地现算并计数
    r2 = SimpleNamespace(id="b:1:1:2", char="土")
    calls.clear()
    decide("ts", r2, [("土", 0.99)], "土", cfg, patch_fn=lambda c: None)
    assert "bars" in calls and cfg.solver_3b_tally == {"3b": 1, "local": 1}


def test_off_when_not_enabled(monkeypatch):
    r = SimpleNamespace(id="b:1:1:1", char="土")
    cfg = _ts_cfg(solver_3b={("b:1:1:1", "ts", "bars"): {"char": "士", "why": "agree"}}, solver_3b_on=frozenset())
    ch = decide("ts", r, [("土", 0.99)], "土", cfg, patch_fn=lambda c: None)
    assert all(t["why"] != "agree" or t["char"] != "士" for t in ch[2])


class _Ctx:
    def __init__(self, pn):
        self.pn, self.logs = pn, []

    def product(self, kind, page):
        if kind == "glyph_near":
            return self.pn
        raise KeyError(kind)

    def log(self, m):
        self.logs.append(m)


def _pn(sha):
    mo = lambda m, ev: SimpleNamespace(method=m, evidence=ev)      # noqa: E731
    chars = [SimpleNamespace(id="b:1:1:1", group="ts", methods=[mo("flow_solver.bars:ts", {"method": "flow_solver", "char": "土", "why": "agree", "ratio": 1.3}),
                                                               mo("cnn_small", {"why": "x"})]),
             SimpleNamespace(id="b:1:1:2", group="ts", methods=[mo("flow_solver.bars:ts", {"error": "boom"})])]
    return SimpleNamespace(columns=[SimpleNamespace(chars=chars)], methods_sha=sha)


def test_loader_fingerprint_and_filters():
    p = SeedAdmitParams()
    ok = _Ctx(_pn(f"ts:flow_solver.bars={solver_fingerprint('ts', 'bars')}"))
    assert sag._solver_3b_map(ok, 1, p) == {("b:1:1:1", "ts", "bars"): {"char": "土", "why": "agree", "ratio": 1.3}}
    bad = _Ctx(_pn("ts:flow_solver.bars=deadbeef"))
    assert sag._solver_3b_map(bad, 1, p) == {} and len(bad.logs) == 1 and "指纹" in bad.logs[0]
    assert sag._solver_3b_map(ok, 1, SeedAdmitParams(group_flow_solver_from_3b=[])) == {}
    assert sag._solver_3b_map(None, 1, p) == {}
    kw = sag._solver_3b_kw(p, ok, 1)
    assert kw["solver_3b_tally"] == {"3b": 0, "local": 0} and "bars" in kw["solver_3b_on"]
    assert sag._solver_3b_kw(p, _Ctx(_pn("")), 1) == {}


def test_only_gate_ref_checked_in_4d():
    """`Only` 包的解法：3b 没有整理本，整理本字不在 chars 时 4d 自己补判待定（与本地现算同）。"""
    from open_guji_cv.groups.registry import FLOW_GROUPS
    from open_guji_cv.groups.methods import Chain, Only
    from open_guji_cv.groups.flow import _solve_3b, _method
    hit = [(g, m) for g, sp in FLOW_GROUPS.items() if sp.flow for m in sp.flow.methods
           if isinstance(m, Only) and m.name in IMG_SOLVERS]
    assert hit, "注册表里没有 Only 包的看图解法，测试失效"
    g, m = hit[0]
    ch = sorted(m.chars)[0]
    cfg = FlowConfig(groups=(g,), solver_3b={("c", g, m.name): {"char": ch, "why": "agree"}}, solver_3b_on=frozenset({m.name}),
                     solver_3b_tally={"3b": 0, "local": 0})
    r = SimpleNamespace(id="c", char=ch)
    assert _solve_3b(m.name, g, r, cfg, ch).char == ch
    out = _solve_3b(m.name, g, r, cfg, "〇")
    assert out.char is None and out.why == "abstain:gate"
