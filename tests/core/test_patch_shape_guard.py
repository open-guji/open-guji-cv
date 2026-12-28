# -*- coding: utf-8 -*-
"""字块图尺寸护栏（CV4 2026-12-25，纳兰词 172:6）：页戳只比整页一个值，缓存里混进「别的切分写的图」而戳还对得上时读不出来
（实测：旧包＋第 4 格位置放了第 3 格的图＋原页戳 → 3a 照读不误，读出一格错位）。`RunContext.image("char_patch", …)` 现在核字块图尺寸与现行
char_index 框（bbox_col）尺寸：高度差 > max(3 像素, 15%)（且对页坐标框也对不上）就整页清缓存、按现产物重生；这页本进程只清一次。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.core.step import RunContext
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.utils.image_io import imwrite

K3, K4, K5 = "p0172c06s3", "p0172c06s4", "p0172c06s5"
BOX = {K3: (53, 54), K4: (45, 49), K5: (38, 52)}          # (高, 宽)


def _ctx(tmp_path, step_id=None):
    ctx = object.__new__(RunContext)
    ctx.book = NS(id="01")
    ctx.cache = ImageCache(tmp_path)
    ctx.logs = []
    ctx.log = ctx.logs.append
    ctx._shape_purged = set()
    ctx.step_id = step_id
    ctx.producer = lambda kind: NS(spec=NS(id="cell_shrink"))
    ctx.cache_stamp = lambda kind, key: "S"
    ctx.product = lambda kind, page: NS(columns=[NS(chars=[NS(patch_key=k, bbox_col=(0.0, 100.0, float(w), 100.0 + h)) for k, (h, w) in BOX.items()])])
    ctx.rebuilt = []

    def materialize(kind, key):
        p = ctx.cache.path("01", kind, key)
        if not p.exists():                                  # 缓存没有：按现产物重生（尺寸＝框）
            h, w = BOX[key]
            ctx.cache.put("01", kind, key, np.full((h, w), 200, np.uint8))
            ctx.rebuilt.append(key)
        return p
    ctx.materialize = materialize
    return ctx


def _put(ctx, key, h, w):
    ctx.cache.put("01", "char_patch", key, np.full((h, w), 100, np.uint8))


def test_stale_shape_purges_page_and_regenerates(tmp_path):
    ctx = _ctx(tmp_path)
    _put(ctx, K3, *BOX[K3])
    _put(ctx, K4, *BOX[K3])            # 第 4 格位置放着第 3 格的图（错一格）：高 53 对 45，差 8 > 6.75
    _put(ctx, K5, *BOX[K4])
    img = ctx.image("char_patch", K4)
    assert img.shape == BOX[K4] and int(img[0, 0]) == 200          # 读到的是现产物重生的图
    assert ctx.rebuilt == [K4] and any("整页清掉" in m for m in ctx.logs)
    assert not ctx.cache.path("01", "char_patch", K3).exists() and not ctx.cache.path("01", "char_patch", K5).exists()   # 整页清掉，别的格下次再生
    assert ctx.image("char_patch", K4).shape == BOX[K4] and ctx.rebuilt == [K4]   # 不再循环


def test_matching_shape_untouched(tmp_path):
    ctx = _ctx(tmp_path)
    _put(ctx, K3, 54, 53)               # 高低差 ≤1 像素：正常
    img = ctx.image("char_patch", K3)
    assert int(img[0, 0]) == 100 and ctx.rebuilt == [] and ctx.logs == []


def test_small_difference_within_tolerance(tmp_path):
    ctx = _ctx(tmp_path)
    _put(ctx, K4, BOX[K4][0] + 3, BOX[K4][1] - 3)                  # 差 3 像素：不算
    assert int(ctx.image("char_patch", K4)[0, 0]) == 100 and ctx.rebuilt == []


def test_unknown_key_table_key_and_running_producer_skipped(tmp_path):
    ctx = _ctx(tmp_path)
    ctx.cache.put("01", "char_patch", "p0172c06s9", np.zeros((5, 5), np.uint8))       # char_index 里没有同键格（备选列、并格等）
    ctx.materialize = lambda kind, key: ctx.cache.path("01", kind, key)
    assert ctx.image("char_patch", "p0172c06s9").shape == (5, 5) and ctx.logs == []
    ctx.cache.put("01", "char_patch", "p0012c1020301s3", np.zeros((5, 5), np.uint8))   # 表格页合成列
    assert ctx.image("char_patch", "p0012c1020301s3").shape == (5, 5) and ctx.logs == []
    ctx2 = _ctx(tmp_path / "b", step_id="cell_shrink")                                 # 产出它的步自己在跑：产物还是旧的，不核
    _put(ctx2, K4, *BOX[K3])
    ctx2.materialize = lambda kind, key: ctx2.cache.path("01", kind, key)
    assert ctx2.image("char_patch", K4).shape == BOX[K3] and ctx2.logs == []


def test_other_kinds_not_checked(tmp_path):
    ctx = _ctx(tmp_path)
    ctx.cache.put("01", "column_image", "p0172c06", np.zeros((9, 9), np.uint8))
    ctx.materialize = lambda kind, key: ctx.cache.path("01", kind, key)
    assert ctx.image("column_image", "p0172c06").shape == (9, 9) and ctx.logs == []


def test_error_mode_raises_instead_of_regenerating(tmp_path, monkeypatch):
    """GUJI_PATCH_SHAPE=error（缺省关）：尺寸对不上就停下，不重生；信息里带册号与字块键。"""
    import pytest

    from open_guji_cv.core.step import StaleRenderError
    monkeypatch.setenv("GUJI_PATCH_SHAPE", "error")
    ctx = _ctx(tmp_path)
    _put(ctx, K4, *BOX[K3])
    with pytest.raises(StaleRenderError, match="册 01 p0172c06s4"):
        ctx.image("char_patch", K4)
    assert ctx.rebuilt == [] and ctx.cache.path("01", "char_patch", K4).exists()


def test_degenerate_zero_box_is_not_compared(tmp_path):
    """char_index 里框是占位全 0（测试夹具、没量过框的产物）：不当尺寸比，不清缓存。"""
    ctx = _ctx(tmp_path)
    ctx.product = lambda kind, page: NS(columns=[NS(chars=[NS(patch_key=K4, bbox_col=(0.0, 0.0, 0.0, 0.0))])])
    _put(ctx, K4, *BOX[K4])
    assert ctx.image("char_patch", K4) is not None and ctx.rebuilt == []


def test_width_only_mismatch_is_ignored(tmp_path):
    """字块按列宽裁（带邻列边缘）比框宽很多、高度对得上：不算错配（全唐文等书 R2 字块包实测大量如此）。"""
    ctx = _ctx(tmp_path)
    _put(ctx, K4, BOX[K4][0], BOX[K4][1] + 70)
    assert ctx.image("char_patch", K4).shape[1] == BOX[K4][1] + 70 and ctx.rebuilt == []


def test_height_mismatch_but_page_box_matches_is_ignored(tmp_path):
    """bbox_col 与字块不在同一尺度的书（朱楓林集等）：高度对不上 bbox_col、对得上 bbox_page 就不算。"""
    ctx = _ctx(tmp_path)
    ctx.product = lambda kind, page: NS(columns=[NS(chars=[NS(patch_key=K4, bbox_col=(0.0, 100.0, 30.0, 140.0), bbox_page=(0.0, 0.0, 120.0, 118.0))])])
    _put(ctx, K4, 119, 114)
    assert ctx.image("char_patch", K4) is not None and ctx.rebuilt == []
