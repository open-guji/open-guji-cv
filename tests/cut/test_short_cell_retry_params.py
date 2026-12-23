"""row_segment.short_cell_retry（批 B T4，2026-12-17；CV0 12-17 定改缺省关，按页由页级开关表打开）：缺省关，关时不进参数 dump／hash（指纹同 v0.11.23）；开着进 dump。"""
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_default_off_not_in_dump():
    p = RowSegmentParams()
    assert p.short_cell_retry is True        # 2026-12-21 起缺省开（用户令；此前 12-17 CV0 定缺省关按页开）：开着不进 dump／hash
    assert "short_cell_retry" not in p.model_dump()
    assert "short_cell_retry" not in p.model_dump(context={"hash": True})


def test_on_in_dump_and_hash():
    p = RowSegmentParams(short_cell_retry=False)
    assert p.short_cell_retry is False
    assert p.model_dump().get("short_cell_retry") is False
    assert p.model_dump(context={"hash": True}).get("short_cell_retry") is False
