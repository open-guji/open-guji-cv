"""第四步认表格页列号（col≥1000000，CV4 2026-12-22）：不对位、不放行、读序走共用函数；正文列逐位不变。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.core.table_cols import TABLE_COL_BASE
from open_guji_cv.steps import align_ref_coord as C
from open_guji_cv.steps.align_ref_fill import _by_col
from open_guji_cv.steps.seed_admit_cell_state import table_hold_pass
from open_guji_cv.clustering.col_order import last_col, sort_cols

T1, T2 = TABLE_COL_BASE + 10101, TABLE_COL_BASE + 20102


def test_sort_cols_body_identical_and_mixed_fallback():
    cs = [NS(col=c) for c in (3, 1, 2)]
    assert [c.col for c in sort_cols(cs)] == [1, 2, 3]
    assert last_col(cs).col == 3 and last_col([]) is None
    mixed = [NS(col=c) for c in (T2, 2, T1, 1)]
    assert [c.col for c in sort_cols(mixed)] == [1, 2, T1, T2]          # 缺坐标：正文在前（旧行为）
    pos = sort_cols(mixed, col_x={1: 900, 2: 100}, strip_x={101: 500, 102: 300})
    assert [c.col for c in pos] == [2, T2, T1, 1]          # x_tr 小＝靠右先读：正文2(100)、带1(300)、带0(500)、正文1(900)
    assert last_col(mixed).col == T2
    assert [c["col"] for c in sort_cols([{"col": T1}, {"col": 4}], key=lambda c: c["col"])] == [4, T1]


def test_fill_slots_drop_table_cols():
    got = _by_col([(2, 1, "", "天"), (T1, 1, "", "地")])
    assert list(got) == [2]


def test_map_columns_ignores_table_carriers():
    only = C.map_columns([(T1, "天地玄黃")], [], 0, 0)
    assert only.base is None
    assert C.leaf_col_shift([(T1, "天地玄黃"), (T2, "宇宙洪荒")], [], 0) == (0, 0)


def _rec(i, channel="iron", prov="lib", admit=True, ev=None):
    return NS(id=f"b:1:{i}", char="土", admit=admit, channel=channel, provenance=prov, evidence=dict(ev or {}), doubts=[])


def test_table_hold_demotes_machine_keeps_human_and_body():
    a, h = _rec("x"), _rec("y", channel="human", prov="human", ev={"pin_level": "human"})
    body = _rec("z")
    res = NS(columns=[NS(col=T1, chars=[a, h]), NS(col=3, chars=[body])])
    assert table_hold_pass(NS(log=lambda m: None), 1, res) == 1
    assert not a.admit and a.channel is None and a.evidence["table_hold"] == "iron"
    assert a.evidence["demoted_from"]["by"] == "table_hold" and not a.doubts
    assert h.admit and body.admit


def test_page_pos_orders_mixed_page_by_layout_position():
    """半文半表页：char_index 的 col_x／strip_x（键是字符串）进来后按版面位置穿插排；没字段＝按列号，行为不变。"""
    from open_guji_cv.clustering.col_order import page_pos
    cols = [NS(col=c) for c in (1, 2, T1, T2)]
    pc = NS(col_x={"1": 900.0, "2": 100.0}, strip_x={"101": 500.0, "102": 300.0})
    with page_pos(pc):
        assert [c.col for c in sort_cols(cols)] == [2, T2, T1, 1]
        assert last_col(cols).col == 1                          # 正文列 1 在最左（x_tr 最大）＝最后读
        assert [c.col for c in sort_cols([NS(col=3), NS(col=1)])] == [1, 3]      # 无表格列的页不看坐标
        assert [c.col for c in sort_cols(cols, col_x={1: 0.0, 2: 1.0}, strip_x={101: 2.0, 102: 3.0})] == [1, 2, T1, T2]   # 显式传参优先
    assert [c.col for c in sort_cols(cols)] == [1, 2, T1, T2]    # 出了 with 回退
    with page_pos(NS(col_x={}, strip_x={})), page_pos(None):
        assert [c.col for c in sort_cols(cols)] == [1, 2, T1, T2]


def test_page_pos_missing_coordinate_falls_back():
    from open_guji_cv.clustering.col_order import page_pos
    cols = [NS(col=c) for c in (1, 2, T1)]
    with page_pos(NS(col_x={"1": 900.0}, strip_x={"101": 500.0})):      # 缺列 2 的坐标：退回正文在前
        assert [c.col for c in sort_cols(cols)] == [1, 2, T1]
