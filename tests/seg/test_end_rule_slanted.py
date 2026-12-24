"""end_rule_trim.ext_top：斜线线头补认（frame_rows 认不出的斜框线）。"""
import numpy as np

from open_guji_cv.seg.end_rule import EndRuleTrimParams, end_rule_trim_box


def _page():
    ink = np.zeros((400, 300), np.uint8)
    ink[100:180, 120:160] = 1                       # 字身
    for x in range(40, 260):                         # 斜线：从框底内 3 行起向右下斜出框外
        y = 197 + (x - 40) // 20
        ink[y:y + 2, x] = 1
    return ink


def test_slanted_head_trimmed_only_when_enabled():
    ink = _page()
    bbox = (300 - 1 - 260, 90, 300 - 1 - 40, 200)    # 右上坐标：x0=W-1-x1
    off, _ = end_rule_trim_box(ink, bbox, "tail", (40, 260), 200, EndRuleTrimParams())
    on, _ = end_rule_trim_box(ink, bbox, "tail", (40, 260), 200, EndRuleTrimParams(ext_top=0.06))
    assert off is None
    assert on is not None and on < 200
