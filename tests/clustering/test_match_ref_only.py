# -*- coding: utf-8 -*-
"""ref_only 刻例（admissions.evidence.ref_only：标签在异体组、放行只靠整理本自动入库的刻例，CV3 2026-12-23）。

口径（CV0／CV4 定）：一个字还有别的（非 ref_only）刻例被验到，就只用别的刻例算分，ref_only 的整条不计；
只有这个字验到的刻例全是 ref_only，才照常算分并记进 `MatchResult.cand_ref_only`。空集＝旧行为。"""

import numpy as np

from open_guji_cv.clustering.match import GlyphMatcher
from open_guji_cv.clustering.seeding import _ref_only_ids


def _img(k=0):
    a = np.zeros((64, 64), np.uint8)
    a[10:54, 20 + k:26 + k] = 1
    a[30:34, 10:54] = 1
    return a


def _m(ref_only=(), **adds):
    m = GlyphMatcher(k=10)
    for iid, (ch, img) in adds.items():
        m.add(iid, ch, img)
    m.ref_only_ids = frozenset(ref_only)
    return m


def test_empty_ref_only_is_old_behaviour():
    q = _img()
    a = _m(x1=("為", q), x2=("爲", _img(8)))
    b = _m(ref_only=(), x1=("為", q), x2=("爲", _img(8)))
    ra, rb = a.match(q), b.match(q)
    assert (ra.verdict, ra.char, ra.matched_id, ra.candidates) == (rb.verdict, rb.char, rb.matched_id, rb.candidates)
    assert ra.cand_ref_only == () and rb.cand_ref_only == ()


def test_char_with_only_ref_only_exemplars_is_flagged():
    q = _img()
    m = _m(ref_only={"x1"}, x1=("為", q))
    r = m.match(q)
    assert r.char == "為" and r.matched_id == "x1"          # 候选照常算（模板留着给候选用）
    assert r.cand_ref_only == ("為",)


def test_char_with_other_exemplar_uses_others_not_flagged():
    """同一个字还有别的刻例被验到：用别的刻例算分，整个字不摘、不记 cand_ref_only。"""
    q = _img()
    m = _m(ref_only={"x1"}, x1=("為", q), x2=("為", _img(0)))     # x2 是普通刻例，同样命中
    r = m.match(q)
    assert r.char == "為" and r.matched_id == "x2"          # 命中的是非 ref_only 那条
    assert r.cand_ref_only == ()


def test_ref_only_hit_not_counted_when_char_has_other_weaker_exemplar():
    """ref_only 那条比普通刻例更像，也不计：分数取普通刻例的。"""
    q = _img()
    m = _m(ref_only={"x1"}, x1=("為", q), x2=("為", _img(2)))
    r = m.match(q)
    assert r.matched_id in (None, "x2")
    assert "為" not in r.cand_ref_only


def test_ref_only_ids_from_db(tmp_path):
    import json
    import sqlite3
    c = sqlite3.connect(tmp_path / "g.db")
    c.execute("CREATE TABLE admissions(instance_id TEXT, char TEXT, provenance TEXT, evidence TEXT)")
    c.executemany("INSERT INTO admissions VALUES (?,?,?,?)", [
        ("a", "為", "auto", json.dumps({"ref_only": True})),
        ("b", "為", "auto", json.dumps({"channel": "match_ref"})),
        ("c", "為", "human", "not json"),
    ])
    assert _ref_only_ids(c.cursor()) == frozenset({"a"})
    c.execute("CREATE TABLE t(x)")
    c2 = sqlite3.connect(tmp_path / "h.db")
    c2.execute("CREATE TABLE admissions(instance_id TEXT)")
    assert _ref_only_ids(c2.cursor()) == frozenset()       # 没有 evidence 列：当没有标记
