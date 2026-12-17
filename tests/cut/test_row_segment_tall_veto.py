"""row_segment.tall_cell_veto（批 B 格高③）：缺省关且不进参数 dump。"""
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_tall_cell_veto_default_off_not_dumped():
    p = RowSegmentParams()
    assert p.tall_cell_veto == 0.0
    assert "tall_cell_veto" not in p.model_dump()


def test_tall_cell_veto_on_in_dump():
    assert RowSegmentParams(tall_cell_veto=1.5).model_dump().get("tall_cell_veto") == 1.5
