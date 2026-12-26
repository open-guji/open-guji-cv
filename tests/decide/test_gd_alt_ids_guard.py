"""gd_alt_ids_guard：备选列的格不读 4d group_decision 的主切法入口归属（脉经 2:35:5 候→絶）。"""
from open_guji_cv.steps.seed_admit_groups import _is_alt_col_id
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_is_alt_col_id():
    assert _is_alt_col_id("2:35:5:9", {5, 12})
    assert _is_alt_col_id("2:35:12:3b", {5, 12})
    assert not _is_alt_col_id("2:35:6:9", {5, 12})
    assert not _is_alt_col_id("bad", {5})


def test_default_on_enters_params_hash():
    """2026-12-26 Batch B1-2 退役为恒开（_ALWAYS_ON＋_ALWAYS_ON_IN_DUMP）：dump 里照旧为 true，写 false 报错。"""
    import pytest
    assert "gd_alt_ids_guard" not in SeedAdmitParams.model_fields
    assert SeedAdmitParams().model_dump()["gd_alt_ids_guard"] is True
    assert SeedAdmitParams(gd_alt_ids_guard=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(gd_alt_ids_guard=False)
