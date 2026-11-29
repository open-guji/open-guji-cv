# -*- coding: utf-8 -*-
"""3e 一致才采纳（`group_flow_vis3_agree`，CV4 2026-11-29 P4）：只在 3e 看图答案＝3a 首位时当证人；缺省关逐字节同。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from dataclasses import dataclass, field

from open_guji_cv.groups.flow import FlowConfig, _vis3_try
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

G = "rr"   # 人八入


@dataclass
class Rec:
    id: str = "b:1:1:1"
    char: str | None = None
    admit: bool = False
    evidence: dict = field(default_factory=dict)


def _v(ch="八", status="hit", other=False, conf="high"):
    return {"status": status, "char": ch, "other": other, "conf": conf}


def _t(cfg_kw=None, v3=None, cands=(("八", 0.99),), ref="八", trail=()):
    cfg = FlowConfig(groups=(G,), vis3_agree=True, **(cfg_kw or {}))
    return _vis3_try(G, Rec(), list(trail), ref, list(cands), cfg, lambda c: c, v3)


def test_agree_with_ref_support():
    ch, item = _t(v3=_v())
    assert ch == "八" and item["why"] == "agree3a" and item["support"] == ["ref"]


def test_off_by_default_and_params_dump():
    assert FlowConfig(groups=(G,)).vis3_agree is False
    assert _vis3_try(G, Rec(), [], "八", [("八", 1)], FlowConfig(groups=(G,)), lambda c: c, _v()) == (None, None)
    d = SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "group_flow_vis3_agree" not in d and "group_flow_vis3_agree_support" not in d and "group_flow_vis3_agree_conf" not in d


def test_disagree_with_3a_first_not_taken():
    ch, item = _t(v3=_v("入"), cands=(("八", 0.99), ("入", 0.9)), ref="入")
    assert ch is None and item["why"].startswith("not_a1")


def test_other_and_unanswered_ignored():
    assert _t(v3=_v(other=True)) == (None, None)
    assert _t(v3=_v(status="pending")) == (None, None)
    assert _t(v3=None) == (None, None)


def test_ref_dissent_and_nosupport():
    ch, item = _t(v3=_v(), ref="入")
    assert ch is None and item["why"].startswith("ref_dissent")
    ch, item = _t(v3=_v(), ref=None)
    assert ch is None and item["why"].startswith("nosupport")
    ch, item = _t(cfg_kw={"vis3_support": False}, v3=_v(), ref=None)
    assert ch == "八" and item["support"] == []


def test_outside_group_member():
    ch, item = _t(v3=_v("甲"), cands=(("甲", 0.99),), ref="甲")
    assert ch is None and item["why"].startswith("outside")


def test_conf_floor():
    ch, item = _t(v3=_v(conf="mid"))
    assert ch is None and item["why"].startswith("lowconf")
    assert _t(cfg_kw={"vis3_conf": "mid"}, v3=_v(conf="mid"))[0] == "八"
