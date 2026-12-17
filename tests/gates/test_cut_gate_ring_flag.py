"""cut_gate.ring_flag_min（GUJI-787）：缺省关、不进参数 dump；开了进 dump。"""
from open_guji_cv.gates.cut_gate import CutGateParams


def test_ring_flag_min_default_off_and_not_dumped():
    p = CutGateParams()
    assert p.ring_flag_min == 0.0
    assert "ring_flag_min" not in p.model_dump()


def test_ring_flag_min_on_in_dump():
    p = CutGateParams(ring_flag_min=0.3)
    assert p.model_dump().get("ring_flag_min") == 0.3
