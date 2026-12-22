"""row_segment.tall_cell_veto / short_cell_veto / period_frame_check（2026-12-21 起缺省开）：缺省值不进参数 dump，显式覆写才进。"""
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_tall_cell_veto_default_on_not_dumped():
    p = RowSegmentParams()
    assert p.tall_cell_veto == 1.55
    assert "tall_cell_veto" not in p.model_dump()


def test_tall_cell_veto_override_in_dump():
    assert RowSegmentParams(tall_cell_veto=0.0).model_dump().get("tall_cell_veto") == 0.0
    assert RowSegmentParams(tall_cell_veto=1.5).model_dump().get("tall_cell_veto") == 1.5


def test_short_cell_veto_default_on_not_dumped():
    p = RowSegmentParams()
    assert p.short_cell_veto == 0.55 and "short_cell_veto" not in p.model_dump()
    assert RowSegmentParams(short_cell_veto=0.0).model_dump().get("short_cell_veto") == 0.0
    assert RowSegmentParams(short_cell_veto=0.6).model_dump().get("short_cell_veto") == 0.6


def test_period_frame_check_default_on_not_dumped():
    p = RowSegmentParams()
    assert p.period_frame_check == 0.12 and "period_frame_check" not in p.model_dump()
    assert RowSegmentParams(period_frame_check=0.0).model_dump().get("period_frame_check") == 0.0
    assert RowSegmentParams(period_frame_check=0.2).model_dump().get("period_frame_check") == 0.2
