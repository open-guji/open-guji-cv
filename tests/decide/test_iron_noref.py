"""铁证单证据闸 `_iron_noref_pass`（CV0 2026-12-29）。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _iron_noref_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(cid="1:1:1", channel="iron", provenance="iron"):
    return NS(id=cid, admit=True, char="手", channel=channel, provenance=provenance, doubts=[], evidence={})


def _run(rec, amap=None, coord=None):
    return _iron_noref_pass(NS(log=lambda *_: None), 1, [NS(chars=[rec])], amap or {}, coord or {})


def test_default_on_and_not_dumped():
    assert SeedAdmitParams().iron_noref_hold is True
    assert "iron_noref_hold" not in SeedAdmitParams().model_dump()
    assert "iron_noref_hold" in SeedAdmitParams(iron_noref_hold=False).model_dump()


def test_iron_without_any_text_is_held():
    r = _rec()
    assert _run(r) == 1 and not r.admit and r.doubts == ["iron_noref"]
    assert r.evidence["demoted_from"]["channel"] == "iron"


def test_ref_or_coord_or_other_channel_or_human_untouched():
    assert _run(_rec(), amap={"1:1:1": ("手", "equal")}) == 0
    assert _run(_rec(), coord={"1:1:1": "手"}) == 0
    assert _run(_rec(channel="context")) == 0
    assert _run(_rec(provenance="human")) == 0
