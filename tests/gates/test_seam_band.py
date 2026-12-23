"""cut_gate.seam_band_erase：整页横向通栏黑缝抹白（GUJI-792 后汉书 18 等）。"""
import numpy as np

from open_guji_cv.gates.cell_foreign import seam_band_rows
from open_guji_cv.gates.cut_gate import CutGateParams


def _page():
    g = np.full((600, 400), 255, np.uint8)
    g[0:4, :] = 0                       # 版框上横线（在字框范围之外）
    g[200:212, 8:392] = 0               # 通栏粗缝
    g[216:220, 8:200] = 0               # 缝旁残缺行（半宽）
    g[100:104, 50:120] = 0              # 字的横笔（窄）
    return g


def test_seam_band_rows_only_full_width_inside_range():
    r = seam_band_rows(_page(), 128, 20, 580)
    assert r is not None
    assert r[200:212].all() and r[216:220].all()          # 缝＋靠着缝的残缺行
    assert not r[100:104].any() and not r[:5].any()       # 字笔画、版框线不动
    assert seam_band_rows(_page(), 128, 20, 150) is None  # 缝在字框范围之外不动


def test_seam_band_default_on_not_in_dump():
    d = CutGateParams().model_dump()
    assert "seam_band_erase" not in d and "seam_band_frac" not in d       # 缺省开（2026-12-21）：开着不进 dump
    assert CutGateParams().seam_band_erase is True
    assert CutGateParams(seam_band_erase=False).model_dump()["seam_band_erase"] is False
    assert CutGateParams(seam_band_frac=0.8).model_dump()["seam_band_frac"] == 0.8
