"""第四步 4c `cell_state`／4d `group_decision` 的备选切法列（步参数 `alt_columns`，2026-11-29，CV4）。自造数据。

验证：缺省关不进指纹、产物不落 alt／alt_ran；开了备选条目另放 `alt`；`with_alt` 换列并丢主切法同号 id 的条目；`alt_view` 读备选。
"""
from __future__ import annotations

from open_guji_cv.core.engine import params_hash
from open_guji_cv.products.alt_view import ALT_OWN_KINDS, view
from open_guji_cv.products.kinds.cell_state import CellStateRec, PageCellState
from open_guji_cv.products.kinds.group_decision import GroupDecisionRec, PageGroupDecision
from open_guji_cv.steps.cell_state import CellStateParams
from open_guji_cv.steps.group_decision import GroupDecisionParams


def test_alt_columns_param_only_in_dump_when_on():
    for cls in (CellStateParams, GroupDecisionParams):
        if cls is GroupDecisionParams:             # 4d 缺省开（12-21）：缺省不进 dump，写 false 才进；cell_state 仍缺省关
            dflt, other = cls(), cls(alt_columns=False)
            assert "alt_columns" not in dflt.model_dump(mode="json", context={"hash": True})
            assert other.model_dump(mode="json", context={"hash": True})["alt_columns"] is False
            assert params_hash(dflt) != params_hash(other)
            continue
        off, on = cls(), cls(alt_columns=True)
        assert "alt_columns" not in off.model_dump(mode="json", context={"hash": True})
        assert on.model_dump(mode="json", context={"hash": True})["alt_columns"] is True
        assert params_hash(off) != params_hash(on)
        assert params_hash(cls(alt_columns=False)) == params_hash(off)


def _cs(col, slot, st="char"):
    return CellStateRec(id=f"b:1:{col}:{slot}", col=col, slot=slot, state=st)


def _page_cs(**kw):
    return PageCellState(page=1, cells=[_cs(1, 1), _cs(2, 1), _cs(2, 2)], occluded={"b:1:1:1": [0.5, None, "x"], "b:1:2:1": [0.1, None, "y"]},
                         seal_blank=[{"col": 2, "slot": 1, "sub": "", "seal_score": 1.0, "overlap": 0.5}],
                         seg_box={"b:1:2:2": ["sliver"]}, ink_flags={"b:1:2:1": ["ink_speck"]}, speck_half=["b:1:2:1"],
                         jiazhu_uneven={"2": [[1, 2]]}, header_lines={"2": "題"}, **kw)


def test_cell_state_default_off_has_no_alt_in_dump():
    d = _page_cs().model_dump(mode="json")
    assert "alt" not in d and "alt_ran" not in d


def test_cell_state_with_alt_swaps_and_drops_main():
    alt = PageCellState(page=1, cells=[_cs(2, 1, "seal")], occluded={"b:1:2:1": [0.9, "甲", "coord"]})
    pg = _page_cs(alt=alt, alt_ran=True)
    assert "alt" in pg.model_dump(mode="json")
    v = pg.with_alt({2})
    assert [(r.col, r.slot, r.state) for r in v.cells] == [(1, 1, "char"), (2, 1, "seal")]      # 2:2 备选没有：丢掉主切法的
    assert v.occluded == {"b:1:1:1": [0.5, None, "x"], "b:1:2:1": [0.9, "甲", "coord"]}
    assert v.seal_blank == [] and v.seg_box == {} and v.ink_flags == {} and v.speck_half == []
    assert v.jiazhu_uneven == {} and v.header_lines == {}
    assert v.alt is None and v.alt_ran is False
    assert pg.with_alt(set()) is pg
    assert PageCellState.model_validate_json(pg.model_dump_json()) == pg


def test_alt_ran_without_records_still_drops_main():
    pg = _page_cs(alt=None, alt_ran=True)
    v = pg.with_alt({2})
    assert [r.col for r in v.cells] == [1] and v.occluded == {"b:1:1:1": [0.5, None, "x"]}


def _gd(col, slot, lift=None):
    return GroupDecisionRec(id=f"b:1:{col}:{slot}", col=col, slot=slot, lift=lift)


def test_group_decision_with_alt():
    main = PageGroupDecision(page=1, cells=[_gd(1, 1), _gd(2, 1, ["g", "lift"])], wh={"b:1:1:1": [1.0, 2.0], "b:1:2:1": [3.0, 4.0]},
                             near={"rr_shape": [{"k": ["b:1:1:1"], "ev": {}}, {"k": ["b:1:2:1"], "ev": {}}]},
                             solver=[{"k": ["b:1:2:1", "g", "s"], "ev": {}}])
    assert "alt" not in main.model_dump(mode="json") and "alt_ran" not in main.model_dump(mode="json")
    alt = PageGroupDecision(page=1, cells=[_gd(2, 1, ["h", "joint"])], wh={"b:1:2:1": [9.0, 9.0]},
                            near={"rr_shape": [{"k": ["b:1:2:1"], "ev": {"a": 1}}]})
    pg = main.model_copy(update={"alt": alt, "alt_ran": True})
    v = pg.with_alt({2})
    assert [(r.col, r.lift) for r in v.cells] == [(1, None), (2, ["h", "joint"])]
    assert v.wh == {"b:1:1:1": [1.0, 2.0], "b:1:2:1": [9.0, 9.0]}
    assert v.near["rr_shape"] == [{"k": ["b:1:1:1"], "ev": {}}, {"k": ["b:1:2:1"], "ev": {"a": 1}}]
    assert v.solver == []                                  # 备选没有 solver 条目：不留主切法的
    assert PageGroupDecision.model_validate_json(pg.model_dump_json()) == pg


def test_alt_view_registers_and_reads():
    assert {"cell_state", "group_decision"} <= ALT_OWN_KINDS
    alt = PageCellState(page=1, cells=[_cs(2, 1, "seal")])
    pg = _page_cs(alt=alt, alt_ran=True)
    assert view(pg, "cell_state", {2}).cells[-1].state == "seal"
    plain = _page_cs()                                     # 步没开 alt_columns：原样
    assert view(plain, "cell_state", {2}) is plain or view(plain, "cell_state", {2}) == plain
