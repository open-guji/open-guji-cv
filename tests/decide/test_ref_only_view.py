"""ref_only_view：库命中只来自 ref_only 刻例、且就是整理本字的候选，第四步当没有独立库证据（2026-12-23）。
只能减少放行依据，不能消掉冲突。"""
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch
from open_guji_cv.steps.decide import ref_only_view

I = "b:1:1:1"


def _rec(char, verdict, cands, ro=()):
    return MatchRec(id=I, slot=1, verdict=verdict, char=char, matched_id="x" if char else None,
                    cov=cands[0][1] if cands else 0.0, candidates=cands, n_verified=3 if char else 0,
                    cand_ref_only=list(ro))


def _page(*recs):
    return PageMatch(page=1, columns=[ColumnMatch(col=1, chars=list(recs))])


def test_top_is_ref_only_and_equals_ref_becomes_unsure():
    m = _page(_rec("為", "same", [("為", 0.95), ("爲", 0.94)], ro=["為"]))
    r = ref_only_view(m, {I: "為"}).columns[0].chars[0]
    assert r.verdict == "unsure" and r.char is None and r.matched_id is None
    assert r.candidates == [("爲", 0.94)] and r.cov == 0.94


def test_conflict_kept_when_ref_only_char_is_not_ref():
    # 库首位甲（ref_only）≠ 整理本乙：原样不动，冲突仍在，不会因摘掉甲而放行乙
    m = _page(_rec(None, "unsure", [("甲", 0.95), ("乙", 0.94)], ro=["甲"]))
    assert ref_only_view(m, {I: "乙"}) is m
    m2 = _page(_rec("甲", "same", [("甲", 0.95), ("乙", 0.94)], ro=["甲"]))
    assert ref_only_view(m2, {I: "乙"}) is m2


def test_ref_second_candidate_ref_only_removed_top_kept():
    m = _page(_rec("爲", "same", [("爲", 0.95), ("為", 0.94)], ro=["為"]))
    r = ref_only_view(m, {I: "為"}).columns[0].chars[0]
    assert r.verdict == "same" and r.char == "爲" and r.candidates == [("爲", 0.95)]


def test_no_marker_or_no_ref_returns_same_object():
    m = _page(_rec("為", "same", [("為", 0.95)]))
    assert ref_only_view(m, {I: "為"}) is m and ref_only_view(None, {}) is None
    assert "cand_ref_only" not in m.model_dump()["columns"][0]["chars"][0]
    m2 = _page(_rec("為", "same", [("為", 0.95)], ro=["為"]))
    assert ref_only_view(m2, {}) is m2


def test_only_candidate_is_ref_only_ref():
    m = _page(_rec(None, "unsure", [("為", 0.9)], ro=["為"]))
    r = ref_only_view(m, {I: "為"}).columns[0].chars[0]
    assert r.candidates == [] and r.cov == 0.0
