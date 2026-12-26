"""己已巳 pair 叠字护栏（CV4 2026-12-02）：`flow._pair_pos(same_skip=True)`。"""
from types import SimpleNamespace as NS

from open_guji_cv.groups.flow import FlowConfig, _pair_pos
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _entries(tops, refs=None):
    refs = refs or [None] * len(tops)
    return {i: ([(t, 0.99)] if t else [], rf, ("jys", "lift")) for i, (t, rf) in enumerate(zip(tops, refs))}


def test_default_pairs_dieci_as_ganzhi():
    e = _entries(["已", "已"])
    assert (_pair_pos(e, 0, "jys"), _pair_pos(e, 1, "jys")) == (0, 1)


def test_same_skip_dieci_not_paired():
    for t in ("已", "己", "巳"):
        e = _entries([t, t])
        seq = [NS(char=t, admit=True)] * 2
        assert _pair_pos(e, 0, "jys", same_skip=True, seq=seq) is None
        assert _pair_pos(e, 1, "jys", same_skip=True, seq=seq) is None


def test_same_skip_real_ganzhi_still_paired():
    e = _entries(["己", "巳"])
    seq = [NS(char="己", admit=True), NS(char="巳", admit=True)]
    assert (_pair_pos(e, 0, "jys", same_skip=True, seq=seq), _pair_pos(e, 1, "jys", same_skip=True, seq=seq)) == (0, 1)
    e = _entries(["己", "已"])
    assert _pair_pos(e, 1, "jys", same_skip=True, seq=[NS(char="己", admit=True), NS(char="已", admit=True)]) == 1


def test_same_skip_uses_admit_char_when_no_cands():
    e = _entries([None, None])
    seq = [NS(char="已", admit=True), NS(char="已", admit=True)]
    assert _pair_pos(e, 0, "jys", same_skip=True, seq=seq) is None


def test_same_skip_ref_same_or_admit_same_even_if_tops_differ():
    # 005:123 / 041:150 型：3a 首位 己／已 不同，整理本对位字与放行字都是 巳巳
    e = _entries(["己", "已"], ["巳", "巳"])
    seq = [NS(char="巳", admit=True), NS(char="巳", admit=True)]
    assert _pair_pos(e, 0, "jys", same_skip=True, seq=seq) is None
    e = _entries(["己", "已"])
    assert _pair_pos(e, 0, "jys", same_skip=True, seq=[NS(char="巳", admit=True), NS(char="巳", admit=True)]) is None
    assert _pair_pos(e, 0, "jys", same_skip=True, seq=[NS(char="己", admit=True), NS(char="巳", admit=True)]) == 0


def test_param_off_not_in_dump():
    import pytest
    assert FlowConfig(groups=()).pair_same_skip is False
    assert "group_flow_pair_same_skip" not in SeedAdmitParams.model_fields
    assert "group_flow_pair_same_skip" not in SeedAdmitParams().model_dump()
    assert SeedAdmitParams(group_flow_pair_same_skip=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(group_flow_pair_same_skip=False)
