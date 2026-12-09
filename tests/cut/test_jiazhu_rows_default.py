# -*- coding: utf-8 -*-
"""row_segment.jiazhu_rows 缺省开（CV2 2026-12-06，CV0 开关审计）：缺省值与指纹口径。

指纹口径：没写键的书与「改缺省前」的缺省关指纹相同（key 不进 hash）；书层写 false 的算指纹时去键、普通 dump 留 false；
书层显式写 true 的书（史記、汉书、文淵閣、脉经）仍带键。
"""
from __future__ import annotations

from open_guji_cv.steps.row_segment import RowSegmentParams


def _dump(p, hashing):
    return p.model_dump(context={"hash": True} if hashing else None)


def test_default_is_on():
    assert RowSegmentParams().jiazhu_rows is True


def test_unset_key_not_in_hash_or_dump():
    p = RowSegmentParams()
    assert "jiazhu_rows" not in _dump(p, True)
    assert "jiazhu_rows" not in _dump(p, False)


def test_explicit_false_dump_keeps_but_hash_drops():
    p = RowSegmentParams(jiazhu_rows=False)
    assert _dump(p, False)["jiazhu_rows"] is False       # 重建参数不落回缺省开
    assert "jiazhu_rows" not in _dump(p, True)           # 指纹与改缺省前（缺省关、无键）相同


def test_explicit_true_stays_in_hash():
    p = RowSegmentParams(jiazhu_rows=True)
    assert _dump(p, True)["jiazhu_rows"] is True         # 写本书层已写 true：指纹不变
