"""row_segment.short_cell_retry（批 B T4，2026-12-17）：缺省开，开着不进参数 dump／hash（指纹同改前）；写关的进 dump 之外的参数不丢。"""
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_default_on_not_in_dump():
    p = RowSegmentParams()
    assert p.short_cell_retry is True
    assert "short_cell_retry" not in p.model_dump()
    assert "short_cell_retry" not in p.model_dump(context={"hash": True})


def test_explicit_off_roundtrips():
    p = RowSegmentParams(short_cell_retry=False)
    assert p.short_cell_retry is False
    assert p.model_dump().get("short_cell_retry") is False
