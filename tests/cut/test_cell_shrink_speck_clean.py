"""cell_shrink `speck_clean`（字格背景污点去噪，CV2 2026-11-30）：判据 `speck_clean_mask` 与开关不进 dump。"""
import numpy as np

from open_guji_cv.steps.cell_shrink import CellShrinkParams, SpeckCleanParams, speck_clean, speck_clean_mask


def _patch(h=100, w=100):
    g = np.full((h, w), 255, np.uint8)
    g[30:80, 30:70] = 0                         # 字身
    return g


def test_far_small_speck_erased_body_kept():
    g = _patch()
    g[5:8, 90:93] = 0                           # 右上角孤立墨点 9px，离字身远
    m = speck_clean_mask(g, SpeckCleanParams())
    assert m[5:8, 90:93].all() and not m[30:80, 30:70].any()
    out = speck_clean(g, SpeckCleanParams())
    assert (out[5:8, 90:93] == 255).all() and (out[30:80, 30:70] == 0).all()
    assert (g[5:8, 90:93] == 0).all()           # 不改原图


def test_near_dot_kept():
    g = _patch()
    g[82:85, 40:43] = 0                         # 贴着字身底（2px 缝）的点：灬、心的点，不擦
    assert not speck_clean_mask(g, SpeckCleanParams()).any()


def test_top_centered_dot_kept_and_switch():
    g = _patch()
    g[10:14, 48:52] = 0                         # 字身之上居中的點（主、言）
    assert not speck_clean_mask(g, SpeckCleanParams()).any()
    assert speck_clean_mask(g, SpeckCleanParams(top_dot=False))[10:14, 48:52].all()


def test_thin_stroke_tip_kept_and_big_blob_kept():
    g = _patch()
    for i in range(16):                         # 斜向细长的断笔尖（长 16、宽 1）
        g[85 + i // 2, 5 + i] = 0
    g[2:12, 85:97] = 0                          # 120px 大块：超过面积上限，不当污点
    assert not speck_clean_mask(g, SpeckCleanParams()).any()


def test_clean_patch_unchanged_same_object():
    g = _patch()
    assert speck_clean(g, SpeckCleanParams()) is g
    blank = np.full((20, 20), 255, np.uint8)
    assert speck_clean(blank, SpeckCleanParams()) is blank


def test_off_switch_not_in_dump():
    assert "speck_clean" not in CellShrinkParams().model_dump()
    d = CellShrinkParams(speck_clean=SpeckCleanParams()).model_dump()
    assert d["speck_clean"]["area"] == 0.004


def test_denoise_bench_judge():
    from open_guji_cv.eval.benches.cut_denoise import judge
    E = np.zeros((10, 10), bool); E[1, 1] = E[8, 8] = True
    none = np.zeros_like(E)
    assert judge(E, E, "clean")["ok"] and not judge(none, E, "clean")["ok"]     # 关着＝没擦全
    more = E.copy(); more[5, 5] = True
    assert judge(more, E, "clean")["new_px"] == 1 and not judge(more, E, "clean")["ok"]
    assert judge(E, E, "cut")["cut"] and not judge(none, E, "cut")["cut"]
    S = np.zeros_like(E); S[8, 8] = True                                        # 只有 (8,8) 是笔画
    sub = np.zeros_like(E); sub[1, 1] = True
    assert judge(sub, E, "cut", S)["ok"] and judge(E, E, "cut", S)["cut"]
    assert judge(none, E, "stain")["ok"]                                       # 污渍格不要求擦全


def test_thick_dot_kept_by_thin_guard():
    g = np.full((100, 100), 255, np.uint8)
    g[30:80, 47:53] = 0                         # 笔画粗 6px 的竖
    g[30:36, 20:70] = 0                         # 横
    g[88:94, 10:16] = 0                         # 离字身远、和笔画一样粗的点（灬、丶）：不擦
    g[5, 90] = g[6, 91] = 0                     # 细碎墨点：擦
    m = speck_clean_mask(g, SpeckCleanParams())
    assert not m[88:94, 10:16].any() and m[5, 90] and m[6, 91]
    assert speck_clean_mask(g, SpeckCleanParams(thin=0))[88:94, 10:16].all()
