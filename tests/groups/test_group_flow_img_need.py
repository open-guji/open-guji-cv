# -*- coding: utf-8 -*-
"""`review_img_need`（CV4 11-29）：对位通道放行的形近组成员字，复核时必须有看图证据同意。纯函数 `_img_need`／`_img_check`。
脉经 1 zy|01:24:11:13 金标「千」、整理本「干」、文意也通，match_ref 放成了干。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.groups.flow import FlowConfig, _img_check, _img_need


def T(solver, char, **kw):
    return {"solver": solver, "char": char, **kw}


def R(char="干", channel="match_ref", prov="match"):
    return NS(char=char, channel=channel, provenance=prov)


def test_off_by_default():
    assert not _img_need("zy", R(), FlowConfig(groups=("zy",)))


def test_scope_channel_and_human():
    cfg = FlowConfig(groups=("zy",), review_img_need=frozenset({"zy"}))
    assert _img_need("zy", R(), cfg)
    assert not _img_need("zy", R(channel="match_solo"), cfg)
    assert not _img_need("zy", R(prov="human"), cfg)
    assert not _img_need("rr", R(), cfg)


def test_star_only_non_variant_with_img_solver():
    cfg = FlowConfig(groups=("zy",), review_img_need=frozenset({"*"}))
    assert _img_need("zy", R(), cfg)


def test_check():
    norm = lambda c: c
    # 文意同意、图像弃权 → missing（脉经 千干）
    assert _img_check(R(), [T("ctx", "干"), T("img:zy_strokes", None, why="abstain:stroke")], norm) == "group_flow_img_missing"
    assert _img_check(R(), [T("ctx", "干"), T("img:zy_strokes", "千")], norm) == "group_flow_img_dissent"
    assert _img_check(R(), [T("ctx", "干"), T("img:zy_strokes", "干")], norm) is None
    assert _img_check(R(), [T("ctx", "干")], norm) == "group_flow_img_missing"
    assert _img_check(R(), [T("ctx", "干")], norm, abstain=False) is None
    assert _img_check(R(), [T("img:zy_strokes", "千")], norm, abstain=False) == "group_flow_img_dissent"
