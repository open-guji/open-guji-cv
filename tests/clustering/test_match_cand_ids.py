# -*- coding: utf-8 -*-
"""glyph_match 每格记录的 cand_ids（CV3 12-23，CV0 要）：与 candidates 等长，放给出每个候选分的刻例 instance_id。"""
import numpy as np

from open_guji_cv.clustering.match import GlyphMatcher
from open_guji_cv.products.kinds.recog import MatchRec
from open_guji_cv.steps.glyph_match import _cand_ids


def _img(k, w=6):
    a = np.zeros((64, 64), np.uint8)
    a[10:54, 20 + k:20 + k + w] = 1
    a[30:34, 10:54] = 1
    return a


def test_matcher_cand_ids_point_to_best_exemplar_per_char():
    m = GlyphMatcher(k=10)
    m.add("v2:b:1:1:1", "甲", _img(0))
    m.add("v2:b:1:1:2", "乙", _img(1))
    m.add("v2:b:1:1:3", "乙", _img(2))
    r = m.match(_img(0), exclude_id=None)
    assert r.candidates and set(r.cand_ids) >= {c for c, _ in r.candidates if c in r.cand_ids}
    for ch, iid in r.cand_ids.items():
        assert m._chars[m._ids.index(iid)] == ch          # 刻例号确实是这个字的刻例


def test_cand_ids_follow_candidates_after_reorder_merge_and_dedup():
    by = {"甲": "i1", "乙": "i2", "丙": "i3"}
    # 重排：按字对回，不按位置
    assert _cand_ids([("丙", .9), ("甲", .8), ("乙", .7)], by) == ["i3", "i1", "i2"]
    # 去重／截断后少了一个
    assert _cand_ids([("乙", .7), ("甲", .6)], by) == ["i2", "i1"]
    # 补进的对家、库外首位：匹配器没验过，填 None，其余位置不动
    assert _cand_ids([("甲", .8), ("丁", 0.0), ("乙", .7)], by) == ["i1", None, "i2"]
    # 全没有或没候选：不落盘
    assert _cand_ids([("丁", .5)], by) is None
    assert _cand_ids([("甲", .5)], {}) is None
    assert _cand_ids([], by) is None


def test_matchrec_cand_ids_serialization_omitted_when_none():
    base = dict(id="b:1:1:1", slot=1, verdict="unsure", candidates=[("甲", .9), ("乙", .8)])
    assert "cand_ids" not in MatchRec(**base).model_dump()
    d = MatchRec(**base, cand_ids=["i1", None]).model_dump()
    assert d["cand_ids"] == ["i1", None] and len(d["cand_ids"]) == len(d["candidates"])
