# -*- coding: utf-8 -*-
"""改用备选切法的列，收尾读 glyph_match 要读 `alt_columns` 里选定的那一份（2027-01-01 体检：脉经 2 册 39 格的证据账记成了主切法同号格的字）。"""
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
from open_guji_cv.steps.book_override import _gm_map
from open_guji_cv.steps.char_decide_reasons import _gm_for_seed, stamp_ledger


def _col(col, ch, **kw):
    return {"col": col, "chars": [{"id": f"b:1:{col}:1", "candidates": [[ch, 0.99]], "matched_id": None}], **kw}


GM = {"page": 1, "columns": [_col(1, "甲"), _col(2, "乙"), _col(3, "丙")],
      "alt_columns": [_col(2, "天"), _col(3, "地", alt_id="a1"), _col(3, "玄", alt_id="a2")]}


class _Ctx:
    def product(self, kind, page):
        if kind == "glyph_match":
            return GM
        raise KeyError(kind)


def _tops(gm):
    return {c["col"]: c["chars"][0]["candidates"][0][0] for c in gm["columns"]}


def test_picks_chosen_alt_copy_per_column():
    assert _gm_for_seed(None, GM) is GM and _gm_for_seed([], GM) is GM
    assert _tops(_gm_for_seed([2], GM)) == {1: "甲", 2: "天", 3: "丙"}              # 旧形状 [列]＝a1
    assert _tops(_gm_for_seed({"2": "a1", "3": "a2"}, GM)) == {1: "甲", 2: "天", 3: "玄"}
    assert _tops(_gm_for_seed([1], GM)) == {2: "乙", 3: "丙"}                       # 选定那份缺这一列：宁缺不拿主切法的
    old = {"columns": GM["columns"]}
    assert _gm_for_seed([2], old) is old and _gm_for_seed([2], None) is None


def test_ledger_and_book_override_read_alt_copy(monkeypatch):
    rec = AdmitRec(id="b:1:2:1", slot=1, admit=True, char="天", channel="match_ref", provenance="align")
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=2, chars=[rec])], alt_cols=[2])
    stamp_ledger(_Ctx(), 1, page)
    assert rec.evidence["ledger"]["lib"][0] == "天"
    assert _gm_map(_Ctx(), 1, [2])["b:1:2:1"]["candidates"][0][0] == "天"
    assert _gm_map(_Ctx(), 1)["b:1:2:1"]["candidates"][0][0] == "乙"
