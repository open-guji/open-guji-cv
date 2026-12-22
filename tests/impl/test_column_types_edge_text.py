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


def _page(banxin: bool):
    import numpy as np
    W = H = 1000
    g = np.full((H, W), 255, np.uint8)

    def band(xa, xb, y0=0.1, y1=0.9, step=40):
        for x in range(xa + 20, xb - 20, 30):
            for y in range(int(H * y0), int(H * y1), step):
                g[y:y + 22, x:x + 12] = 0                      # 字块
    return g, band


def test_strip_beside_banxin_flags_missing_text_column():
    from open_guji_cv.impl.keben.column_types import strip_beside_banxin
    g, band = _page(True)
    W = 1000
    xs = [100, 200, 300, 400, 500, 600, 700, 800]            # 右上原点；图 x = W-1-x
    for a, b in zip(xs, xs[1:]):                              # 窗 x_new[a,b] → 图 [W-1-b, W-1-a]
        if (a, b) == (700, 800):                              # 版心窗：只有上段有字
            band(W - 1 - b, W - 1 - a, 0.06, 0.28)
        else:
            band(W - 1 - b, W - 1 - a)
    band(W - 1 - 100, W)                                      # 对侧最外线外（x_new 0..100）还有一列字没进窗
    assert strip_beside_banxin(g, xs, 100, 900)


def test_strip_beside_banxin_quiet_on_normal_page():
    from open_guji_cv.impl.keben.column_types import strip_beside_banxin
    g, band = _page(False)
    W = 1000
    xs = [100, 200, 300, 400, 500, 600, 700, 800]
    for a, b in zip(xs, xs[1:]):
        band(W - 1 - b, W - 1 - a)
    assert strip_beside_banxin(g, xs, 100, 900) is None
