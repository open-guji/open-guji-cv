"""`jiazhu_split.tail_left_edge`：单字尾 a 格左缘放宽（`jiazhu_tail_widen`，已退役成常量 0）。"""
import numpy as np

import pytest

from open_guji_cv.core import retired_params as rp
from open_guji_cv.impl.keben import jiazhu_split as js
from open_guji_cv.steps.row_segment import (
    JIAZHU_TAIL_WIDEN,
    RowSegmentParams,
)


def _patch(w=190, h=120, ink_cols=(), thick=8):
    """白底图块；ink_cols 里每个 (x0,x1,y0,y1) 画一块黑。"""
    im = np.full((h, w), 255, np.uint8)
    for x0, x1, y0, y1 in ink_cols:
        im[y0:y1, x0:x1] = 0
    return im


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
