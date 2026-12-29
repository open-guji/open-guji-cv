"""`jiazhu_split.seam_prior_snap`（`row_segment.jiazhu_seam_prior`，CV2 2026-12-22）：缝离本列中位缝太远、原缝压墨、中位缝旁更干净时挪过去。"""
import numpy as np

import pytest

from open_guji_cv.core import retired_params as rp
from open_guji_cv.impl.keben import jiazhu_split as js
from open_guji_cv.steps.row_segment import (
    JIAZHU_SEAM_PRIOR,
    JIAZHU_TAIL_WIDEN,
    RowSegmentParams,
)


def _patch(w=190, h=120, ink_cols=(), thick=8):
    """白底图块；ink_cols 里每个 (x0,x1,y0,y1) 画一块黑。"""
    im = np.full((h, w), 255, np.uint8)
    for x0, x1, y0, y1 in ink_cols:
        im[y0:y1, x0:x1] = 0
    return im


def _runs(n=5, seam=95.0):
    return {i: seam for i in range(1, n + 1)}


def test_bad_seam_moved_to_clean_valley_near_median():
    # 第 3 格：原缝 x=130 压在一竖笔上（墨行占比大）；x≈95 附近有 8px 白缝，两侧各一字
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100)]) for i in range(1, 6)}
    patches[3] = _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100), (128, 133, 10, 110)])
    runs = _runs()
    runs[3] = 130.0
    out = js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1)
    assert 91 <= out[3] <= 100
    assert all(out[i] == 95.0 for i in (1, 2, 4, 5))


def test_clean_off_center_seam_untouched():
    # 窄字｜宽字：缝偏离中位但本身干净（原缝墨行占比 0）→ 不动
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100)]) for i in range(1, 6)}
    patches[3] = _patch(ink_cols=[(30, 60, 20, 100), (70, 150, 20, 100)])
    runs = _runs()
    runs[3] = 65.0
    assert js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1) == runs


def test_short_column_and_tail_a_untouched():
    patches = {i: _patch(ink_cols=[(128, 133, 10, 110)]) for i in range(1, 4)}
    runs = {1: 95.0, 2: 95.0, 3: 130.0}
    assert js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1) == runs       # 不足 4 格
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100), (128, 133, 10, 110)]) for i in range(1, 6)}
    runs = _runs()
    runs[3] = 130.0
    assert js.seam_prior_snap(runs, {3}, patches, ref_w=190.0, tol=0.1) == runs         # 段尾单字不动


def test_param_retired_default_off():
    assert "jiazhu_seam_prior" not in RowSegmentParams.model_fields
    assert JIAZHU_SEAM_PRIOR == 0.0
    assert rp.RETIRED["row_segment.jiazhu_seam_prior"].value == 0.0
    assert rp.check_layer({"row_segment": {"jiazhu_seam_prior": 0.0}}, "test") == {"row_segment": {}}
    with pytest.raises(rp.RetiredParamError):
        rp.check_layer({"row_segment": {"jiazhu_seam_prior": 0.1}}, "test")


def test_seam_median_switch_default_off_not_in_dump():
    """换名接回的 `jiazhu_seam_median`：缺省关、不进 dump（指纹不变）；开着才进。"""
    assert RowSegmentParams().jiazhu_seam_median == 0.0
    assert "jiazhu_seam_median" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(jiazhu_seam_median=0.1).model_dump()["jiazhu_seam_median"] == 0.1


# ── jiazhu_tail_widen（单字尾 a 格左缘放宽）──────────────────────────────

def test_tail_left_edge_widens_to_connected_ink():
    p = _patch(ink_cols=[(70, 130, 20, 100)])           # 字墨 70..130，邻格缝在 90
    assert js.tail_left_edge(p, 90.0, max_back=60.0) == 69


def test_tail_left_edge_ignores_dots_and_horizontal_rule():
    p = _patch(ink_cols=[(100, 130, 20, 100), (60, 63, 50, 54)])    # 左边只有 3×4 的点
    assert js.tail_left_edge(p, 90.0, max_back=60.0) is None
    p = _patch(ink_cols=[(100, 130, 20, 100), (0, 190, 112, 119)])  # 通宽横线（版框下沿）
    assert js.tail_left_edge(p, 90.0, max_back=60.0) is None


def test_tail_left_edge_respects_max_back_and_none_when_inside():
    p = _patch(ink_cols=[(45, 130, 20, 100)])
    assert js.tail_left_edge(p, 90.0, max_back=20.0) == 69          # 最多退 20px
    p = _patch(ink_cols=[(95, 130, 20, 100)])                      # 墨都在缝右
    assert js.tail_left_edge(p, 90.0, max_back=60.0) is None


def test_tail_widen_param_retired_default_off():
    assert "jiazhu_tail_widen" not in RowSegmentParams.model_fields
    assert JIAZHU_TAIL_WIDEN == 0.0
    assert rp.RETIRED["row_segment.jiazhu_tail_widen"].value == 0.0
    assert rp.check_layer({"row_segment": {"jiazhu_tail_widen": 0.0}}, "test") == {"row_segment": {}}
    with pytest.raises(rp.RetiredParamError):
        rp.check_layer({"row_segment": {"jiazhu_tail_widen": 0.3}}, "test")
