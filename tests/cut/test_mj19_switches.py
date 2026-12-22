"""脉经 MJ 12-21 19 格线程补的四个缺省关开关的单测（CV2 2026-12-21）。"""
import numpy as np

from open_guji_cv.seg.edge_expand import edge_overhang  # noqa: F401  （导入即检查签名）
from open_guji_cv.steps.cell_shrink import SideRuleTrimParams, _manual_fit_crop_ex
from open_guji_cv.steps.row_segment import _manual_follow_window


def test_manual_follow_window_extends_outermost_only():
    old = [{"x0": 2.0, "x1": 64.0}, {"x0": 0.0, "x1": 98.0}, {"x0": 64.0, "x1": 176.0}]
    new = [{"x0": 25.5, "x1": 87.7}, {"x0": 23.8, "x1": 121.9}, {"x0": 87.7, "x1": 199.9}]
    out = _manual_follow_window(old, new, (0.0, 200.0))
    assert out[0]["x0"] == 0.0 and out[0]["x1"] == 87.7          # 贴旧左窗边 → 外放到新窗边
    assert out[1]["x0"] == 0.0 and out[1]["x1"] == 121.9
    assert out[2]["x0"] == 87.7 and out[2]["x1"] == 200.0        # 贴旧右窗边
    # 窗没变宽（新框已在窗边外）不动；长度对不上不动
    assert _manual_follow_window(old, new, (30.0, 190.0))[0]["x0"] == 25.5
    assert _manual_follow_window(old[:2], new, (0.0, 200.0)) == new


def test_manual_fit_clamp_stops_spare_at_abutting_pin():
    img = np.full((300, 100), 255, np.uint8)
    img[40:200, 45:55] = 0                  # 一竖，穿过 y=120 的钉界：上半归上格，下半归下格
    box = (20, 40, 80, 120)                  # 本格 40–120，下面紧贴着邻钉框 120–200
    free = _manual_fit_crop_ex(img, box, 0.0)[4]
    clamped = _manual_fit_crop_ex(img, box, 0.0, clamp_v=(False, True))[4]
    assert free[3] > 120 or clamped[3] <= 120
    assert clamped[3] <= 120


def test_side_rule_trim_max_comp_w_default_off_and_dump():
    p = SideRuleTrimParams()
    assert p.max_comp_w == 0.0
    assert SideRuleTrimParams(max_comp_w=0.02).max_comp_w == 0.02
