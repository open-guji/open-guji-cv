"""`col_kind.label_strip`：贯通粗黑条＋一小段页码小字的列图认成版心条；贴着黑条的真正文列不中（全上古文 023）。"""
import numpy as np

from open_guji_cv.seg.col_kind import label_strip


def _img(text_rows):
    g = np.full((1000, 240), 255, dtype=np.uint8)
    g[:, 40:100] = 0                                   # 贯通粗黑条（占窗宽 0.25）
    for a, b in text_rows:
        for r in range(a, b, 12):                      # 字墨：每 12 行一道横笔（沿列墨占比 ≈1/3，不到粗条门槛）
            g[r:r + 4, 130:200] = 0
    return g


def test_label_only_strip():
    assert label_strip(_img([(40, 160)]), 0, 1000)


def test_body_column_beside_bar_not_strip():
    assert not label_strip(_img([(20, 980)]), 0, 1000)


def test_no_bar_not_strip():
    g = np.full((1000, 240), 255, dtype=np.uint8)
    g[40:160, 130:140] = 0
    assert not label_strip(g, 0, 1000)
