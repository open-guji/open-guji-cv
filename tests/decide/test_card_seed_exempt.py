# -*- coding: utf-8 -*-
"""字卡页点过的种子（provenance=seed）不被「字对不对」的遍打回待审（CV0 2026-12-24，朱楓林集册2 16 格）。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.steps.seed_admit_cell_state import _scratch_pin_exempt
from open_guji_cv.steps.seed_admit_common import _pinned_char


def _rec(provenance, channel):
    return SimpleNamespace(provenance=provenance, channel=channel)


def test_human_and_card_seed_are_pinned_machine_is_not():
    assert _pinned_char(_rec("human", "human"))
    assert _pinned_char(_rec("seed", "seed"))
    for ch in ("match_ref", "match_solo", "group_flow", "vis_ruling", None):
        assert not _pinned_char(_rec("match" if ch else "", ch))


def test_box_gates_do_not_exempt_card_seed():
    """「框对不对」的遍（竖条旗、一框吞两字）只豁免用户裁定钉，字卡种子照拦。"""
    seed = SimpleNamespace(provenance="seed", channel="seed", evidence={"seed": True})
    assert not _scratch_pin_exempt(seed)
