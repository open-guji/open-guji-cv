"""`alt_slot_guard`（CV4 2026-11-30，脉经 2:23:10 类）：备选列格号与主切法同一物理位置错位的列不挑。

- 按 y 位置配对，备选格号（slot，不看 a/b）不在配到的主切法格号里＝错位；
- 主切法一格、备选并排 a/b 两个小注（同 slot）不算错位（2:23:10 备选是对的）；
- 关时（缺省）不进 seed_admit 参数 dump，指纹不变。
"""

from __future__ import annotations

from types import SimpleNamespace as NS

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类与步骤
from open_guji_cv.steps.seed_admit_altcut import shifted_alt_cols
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _cell(slot, sub, y0, y1):
    return NS(slot=slot, sub=sub, y0=y0, y1=y1)


def _page(main_cells, alt_cells, col=10):
    return NS(columns=[NS(col=col, cells=main_cells)], alt_columns=[NS(col=col, cells=alt_cells)])


def _col(n, top=0, h=100):
    return [_cell(i + 1, None, top + i * h, top + (i + 1) * h) for i in range(n)]


def test_extra_head_cell_flagged():
    # 2:23:10：备选顶上多一格（版框上沿的墨，0–101），后面格框与主切法重合、格号整体大 1
    main = _col(20, top=100)
    alt = [_cell(1, None, 0, 101)] + [_cell(i + 2, None, 100 + i * 100, 200 + i * 100) for i in range(20)]
    assert shifted_alt_cols(_page(main, alt), {10}) == {10}
    assert shifted_alt_cols(_page(main, alt), {10}, shift_min=25) == set()


def test_negative_offset_and_small_shift_not_flagged():
    main = _col(20)
    # 备选少切头部三格、格号从 1 起：偏小，不拦（读得通顺的 6:7 一类）
    alt_neg = [_cell(i + 1, None, 300 + i * 100, 400 + i * 100) for i in range(17)]
    assert shifted_alt_cols(_page(main, alt_neg), {10}) == set()
    # 只有尾部多一格：偏移格数不到 ALT_SHIFT_MIN，不拦
    alt_small = _col(19) + [_cell(21, None, 1900, 2000)]
    assert shifted_alt_cols(_page(main, alt_small), {10}) == set()


def test_note_pair_same_slot_not_flagged():
    # 2:23:10：主切法 5 是单格「贓」，备选 5a/5b 并排小注，格号同为 5
    main = [_cell(4, None, 0, 100), _cell(5, None, 100, 200), _cell(6, None, 200, 300)]
    alt = [_cell(4, None, 0, 100), _cell(5, "a", 100, 200), _cell(5, "b", 100, 200), _cell(6, None, 200, 300)]
    assert shifted_alt_cols(_page(main, alt), {10}) == set()


def test_only_candidate_cols_and_missing_cells():
    main = [_cell(1, None, 0, 100), _cell(2, None, 100, 200)]
    alt = [_cell(2, None, 0, 100), _cell(3, None, 100, 200)]
    assert shifted_alt_cols(_page(main, alt), {7}) == set()      # 不是候选列
    assert shifted_alt_cols(None, {10}) == set()
    assert shifted_alt_cols(NS(columns=[], alt_columns=[]), {10}) == set()
    assert shifted_alt_cols(_page(main, [_cell(1, None, 500, 600)]), {10}) == set()   # 配不到主切法格不判


def test_mid_column_shift_not_flagged():
    # 75:3／69:5 一类：备选在列中段劈字／并字，格号从第 6 格起后挪 ≥10 格，但不是列头多一格——不拦
    main = _col(20)
    alt = _col(5) + [_cell(i + 2, None, 400 + i * 100, 500 + i * 100) for i in range(15)]
    assert shifted_alt_cols(_page(main, alt), {10}) == set()


def test_param_default_on_not_in_dump():
    """2026-12-26 退役为恒开（_ALWAYS_ON，不进 dump／指纹）：写 true 照读，写 false 报错。"""
    import pytest
    assert "alt_slot_guard" not in SeedAdmitParams.model_fields
    assert "alt_slot_guard" not in SeedAdmitParams().model_dump()
    assert SeedAdmitParams(alt_slot_guard=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(alt_slot_guard=False)


def test_model_origin_column_not_flagged():
    """模型切的备选列不查格号错位；同一列换成旧来源照拦。"""
    main = _col(20, top=100)
    pg = _page(main, [_cell(1, None, 0, 101)] + [_cell(i + 2, None, 100 + i * 100, 200 + i * 100) for i in range(20)])
    assert shifted_alt_cols(pg, {10}) == {10}
    pg.alt_columns[0].origin = "model"
    assert shifted_alt_cols(pg, {10}) == set()
