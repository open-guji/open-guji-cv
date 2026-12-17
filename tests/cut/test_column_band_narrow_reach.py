"""column_band.stroke_guard_narrow_reach：离边远的窄条不凭窄判成界行（殿本 18:107:4:11b 竖笔尾被抹）。"""
import numpy as np

from open_guji_cv.steps import column_band as cb
from open_guji_cv.steps.column_band import ColumnBandParams, bar_kwargs


def _col() -> np.ndarray:
    img = np.full((1440, 185), 255, np.uint8)
    img[:, 0:3] = 0                       # 左边的界行
    for y in range(0, 1440, 120):         # 正文字块，让投影像一列字
        img[y:y + 90, 60:150] = 0
    img[1210:1235, 40:49] = 0             # 一笔离边 0.22 列宽的竖笔（9px 宽、只占 25 行）
    return img


def _stroke_left(**kw) -> int:
    p = ColumnBandParams(stroke_guard=0.35, stroke_guard_rows=0.5, inner_bar_span=False, **{"stroke_guard_inner_ink": 0.0, **kw})   # inner_bar_span 12-06 起缺省开、stroke_guard_inner_ink 12-17 起缺省开（也会留下这笔），这里只测 reach
    _, _, out = cb.band_strip(_col(), p.ink_threshold, **bar_kwargs(p))
    return int((out[1210:1235, 40:49] < 128).sum())


def test_default_keeps_old_behaviour_param_not_in_dump():
    p = ColumnBandParams(stroke_guard=0.35)
    assert "stroke_guard_narrow_reach" not in p.model_dump()
    assert "stroke_guard_narrow_reach" in ColumnBandParams(stroke_guard=0.35, stroke_guard_narrow_reach=0.23).model_dump()


def test_reach_keeps_far_narrow_stroke():
    base = _stroke_left()
    kept = _stroke_left(stroke_guard_narrow_reach=0.23)
    assert kept == 25 * 9
    assert base < kept                    # 缺省仍旧：窄条被当界行抹（本合成图上若不抹，说明合成图没复现，改图而不是改断言）
