"""classify_columns 的 col_ink（border_detect.edge_text_wide）：宽 edge 窗里有正文就不判 edge。"""
from open_guji_cv.impl.keben.column_types import classify_columns, column_ink

XS = [100, 507, 709, 914, 1115, 1320, 1524, 1723]       # 首窗 407 ≈ 2 倍列距（三国志 10:165 形态）


def test_wide_edge_without_ink_info_stays_edge():
    assert classify_columns(XS)[0].kind == "edge"


def test_wide_edge_with_text_is_body():
    ink = [0.10, 0.11, 0.10, 0.12, 0.10, 0.11, 0.10]
    assert classify_columns(XS, col_ink=ink)[0].kind == "body"


def test_wide_edge_blank_margin_stays_edge():
    ink = [0.01, 0.11, 0.10, 0.12, 0.10, 0.11, 0.10]
    assert classify_columns(XS, col_ink=ink)[0].kind == "edge"


def test_column_ink_ignores_full_height_black_bar():
    import numpy as np
    g = np.full((200, 300), 255, np.uint8)
    g[:, 0:20] = 0                                       # 页缘整条黑边
    assert column_ink(g, [0, 100, 200], 0, 200)[0] == 0.0
    g[50:60, 120:160] = 0                                # 字
    assert column_ink(g, [0, 100, 200], 0, 200)[1] > 0.0
