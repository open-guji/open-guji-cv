# -*- coding: utf-8 -*-
"""P2 regression tests: decouple verified lane_seal admissions from opaque-damage risk:occluded HARD_VETO."""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.steps import admit_policy as ap
from open_guji_cv.steps import cell_signals as cs


def test_verified_seal_lane_exempts_occluded_but_keeps_other_vetoes():
    cs_occ = SimpleNamespace(
        state="occluded",
        evidence={"occluded": {"density": 8.5}},
        flags=(),
        occluded=True,
        seal_blank=False,
    )

    # 1. Verified lane_seal (via=align / coord / title_formula) -> exempted from hold:occluded
    for lane_ev in (
        {"lane": "seal", "via": "align"},
        {"lane": "seal", "via": "coord"},
        {"lane": "seal", "via": "coord", "title_formula": True},
    ):
        rec = SimpleNamespace(
            id="hs05:1:1:1",
            slot=1,
            sub=None,
            admit=True,
            char="漢",
            channel="seal",
            provenance="seal",
            doubts=["lane_seal"],
            evidence={"lane": lane_ev, "occluded": {"via": lane_ev["via"]}},
        )
        sig = cs.extract_cell_signals(rec, cstate_rec=cs_occ)
        assert "risk:occluded" in sig.risks
        assert "sup:seal_lane_verified" in sig.supports
        res = ap.decide_admit(sig, mode="engine", current_admit=True, current_char="漢", current_channel="seal")
        assert res.admit is True and "occluded" in res.overridden_risks

    # 2. Unverified / opaque occluded cell (no lane_seal) -> still HARD_VETO hold:occluded
    rec_raw = SimpleNamespace(
        id="hs05:1:1:2",
        slot=2,
        sub=None,
        admit=False,
        char="漢",
        channel=None,
        provenance="align",
        doubts=["occluded"],
        evidence={"occluded": {"density": 12.0}},
    )
    sig_raw = cs.extract_cell_signals(rec_raw, cstate_rec=cs_occ)
    assert "sup:seal_lane_verified" not in sig_raw.supports
    res_raw = ap.decide_admit(sig_raw, mode="engine", current_admit=False, current_char="漢")
    assert res_raw.admit is False and res_raw.reason_code == "hold:occluded"

    # 3. Verified lane_seal with seal_channel_guard -> still blocked by seal_channel_guard
    rec_guard = SimpleNamespace(
        id="hs05:1:1:3",
        slot=3,
        sub=None,
        admit=True,
        char="漢",
        channel="seal",
        provenance="seal",
        doubts=["lane_seal", "seal_channel_guard"],
        evidence={"lane": {"lane": "seal", "via": "align"}, "occluded": {"via": "align"}},
    )
    res_guard = ap.decide_admit(
        cs.extract_cell_signals(rec_guard, cstate_rec=cs_occ),
        mode="engine", current_admit=True, current_char="漢", current_channel="seal",
    )
    assert res_guard.admit is False and res_guard.reason_code == "hold:seal_channel_guard"

    # 4. Verified lane_seal with lane_skip or unknown via or tall_box -> not exempted
    for bad_ev, bad_doubts in (
        ({"lane": {"lane": "seal", "via": "align"}, "lane_skip": {"lane": "seal", "why": "lib_veto"}}, ["lane_seal"]),
        ({"lane": {"lane": "seal", "via": "unknown"}}, ["lane_seal"]),
        ({"lane": {"lane": "seal", "via": "align"}, "geom_flags": ["tall_box"]}, ["lane_seal", "tall_box"]),
    ):
        rec_bad = SimpleNamespace(
            id="hs05:1:1:4", slot=4, sub=None, admit=True, char="漢",
            channel="seal", provenance="seal", doubts=bad_doubts, evidence=bad_ev,
        )
        sig_bad = cs.extract_cell_signals(rec_bad, cstate_rec=cs_occ)
        assert "sup:seal_lane_verified" not in sig_bad.supports
        res_bad = ap.decide_admit(sig_bad, mode="engine", current_admit=True, current_char="漢", current_channel="seal")
        assert res_bad.admit is False
