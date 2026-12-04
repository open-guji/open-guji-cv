# -*- coding: utf-8 -*-
"""借库档（CV3 Q4，group_disc `borrow`）第四步侧守卫，约定见 doc/参考/跨板块接口.md 第十二节：
借来的别书刻例只在 `near[组].methods[方法].borrowed`（`tier: "borrowed"`），不进 sims、不出 p；第四步读 near 的口子不得把它当判别结果用。
本文件只守现状（读口本来就只认 `why` 与 `near[组].p`），不改行为。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from open_guji_cv.products.kinds.read import ColumnFinal, FinalCand, FinalRec, PageFinal
from open_guji_cv.steps import seed_admit_groups as G
from open_guji_cv.steps import seed_admit_shapes as S

BORROWED = {"tier": "borrowed", "from": {"book": "x"}, "sims": {"日": 0.01, "曰": 0.99}, "top": "曰", "margin": 0.98, "n_pairs": 1, "vs": {}}
SKIP = {"borrow_skip": "sim_mismatch"}


def _pmap(near, cands=("日",)):
    rec = FinalRec(id="v:1:1:1", slot=1, cands=[FinalCand(char=c) for c in cands], near=near)
    pf = PageFinal(page=1, columns=[ColumnFinal(col=1, chars=[rec])])
    ctx = SimpleNamespace(product=lambda kind, page: pf)
    return G._near_p_map(SimpleNamespace(group_flow_near_p={"ry": 0.9}), ctx, 1)


@pytest.mark.parametrize("ev", [{"borrowed": BORROWED}, SKIP, {"borrowed": {**BORROWED, "tier": "unknown_tier"}}])
def test_borrowed_only_gives_no_p(ev):
    """只借到（没有本书自己的 sims）：near[组] 没有 p，near_p 读不到东西，borrowed 的 top 不会冒出来。"""
    near = {"ry": {"trigger": "t", "methods": {"group_disc": {"method": "group_disc:ry", **ev}}}}
    assert _pmap(near) == {}


def test_own_p_never_takes_borrowed_top():
    """本书自己有 p：只读自己的 p，borrowed 段（哪怕 top 相反、tier 未知）不改它。"""
    for b in (BORROWED, {**BORROWED, "tier": "unknown_tier"}):
        near = {"ry": {"trigger": "t", "p": {"日": 0.95, "曰": 0.05},
                       "methods": {"group_disc": {"method": "group_disc:ry", "borrowed": b}}}}
        assert _pmap(near) == {"v:1:1:1": {"日": 0.95, "曰": 0.05}}


def _ctx_near(evidence, method="rr_shape:ry"):
    mo = SimpleNamespace(method=method, evidence=evidence)
    nr = SimpleNamespace(id="v:1:1:1", group="ry", methods=[mo])
    pn = SimpleNamespace(columns=[SimpleNamespace(chars=[nr])], methods_sha="")
    return SimpleNamespace(product=lambda kind, page: pn)


def test_3b_readers_ignore_borrowed_group_disc():
    """3b 看图判法读口只认带 `why` 的方法证据；group_disc 的借库证据（无 why、方法名不同）一律读不到。"""
    ev = {"method": "group_disc", "borrowed": BORROWED}
    ctx = _ctx_near(ev, "group_disc:ry")
    for m in ("rr_shape", "wu_shape", "hou_shape", "group_disc"):
        assert S._near_from_3b(ctx, 1, m, "m", use_gd=False) == {}
    assert S._near_by_model_from_3b(_ctx_near(ev, "group_disc:ry"), 1, "rr_shape", use_gd=False) == {}
