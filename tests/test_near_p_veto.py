# -*- coding: utf-8 -*-
"""near_p_veto（`seed_admit_groups._near_p_veto_pass`）：字形模型压过放行通道（CV3 宫官金标 2026-12-01）。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from open_guji_cv.steps import seed_admit_groups as G
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

THR = {"宫": 0.955, "官": 0.999}


def _rec(i, ch, channel, prov="match", admit=True):
    return NS(id=i, char=ch, admit=admit, channel=channel, provenance=prov, doubts=[], evidence={})


def _run(monkeypatch, recs, pm, mode="demote", **kw):
    p = SeedAdmitParams(group_flow_near_p={"guan": THR}, near_p_veto=mode, **kw)
    monkeypatch.setattr(G, "_near_p_map", lambda p_, ctx, page: pm)
    out = [NS(col=1, chars=recs)]
    return G._near_p_veto_pass(p, None, 1, out), out


def test_high_p_disagree_demotes_agree_and_human_untouched(monkeypatch):
    a, b, c, d = _rec("a", "宫", "rare_ref"), _rec("b", "官", "rare_ref"), _rec("c", "宫", "match_ref", "human"), _rec("d", "宮", "witness3")
    pm = {"a": {"官": 0.9995, "宫": 0.0005}, "b": {"官": 0.9995, "宫": 0.0005},
          "c": {"官": 0.9995, "宫": 0.0005}, "d": {"官": 0.001, "宫": 0.99}}
    n, _ = _run(monkeypatch, [a, b, c, d], pm)
    assert n == 1 and not a.admit and a.doubts == ["near_p_veto"] and a.channel is None
    assert a.evidence["near_p_veto"]["top"] == "官" and a.evidence["demoted_from"]["channel"] == "rare_ref"
    assert b.admit and c.admit                        # 同意、人裁都不动
    assert d.admit and "near_p_veto" not in d.evidence  # 宮 与 宫 同族，模型同意


def test_below_threshold_not_veto_and_low_branch(monkeypatch):
    a = _rec("a", "宫", "rare_ref")
    pm = {"a": {"官": 0.99, "宫": 0.01}}              # 官 没到 0.999：不否决
    assert _run(monkeypatch, [a], pm)[0] == 0 and a.admit
    n, _ = _run(monkeypatch, [a], pm, near_p_veto_low=["rare_ref"])
    assert n == 1 and a.doubts == ["near_p_low"]


def test_shadow_and_switch(monkeypatch):
    a = _rec("a", "宫", "match_ref")
    pm = {"a": {"官": 0.9995, "宫": 0.0005}}
    n, _ = _run(monkeypatch, [a], pm, "shadow")
    assert n == 0 and a.admit and a.char == "宫" and a.evidence["near_p_veto"]["reason"] == "veto"
    n, _ = _run(monkeypatch, [a], pm, "switch")
    assert n == 0 and a.admit and a.char == "官" and a.channel == "near_p_veto"


def test_channels_filter_and_no_p(monkeypatch):
    a, b = _rec("a", "宫", "rare_ref"), _rec("b", "宫", "context")
    pm = {"a": {"官": 0.9995, "宫": 0.0005}, "b": {"官": 0.9995, "宫": 0.0005}}
    n, _ = _run(monkeypatch, [a, b], pm, near_p_veto_channels=["rare_ref"])
    assert n == 1 and not a.admit and b.admit
    assert _run(monkeypatch, [_rec("z", "宫", "rare_ref")], {})[0] == 0


def test_params_not_in_dump_when_off():
    d = SeedAdmitParams(group_flow_near_p={"guan": THR}).model_dump()
    assert not any(k.startswith("near_p_veto") for k in d)
    d = SeedAdmitParams(group_flow_near_p={"guan": THR}, near_p_veto="demote", near_p_veto_low=["rare_ref"]).model_dump()
    assert d["near_p_veto"] == "demote" and d["near_p_veto_low"] == ["rare_ref"]
