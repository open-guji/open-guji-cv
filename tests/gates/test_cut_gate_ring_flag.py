"""cut_gate.ring_flag_min 已退役（CV2 批 5）：固定关，不在 CutGateParams 字段与 dump 中。"""
from open_guji_cv.gates.cut_gate import CutGateParams


def test_ring_flag_min_retired():
    assert "ring_flag_min" not in CutGateParams.model_fields
    assert "ring_flag_min" not in CutGateParams().model_dump()
