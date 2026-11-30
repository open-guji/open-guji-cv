"""`row_segment.jiazhu_pair_check`（CV2 2026-11-30，脉经第 2 册）：雙行小注段里左右结构大字（鹹、指、刺、脉）摘出来按整格切；
笔画宽比本列正文大字细得多的（小字「脉｜明」、每半上下两字粘连）不摘。缺省关、不进参数哈希。"""
import inspect

import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as J
from open_guji_cv.steps.row_segment import RowSegmentParams


def _glyph(h: int, w: int, sw: int, stacked: bool = False) -> np.ndarray:
    """左右两半各一组竖笔＋横笔（笔画宽 sw）；stacked＝每半上下两个字、中间留白带。"""
    p = np.full((h, w), 255, np.uint8)
    for x0, x1 in ((10, w // 2 - 8), (w // 2 + 8, w - 10)):
        spans = [(5, h // 2 - 12), (h // 2 + 12, h - 5)] if stacked else [(5, h - 5)]
        for y0, y1 in spans:
            p[y0:y1, x0:x0 + sw] = 0
            p[y0:y1, x1 - sw:x1] = 0
            for y in (y0, (y0 + y1) // 2, y1 - sw):
                p[y:y + sw, x0:x1] = 0
    return p


def _body(sw: int) -> np.ndarray:
    p = np.full((150, 180), 255, np.uint8)
    p[10:140, 85:85 + sw] = 0
    for y in (20, 70, 120):
        p[y:y + sw, 20:160] = 0
    return p


def test_default_off_not_in_dump_and_signature():
    from open_guji_cv.impl.keben import row_boundaries as RB
    assert "jiazhu_pair_check" not in RowSegmentParams(jiazhu_pair_check=False).model_dump(context={"hash": True})
    assert RowSegmentParams().jiazhu_pair_check is True                                   # 11-30 起缺省开
    assert RowSegmentParams(jiazhu_pair_check=True).model_dump()["jiazhu_pair_check"] is True
    assert "jiazhu_pair_check" in inspect.signature(RB.segment_column).parameters


def test_geometry_whole_vs_stacked():
    assert J.pair_is_whole_char(_glyph(150, 180, 8))
    assert not J.pair_is_whole_char(_glyph(150, 180, 8, stacked=True))


def test_whole_char_cells_by_stroke_width():
    patches = {1: _body(8), 2: _body(8), 3: _body(9), 4: _glyph(150, 180, 8), 5: _glyph(150, 180, 3),
               6: _glyph(150, 180, 3, stacked=True), 7: _glyph(150, 180, 8)}
    runs = {4: 90.0, 5: 90.0, 6: 90.0, 7: 90.0}
    body = {1, 2, 3}
    # 4 粗笔整字摘；5 细笔（小字）几何像整字也不摘；6 上下两字不摘；7 段尾收编的右半单字不查
    assert J.whole_char_cells(runs, {7}, patches, body=body) == {4}
    # 本列可比的正文格不到 3 格：不摘
    assert J.whole_char_cells(runs, {7}, patches, body={1, 2}) == set()
