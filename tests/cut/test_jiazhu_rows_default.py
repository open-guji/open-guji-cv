# -*- coding: utf-8 -*-
"""row_segment.jiazhu_rows：开关清理批 6A 已退役（固定开，登记在 core/retired_params.py）。"""
from __future__ import annotations

import pytest

from open_guji_cv.core import retired_params as rp
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_jiazhu_rows_retired():
    assert "jiazhu_rows" not in RowSegmentParams.model_fields
    assert rp.RETIRED["row_segment.jiazhu_rows"].value is True
    assert rp.check_layer({"row_segment": {"jiazhu_rows": True}}, "test") == {"row_segment": {}}
    with pytest.raises(rp.RetiredParamError):
        rp.check_layer({"row_segment": {"jiazhu_rows": False}}, "test")
