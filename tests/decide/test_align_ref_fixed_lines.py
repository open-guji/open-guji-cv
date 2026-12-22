# -*- coding: utf-8 -*-
"""align_ref.fixed_lines：卷首固定署名行（烏程嚴可均校輯）当对位参照（CV4 2026-12-22）。"""
from __future__ import annotations

from open_guji_cv.steps import align_ref_fuzzy as Z
from open_guji_cv.steps.align_ref import AlignRefParams

PH = "烏程嚴可均校輯"


def _slots(col, text, start=1):
    return [(col, start + i, "", c) for i, c in enumerate(text)]


def test_table_has_signature_line():
    assert PH in Z.fixed_lines_table()


def test_matches_misread_line():
    got = Z.fixed_line_cells(_slots(2, "鳥程嚴可均校輻"), set(), "b", 74, [PH])
    assert [g[1] for g in got] == list(PH) and got[0][0] == "b:74:2:1" and got[-1][2] == "輻"


def test_needs_min_same_and_no_existing_ref():
    assert Z.fixed_line_cells(_slots(2, "鳥程嚴天地人輻"), set(), "b", 1, [PH]) == []          # 只对上 2 个
    assert Z.fixed_line_cells(_slots(2, "鳥程嚴可均校輻"), {"b:1:2:3"}, "b", 1, [PH]) == []      # 已有对位字
    assert Z.fixed_line_cells(_slots(2, "程嚴可均"), set(), "b", 1, [PH]) == []                  # 格数不足


def test_ignores_jiazhu_and_other_columns():
    slots = _slots(2, "鳥程嚴可均校輻") + [(3, 1, "a", "烏"), (3, 2, "", "天")]
    got = Z.fixed_line_cells(slots, set(), "b", 1, [PH])
    assert {g[0].split(":")[2] for g in got} == {"2"}


def test_params_default_not_in_dump():
    d = AlignRefParams().model_dump()
    assert "fixed_lines" not in d and "fixed_line_min_same" not in d
    d2 = AlignRefParams(fixed_lines=False).model_dump()
    assert d2["fixed_lines"] is False
