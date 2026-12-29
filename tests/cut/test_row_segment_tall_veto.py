"""row_segment.tall_cell_veto / short_cell_veto / period_frame_check（Stage 2-C 已退役收成模块常量）。"""
from open_guji_cv.core.retired_params import RETIRED
from open_guji_cv.steps.row_segment import (
    PERIOD_FRAME_CHECK,
    SHORT_CELL_VETO,
    TALL_CELL_VETO,
    RowSegmentParams,
)


def test_tall_cell_veto_retired_to_constant():
    p = RowSegmentParams()
    assert TALL_CELL_VETO == 1.55
    assert "tall_cell_veto" not in RowSegmentParams.model_fields
    assert "tall_cell_veto" not in p.model_dump()
    assert RETIRED["row_segment.tall_cell_veto"].value == 1.55
    assert RETIRED["row_segment.tall_cell_veto"].in_dump == "never"


def test_short_cell_veto_retired_to_constant():
    p = RowSegmentParams()
    assert SHORT_CELL_VETO == 0.55
    assert "short_cell_veto" not in RowSegmentParams.model_fields
    assert "short_cell_veto" not in p.model_dump()
    assert RETIRED["row_segment.short_cell_veto"].value == 0.55
    assert RETIRED["row_segment.short_cell_veto"].in_dump == "never"


def test_period_frame_check_retired_to_constant():
    p = RowSegmentParams()
    assert PERIOD_FRAME_CHECK == 0.12
    assert "period_frame_check" not in RowSegmentParams.model_fields
    assert "period_frame_check" not in p.model_dump()
    assert RETIRED["row_segment.period_frame_check"].value == 0.12
    assert RETIRED["row_segment.period_frame_check"].in_dump == "never"
