"""`alt_inherit_rare`（CV4 2026-11-29）：备选列继承主切法的 5-b 候选。

- 一维 IoU ≥ 门槛才继承，同号（列、格号、a/b）才比；
- 继承后备选列只留可继承格，主切法的列不动；
- 关时（缺省）不进 seed_admit 的参数 dump，指纹不变。
"""

from __future__ import annotations

from types import SimpleNamespace as NS

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类与步骤
from open_guji_cv.products.alt_inherit import inherited_ids, rare_with_inherited
from open_guji_cv.products.kinds.recog import ColumnRare, PageRare, RareRec


def _cell(slot, sub, y0, y1):
    return NS(slot=slot, sub=sub, y0=y0, y1=y1)


def _fixture():
    cells = NS(
        columns=[NS(col=4, cells=[_cell(1, "a", 100, 200), _cell(2, "a", 200, 300), _cell(3, None, 300, 400)])],
        alt_columns=[NS(col=4, cells=[_cell(1, "a", 95, 205),      # IoU 0.91
                                      _cell(2, "a", 230, 330),      # IoU 0.54
                                      _cell(3, None, 300, 400),     # 1.0
                                      _cell(4, None, 400, 480)])])  # 主切法没有这一格
    match = NS(alt_columns=[NS(col=4, chars=[NS(id="b:1:4:1a", slot=1, sub="a"), NS(id="b:1:4:2a", slot=2, sub="a"),
                                             NS(id="b:1:4:3", slot=3, sub=None), NS(id="b:1:4:4", slot=4, sub=None)])])
    return cells, match


def test_inherited_ids_by_iou():
    cells, match = _fixture()
    assert inherited_ids(cells, match, 0.85) == {"b:1:4:1a", "b:1:4:3"}
    assert inherited_ids(cells, match, 0.95) == {"b:1:4:3"}
    assert inherited_ids(None, match) == set()
    assert inherited_ids(cells, NS(alt_columns=[])) == set()


def test_rare_with_inherited_keeps_main_cols_and_filters_alt_col():
    rare = PageRare(page=1, columns=[
        ColumnRare(col=3, chars=[RareRec(id="b:1:3:1", slot=1)]),
        ColumnRare(col=4, chars=[RareRec(id="b:1:4:1a", slot=1, sub="a"), RareRec(id="b:1:4:2a", slot=2, sub="a")])])
    out = rare_with_inherited(rare, {"b:1:4:1a"}, {4})
    assert [c.col for c in out.columns] == [3, 4]
    assert [r.id for r in out.column(4).chars] == ["b:1:4:1a"]
    assert [r.id for r in out.column(3).chars] == ["b:1:3:1"]
    assert rare_with_inherited(rare, set(), {4}) is rare           # 没有可继承格：原样（由调用方按 DROP 视图处理）
    assert rare_with_inherited(rare, {"x"}, set()) is rare


def test_same_box_conflict_blocks_swap():
    from open_guji_cv.steps.seed_admit_altcut import _same_box_conflicts
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    def adm(chars):
        return PageAdmit(page=1, n_auto=0, n_review=0, n_excluded=0, columns=[ColumnAdmit(col=4, chars=[
            AdmitRec(id=i, slot=s, sub=None, char=c, admit=True, channel="match_ref") for i, s, c in chars])])
    main = adm([("b:1:4:1", 1, "在"), ("b:1:4:2", 2, "甲")])
    alt_same = adm([("b:1:4:1", 1, "在"), ("b:1:4:2", 2, "乙")])
    alt_diff = adm([("b:1:4:1", 1, "任"), ("b:1:4:2", 2, "甲")])
    assert _same_box_conflicts(main, alt_same, 4, {"b:1:4:1"}) == 0      # 不同字的格框对不上（不在 same_ids）
    assert _same_box_conflicts(main, alt_diff, 4, {"b:1:4:1"}) == 1
    assert _same_box_conflicts(main, alt_diff, 4, set()) == 0


def test_params_dump_unchanged_when_off():
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    for P in (SeedAdmitParams,):
        d = P().model_dump()
        assert "alt_inherit_rare" not in d and "alt_inherit_iou" not in d
        on = P(alt_inherit_rare=True).model_dump()
        assert on["alt_inherit_rare"] is True and on["alt_inherit_iou"] == 0.85
