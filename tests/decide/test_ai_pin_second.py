# -*- coding: utf-8 -*-
"""AI 钉第二证据闸（CV4 2026-12-22）：人裁通道里 level=ai 的钉，字不是库首位／整理本字／坐标对位字（归一后同也算）→ 退回待审（vision_flag／ai_pin_alone）。
只管 pin_level=ai；真人裁、级别未知、种子不动。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _ai_pin_second_pass


def _rec(i, ch, lv, **kw):
    return NS(id=f"v:1:1:{i}", char=ch, admit=True, provenance="human", channel="human",
              evidence={"pin_level": lv} if lv else {}, doubts=[], **kw)


def _run(recs, mmap=None, amap=None, coord=None, vmap=None, scope="all", bases=()):
    ctx = NS(log=lambda m: None)
    return _ai_pin_second_pass(ctx, 1, [NS(chars=recs)], mmap or {}, amap or {}, coord or {}, vmap, scope, bases)


def _m(top):
    return NS(char=top, candidates=[(top, 0.9)])


def test_ai_pin_without_second_evidence_demoted():
    r = _rec(1, "壯", "ai")
    assert _run([r], mmap={r.id: _m("戌")}, amap={r.id: ("戌", "equal")}) == 1
    assert not r.admit and r.channel is None and "vision_flag" in r.doubts and "ai_pin_alone" in r.doubts
    assert r.evidence["ai_pin_alone"]["lib"] == "戌" and r.evidence["demoted_from"]["by"] == "ai_pin_alone"


def test_any_one_second_evidence_keeps():
    for kw in ({"mmap": {"v:1:1:1": _m("要")}}, {"amap": {"v:1:1:1": ("要", "equal")}}, {"coord": {"v:1:1:1": "要"}}):
        r = _rec(1, "要", "ai")
        assert _run([r], **kw) == 0 and r.admit


def test_no_evidence_at_all_demoted_and_blank_pin_without_ref_too():
    r = _rec(1, "鬱", "ai")
    assert _run([r]) == 1 and not r.admit


def test_normalized_equal_counts_as_evidence():
    class VM:
        def semantic(self, c):
            return {"歸": "归"}.get(c, c)
    r = _rec(1, "歸", "ai")
    assert _run([r], amap={r.id: ("归", "equal")}, vmap=VM()) == 0 and r.admit


def test_human_unknown_and_seed_not_touched():
    rs = [_rec(1, "壯", "human"), _rec(2, "壯", "library"), _rec(3, "壯", None)]
    assert _run(rs) == 0 and all(r.admit for r in rs)
    seed = NS(id="v:1:1:4", char="壯", admit=True, provenance="seed", channel="seed", evidence={"pin_level": "ai"}, doubts=[])
    assert _run([seed]) == 0 and seed.admit


def test_half_cell_same_rule():
    r = NS(id="v:1:1:4a", char="壯", admit=True, provenance="human", channel="human", evidence={"pin_level": "ai"}, doubts=[])
    assert _run([r]) == 1


def test_default_scope_half_only():
    whole, half = _rec(1, "壯", "ai"), NS(id="v:1:1:4b", char="壯", admit=True, provenance="human", channel="human", evidence={"pin_level": "ai"}, doubts=[])
    assert _run([whole, half], scope="half") == 1 and whole.admit and not half.admit


def test_wenyi_basis_counts_as_evidence():
    r = NS(id="v:1:1:4a", char="今", admit=True, provenance="human", channel="human", evidence={"pin_level": "ai", "pin_basis": "wenyi_majority"}, doubts=[])
    assert _run([r], bases=("wenyi_majority",)) == 0 and r.admit          # 文意多数放行，认作第二证据
    r2 = NS(id="v:1:1:5a", char="今", admit=True, provenance="human", channel="human", evidence={"pin_level": "ai", "pin_basis": "wenyi_majority"}, doubts=[])
    assert _run([r2]) == 1                                                  # 缺省不认任何依据标记
