# -*- coding: utf-8 -*-
"""seed_admit_groups._near_p_map 读 `near[组].p`（CV3 Q8 把 cands[].p 换成全格校准 p 之后不受影响）。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.products.kinds.read import ColumnFinal, FinalCand, FinalRec, PageFinal
from open_guji_cv.steps import seed_admit_groups as G


def _ctx(rec):
    pf = PageFinal(page=1, columns=[ColumnFinal(col=1, chars=[rec])])
    return SimpleNamespace(product=lambda kind, page: pf)


def _p(**kw):
    return SimpleNamespace(group_flow_near_p=kw or {"guan": 0.98})


def _rec(cand_ps, near):
    return FinalRec(id="v:1:1:1", slot=1, cands=[FinalCand(char=c, p=v) for c, v in cand_ps.items()], near=near)


NEAR = {"guan": {"trigger": "t", "methods": {}, "p": {"官": 0.01, "宫": 0.99}, "p_src": "near:cnn_small:guan"}}


def test_reads_near_group_p_not_cands_p():
    old = _rec({"官": 0.01, "宫": 0.99}, NEAR)                  # 影子期：cands.p == near.p
    q8 = _rec({"官": 0.2, "宫": 0.5, "他": 0.3}, NEAR)          # Q8：cands.p 改成全格校准概率
    a = G._near_p_map(_p(), _ctx(old), 1)
    b = G._near_p_map(_p(), _ctx(q8), 1)
    assert a == b == {"v:1:1:1": {"官": 0.01, "宫": 0.99}}


def test_no_group_p_or_disabled_is_empty():
    assert G._near_p_map(_p(), _ctx(_rec({"宫": 0.9}, {"guan": {"trigger": "t", "methods": {}}})), 1) == {}
    assert G._near_p_map(_p(), _ctx(_rec({}, {"jys": {"p": {"日": 0.9}}})), 1) == {}      # 组没配 near_p 门槛不读
    assert G._near_p_map(SimpleNamespace(group_flow_near_p={}), _ctx(_rec({}, NEAR)), 1) == {}
    assert G._near_p_map(_p(), None, 1) == {}


# —— 组 id 对账（CV0 11-30）：group_flow_near_p 的组必须在 glyph_near.groups 里 ——

def _ctx_params(rec, groups):
    c = _ctx(rec)
    c.params_for = lambda step: SimpleNamespace(groups=groups)
    return c


def test_group_id_matches_glyph_near_groups_ok():
    r = G._near_p_map(_p(), _ctx_params(_rec({}, NEAR), {"guan": {}}), 1)
    assert r == {"v:1:1:1": {"官": 0.01, "宫": 0.99}}


def test_group_id_missing_in_glyph_near_raises():
    import pytest
    with pytest.raises(ValueError, match="guan"):
        G._near_p_map(_p(), _ctx_params(_rec({}, NEAR), {"gong": {}}), 1)


def test_switch_off_not_affected_even_if_mismatch():
    assert G._near_p_map(SimpleNamespace(group_flow_near_p={}), _ctx_params(_rec({}, NEAR), {"gong": {}}), 1) == {}
