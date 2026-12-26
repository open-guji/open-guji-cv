"""iron_cp_tie：铁证首选与次优异字同在码位组且平局 → 不放行（史記 03:177:5:4b 隠 0.9880／𨼆 0.9910）。"""
from open_guji_cv.steps.seed_admit_pick import _iron_cp_ties
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_tie_same_cp_group():
    cands = [("𨼆", 0.9910), ("隠", 0.9880), ("隱", 0.9715)]
    assert _iron_cp_ties("𨼆", cands) == ["隠"]          # 隱 差 0.0195 > 0.01，不算


def test_no_tie_when_gap_large_or_not_group():
    assert _iron_cp_ties("𨼆", [("𨼆", 0.995), ("隠", 0.95)]) == []
    assert _iron_cp_ties("日", [("日", 0.995), ("曰", 0.99)]) == []      # 日曰 不是码位组（只文意判）


def test_book_canonical_merge_exempt():
    canon = {"𨼆": "隠"}.get
    assert _iron_cp_ties("𨼆", [("𨼆", 0.991), ("隠", 0.988)], lambda c: canon(c, c)) == []


def test_param_default_on_and_hash_neutral():
    import pytest
    assert "iron_cp_tie" not in SeedAdmitParams.model_fields
    assert "iron_cp_tie" not in SeedAdmitParams().model_dump(context={"hash": True})
    assert SeedAdmitParams(iron_cp_tie=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(iron_cp_tie=False)
