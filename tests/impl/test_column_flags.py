"""页旗 col_missing_beside_banxin 的判据（只加旗；xs 是产物坐标，右上原点）。"""
import numpy as np

from open_guji_cv.impl.keben.column_flags import strip_beside_banxin


def _band(g, xa, xb, y0=0.1, y1=0.9, step=40):
    H = g.shape[0]
    for x in range(xa + 20, xb - 20, 30):
        for y in range(int(H * y0), int(H * y1), step):
            g[y:y + 22, x:x + 12] = 0


def _page():
    return np.full((1000, 1000), 255, np.uint8)


def test_flags_missing_text_column_beside_banxin():
    g, W = _page(), 1000
    xs = [100, 200, 300, 400, 500, 600, 700, 800]            # 右上原点；图 x = W-1-x
    for a, b in zip(xs, xs[1:]):
        if (a, b) == (700, 800):                              # 版心窗：只有上段有字
            _band(g, W - 1 - b, W - 1 - a, 0.06, 0.28)
        else:
            _band(g, W - 1 - b, W - 1 - a)
    _band(g, W - 1 - 100, W)                                  # 对侧最外线外（x_new 0..100）还有一列字没进窗
    assert strip_beside_banxin(g, xs, 100, 900)


def test_flags_mirror_side_is_asymmetric():
    """版心在 x_new 低端、漏列在 x_new 高端外（页图左缘）：防窗墨/余宽的坐标镜像写反。"""
    W = 910
    g = np.full((1000, W), 255, np.uint8)
    xs = [100, 200, 300, 400, 500, 600, 700, 800]
    for a, b in zip(xs, xs[1:]):
        if (a, b) == (100, 200):
            _band(g, W - 1 - b, W - 1 - a, 0.06, 0.28)       # 版心窗只有上段有字
        else:
            _band(g, W - 1 - b, W - 1 - a)
    _band(g, 0, W - 1 - 800)                                  # 图左缘（x_new 高端）还有一列字没进窗
    assert strip_beside_banxin(g, xs, 100, 900)
    h = g.copy()
    h[:, :W - 1 - 800] = 255                                  # 擦掉漏列 → 不出旗
    assert strip_beside_banxin(h, xs, 100, 900) is None


def test_quiet_on_normal_page():
    g, W = _page(), 1000
    xs = [100, 200, 300, 400, 500, 600, 700, 800]
    for a, b in zip(xs, xs[1:]):
        _band(g, W - 1 - b, W - 1 - a)
    assert strip_beside_banxin(g, xs, 100, 900) is None
