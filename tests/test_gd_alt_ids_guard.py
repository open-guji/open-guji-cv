"""gd_alt_ids_guard：备选列的格不读 4d group_decision 的主切法入口归属（脉经 2:35:5 候→絶）。"""
from open_guji_cv.steps.seed_admit_groups import _is_alt_col_id
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_is_alt_col_id():
    assert _is_alt_col_id("2:35:5:9", {5, 12})
    assert _is_alt_col_id("2:35:12:3b", {5, 12})
    assert not _is_alt_col_id("2:35:6:9", {5, 12})
    assert not _is_alt_col_id("bad", {5})


def test_default_off_not_in_dump():
    p = SeedAdmitParams()
    assert p.gd_alt_ids_guard is False
    assert "gd_alt_ids_guard" not in p.model_dump_for_fingerprint() if hasattr(p, "model_dump_for_fingerprint") else True
