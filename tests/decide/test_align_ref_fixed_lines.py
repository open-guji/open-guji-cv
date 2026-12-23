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


def _ids(got):
    return {g[0].rsplit(":", 1)[1]: g[1] for g in got}


def test_missing_cell_does_not_shift_later_cells():
    """少字（004:40 那行曾被误认少「均」——其实 7 格都在；这里造真少一格）：校輯 不错位成 均校。"""
    got = _ids(Z.fixed_line_cells(_slots(2, "鳥程嚴可校輻"), set(), "b", 1, [PH]))        # 漏了「均」→ 6 格
    assert got == {"1": "烏", "2": "程", "3": "嚴", "4": "可", "5": "校", "6": "輯"}


def test_extra_cell_is_ignored():
    """多字（多切出一格）：多出的格不写，其余照对。"""
    got = _ids(Z.fixed_line_cells(_slots(2, "鳥程嚴可均天校輻"), set(), "b", 1, [PH]))
    assert "6" not in got and got["7"] == "校" and got["8"] == "輯" and got["5"] == "均"


def test_unequal_replace_block_abstains():
    """读字乱到连续两格都不对：这两格弃权（长度不等/多字 replace 不写）。"""
    got = _ids(Z.fixed_line_cells(_slots(2, "烏程嚴天地校輯"), set(), "b", 1, [PH]))
    assert "5" not in got and "4" not in got and got["6"] == "校" and got["7"] == "輯"


def test_tail_misread_followed_by_other_text_still_pairs():
    """句尾「輯」读成「輻」、后面紧跟本句之外的正文格：輻 仍对上輯，后面的格不写（002 p56 就是这样）。"""
    got = _ids(Z.fixed_line_cells(_slots(2, "烏程嚴可均校輻天地"), set(), "b", 1, [PH]))
    assert got == {"1": "烏", "2": "程", "3": "嚴", "4": "可", "5": "均", "6": "校", "7": "輯"}


def test_needs_min_same_and_no_existing_ref():
    assert Z.fixed_line_cells(_slots(2, "鳥程嚴天地人輻"), set(), "b", 1, [PH]) == []          # 只对上 2 个
    assert Z.fixed_line_cells(_slots(2, "鳥程嚴可均校輻"), {"b:1:2:3"}, "b", 1, [PH]) == []      # 已有对位字
    assert Z.fixed_line_cells(_slots(2, "程嚴"), set(), "b", 1, [PH]) == []                      # 格数不足


def test_ignores_jiazhu_and_other_columns():
    slots = _slots(2, "鳥程嚴可均校輻") + [(3, 1, "a", "烏"), (3, 2, "", "天")]
    got = Z.fixed_line_cells(slots, set(), "b", 1, [PH])
    assert {g[0].split(":")[2] for g in got} == {"2"}


def test_params_default_not_in_dump():
    d = AlignRefParams().model_dump()
    assert AlignRefParams().fixed_lines is False and "fixed_lines" not in d and "fixed_line_min_same" not in d      # 缺省关
    d2 = AlignRefParams(fixed_lines=True).model_dump()
    assert d2["fixed_lines"] is True and "fixed_line_min_same" not in d2
