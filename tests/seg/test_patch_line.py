"""cell_shrink.patch_line_erase：只擦与字身不连通、贴上下边的扁平细条（T3 带框线，CV2 12-17）。"""
import numpy as np

from open_guji_cv.seg.patch_line import PatchLineEraseParams, patch_line_erase, patch_line_mask
from open_guji_cv.steps.cell_shrink import CellShrinkParams


def _glyph(h=100, w=90):
    g = np.full((h, w), 255, np.uint8)
    g[20:80, 40:50] = 0        # 竖
    g[45:55, 15:75] = 0        # 横（字身，连着竖）
    return g


def test_erases_detached_edge_line_only():
    g = _glyph()
    g[0:2, 5:85] = 0           # 上边脱开的版框残线
    g[97:99, 10:80] = 0        # 下边
    out = patch_line_erase(g, PatchLineEraseParams())
    assert out[0:2].min() == 255 and out[97:99].min() == 255
    assert (out[20:80, 40:50] == 0).all() and (out[45:55, 15:75] == 0).all()   # 字身一像素不动


def test_connected_line_and_pure_horizontal_kept():
    g = _glyph()
    g[78:81, 5:85] = 0         # 连着竖笔的底线：是笔画，不擦
    assert patch_line_erase(g, PatchLineEraseParams()) is g or (patch_line_erase(g, PatchLineEraseParams()) == g).all()
    yi = np.full((30, 90), 255, np.uint8)
    yi[12:18, 5:85] = 0        # 「一」：整块只有一条横
    assert patch_line_mask(yi, PatchLineEraseParams()).sum() == 0


def test_default_on_and_false_disables():
    assert CellShrinkParams().patch_line_erase is not None
    assert "patch_line_erase" in CellShrinkParams().model_dump()
    off = CellShrinkParams(patch_line_erase=False)
    assert off.patch_line_erase is None
    assert off.model_dump()["patch_line_erase"] is False
    assert "patch_line_erase" not in off.model_dump(context={"hash": True})


def _ring(h=100, w=90, broken=True):
    import cv2
    g = np.full((h, w), 255, np.uint8)
    cv2.ellipse(g, (w // 2, h // 2), (w // 2 - 3, h // 2 - 3), 0, 0, 360, 0, 4)
    if broken:                         # 上弧与圈身断开一条缝，且上弧比圈身细：成了「脱开、贴上边、扁而细」的条，旧规则当版框线抹掉
        g[:16, :] = 255
        cv2.ellipse(g, (w // 2, h // 2), (w // 2 - 3, h // 2 - 3), 0, 245, 295, 0, 1)
    return g


def test_ring_circle_sign_not_erased():
    """○ 圈号（含断成两段的）一点不擦；关 keep_ring 才回到旧行为。"""
    g = _ring()
    assert patch_line_mask(g, PatchLineEraseParams(keep_ring=False)).sum() > 0    # 旧行为确实会抹上弧
    assert patch_line_mask(g, PatchLineEraseParams()).sum() == 0
    assert patch_line_mask(_ring(broken=False), PatchLineEraseParams()).sum() == 0


def test_ring_guard_does_not_protect_real_glyph_with_frame_line():
    g = _glyph()
    g[0:2, 5:85] = 0
    assert patch_line_mask(g, PatchLineEraseParams()).sum() > 0     # 普通字带框线照擦
    ri = np.full((100, 90), 255, np.uint8)                          # 「日」类：框里有横，圈心不空
    ri[10:90, 20:25] = 0; ri[10:90, 65:70] = 0; ri[10:14, 20:70] = 0; ri[86:90, 20:70] = 0; ri[48:52, 20:70] = 0
    from open_guji_cv.seg.patch_line import is_ring_like
    assert not is_ring_like((ri < 128).astype(np.uint8), PatchLineEraseParams())
