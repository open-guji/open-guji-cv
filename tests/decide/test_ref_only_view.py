"""ref_only_view：库命中只来自 ref_only 刻例的候选，第四步当库里没有（2026-12-23）。"""
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch
from open_guji_cv.steps.decide import ref_only_view


def _rec(i, char, verdict, cands, ro=()):
    return MatchRec(id=i, slot=1, verdict=verdict, char=char, matched_id="x" if char else None,
                    cov=cands[0][1] if cands else 0.0, candidates=cands, n_verified=3 if char else 0,
                    cand_ref_only=list(ro))


def _page(*recs):
    return PageMatch(page=1, columns=[ColumnMatch(col=1, chars=list(recs))])


def test_same_top_ref_only_becomes_unsure_and_drops_candidate():
    m = _page(_rec("b:1:1:1", "為", "same", [("為", 0.95), ("爲", 0.94)], ro=["為"]))
    r = ref_only_view(m).columns[0].chars[0]
    assert r.verdict == "unsure" and r.char is None and r.matched_id is None
    assert r.candidates == [("爲", 0.94)] and r.cov == 0.94 and r.cand_ref_only == []


def test_second_candidate_ref_only_keeps_same():
    m = _page(_rec("b:1:1:1", "爲", "same", [("爲", 0.95), ("為", 0.94)], ro=["為"]))
    r = ref_only_view(m).columns[0].chars[0]
    assert r.verdict == "same" and r.char == "爲" and r.candidates == [("爲", 0.95)]


def test_no_marker_returns_same_object_and_serialization_unchanged():
    m = _page(_rec("b:1:1:1", "為", "same", [("為", 0.95)]))
    assert ref_only_view(m) is m
    assert "cand_ref_only" not in m.model_dump()["columns"][0]["chars"][0]
    assert ref_only_view(None) is None


def test_only_candidate_ref_only_leaves_empty():
    m = _page(_rec("b:1:1:1", None, "unsure", [("為", 0.9)], ro=["為"]))
    r = ref_only_view(m).columns[0].chars[0]
    assert r.candidates == [] and r.cov == 0.0 and r.verdict == "unsure"
