"""gd_alt_ids_guard：备选列的格不读 4d group_decision 的主切法入口归属（脉经 2:35:5 候→絶）。"""
from open_guji_cv.steps.seed_admit_groups import _is_alt_col_id
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_is_alt_col_id():
    assert _is_alt_col_id("2:35:5:9", {5, 12})
    assert _is_alt_col_id("2:35:12:3b", {5, 12})
    assert not _is_alt_col_id("2:35:6:9", {5, 12})
    assert not _is_alt_col_id("bad", {5})


def test_default_on_enters_params_hash():
    """缺省开（CV0 2026-12-01）：进参数 dump，seed_admit 指纹变；写 false 退回旧行为，指纹再变。"""
    from open_guji_cv.core.engine import params_hash
    on, on2, off = SeedAdmitParams(), SeedAdmitParams(gd_alt_ids_guard=True), SeedAdmitParams(gd_alt_ids_guard=False)
    assert on.gd_alt_ids_guard is True and on.model_dump()["gd_alt_ids_guard"] is True
    assert params_hash(on) == params_hash(on2) != params_hash(off)
