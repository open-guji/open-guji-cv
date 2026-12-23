"""cell_shrink.jiazhu_keep_residue：缺省关；关着不进指纹（产物逐字节同）。"""
from open_guji_cv.steps import cell_shrink
from open_guji_cv.steps.cell_shrink import CellShrinkParams


def test_default_off_and_dropped_from_hash_when_off():
    p = CellShrinkParams()
    assert p.jiazhu_keep_residue is True              # 2026-12-21 起缺省开
    assert "jiazhu_keep_residue" in cell_shrink._DROP_IF_ON
    assert "jiazhu_keep_residue" not in p.model_dump()
    assert CellShrinkParams(jiazhu_keep_residue=False).model_dump()["jiazhu_keep_residue"] is False
