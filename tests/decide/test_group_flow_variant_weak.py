"""字组放行异体弱证据闸 `_group_flow_variant_weak_pass`（CV4 2026-12-22，脉经1 1:5:6:12 敘→叙）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _group_flow_variant_weak_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(i, ch, margin=0.0442, members="叙敘", provenance="match", channel="group_flow", sub=None):
    g = {"decision": "admit", "id": "xu", "members": members, "mode": "lift", "pick": ch,
         "solvers": [{"char": None, "solver": "freq", "why": "abstain:no_table"},
                     {"char": ch, "solver": "ids", "margin": margin, "why": "agree"}]}
    return NS(id=i, admit=True, char=ch, channel=channel, provenance=provenance, evidence={"group": g, "verdict": "unsure"}, doubts=[], sub=sub)


def _run(rec, amap=None, margin=0.10):
    logs: list = []
    n = _group_flow_variant_weak_pass(NS(log=logs.append), 5, [NS(chars=[rec])], amap or {}, margin)
    return n, logs


def test_default_on():
    assert SeedAdmitParams().group_flow_variant_weak_margin == 0.10


def test_xu_demoted():
    r = _rec("1:5:6:12", "叙")
    n, logs = _run(r)
    assert n == 1 and logs and not r.admit and r.channel is None and r.provenance == ""
    assert "iron_near_pair" in r.doubts and r.evidence["iron_near_pair"]["weak_group"] is True


def test_ref_equals_pick_kept():
    r = _rec("a", "叙")
    n, _ = _run(r, {"a": ("叙", "equal")})
    assert n == 0 and r.admit


def test_ref_other_variant_demoted():
    r = _rec("a", "叙")
    n, _ = _run(r, {"a": ("敘", "replace")})
    assert n == 1


def test_strong_margin_kept():
    r = _rec("a", "叙", margin=0.7674)
    n, _ = _run(r)
    assert n == 0 and r.admit


def test_off_when_margin_zero_and_no_margin_number():
    r = _rec("a", "叙")
    assert _run(r, margin=0.0)[0] == 0
    r2 = _rec("b", "叙"); r2.evidence["group"]["solvers"] = [{"char": "叙", "solver": "ctx", "strong": True, "why": "agree"}]
    assert _run(r2)[0] == 0 and r2.admit


def test_not_variant_or_human_or_other_channel_kept():
    assert _run(_rec("a", "干", members="干千"))[0] == 0
    assert _run(_rec("b", "叙", provenance="human"))[0] == 0
    assert _run(_rec("c", "叙", channel="match_ref"))[0] == 0
    assert _run(_rec("d", "叙", sub="a"))[0] == 0
