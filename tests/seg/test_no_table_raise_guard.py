"""row_segment.no_table_raise_guard（2026-12-16，三国志14 去表页 p72：闸给抬头 1 格，21 字列被多切一格、字被劈成两格）：
缺省关、关时不进参数 dump（指纹逐位不变）；开着才出现。逻辑的整册对照见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/。"""
from open_guji_cv.steps.row_segment import RowSegmentParams


def _dump(**kw):
    return RowSegmentParams(**kw).model_dump()


def test_default_off_and_hash_neutral():
    assert RowSegmentParams().no_table_raise_guard is True            # 2026-12-21 起缺省开：开着不进 dump，写 false 才进
    assert "no_table_raise_guard" not in _dump()
    assert "no_table_raise_guard" in _dump(no_table_raise_guard=False)
