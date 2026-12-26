"""row_segment.short_cell_retry：开关清理批 6A 已退役（固定开，登记在 core/retired_params.py）。"""
import pytest

from open_guji_cv.core import retired_params as rp
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_short_cell_retry_retired():
    assert "short_cell_retry" not in RowSegmentParams.model_fields
    assert rp.RETIRED["row_segment.short_cell_retry"].value is True
    assert rp.check_layer({"row_segment": {"short_cell_retry": True}}, "test") == {"row_segment": {}}
    with pytest.raises(rp.RetiredParamError):
        rp.check_layer({"row_segment": {"short_cell_retry": False}}, "test")
