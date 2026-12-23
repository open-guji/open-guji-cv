"""字间界线判官 `impl/keben/boundary_net.refine_bounds`：不加载模型（打分函数换成按图里写死的「真缝」给分），只测重排逻辑。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.keben import boundary_net as bn
from open_guji_cv.impl.keben.row_boundaries import Cell


def _col(blocks, h=700, w=60):
    """白底列图，blocks＝[(y0, y1)] 涂黑的横条（当字）。"""
    img = np.full((h, w), 255, np.uint8)
    for a, b in blocks:
        img[a:b, 10:50] = 0
    return img


def _cells(bounds, kinds=None):
    kinds = kinds or ["char"] * (len(bounds) - 1)
    return [Cell(slot=i + 1, y0=a, y1=b, x0=0, x1=60, kind=k) for i, (a, b, k) in enumerate(zip(bounds, bounds[1:], kinds))]


def _fake_score(true_cuts):
    def f(name, gcol, ys, period):
        return np.array([0.99 if min(abs(y - t) for t in true_cuts) <= 4 else 0.01 for y in ys])
    return f


def test_moves_line_out_of_intra_char_gap(monkeypatch):
    # 字 3 是上下两块（170–200、212–290），现线 206 落在它的字内白缝；真缝在 160
    img = _col([(10, 90), (110, 150), (170, 200), (212, 290), (310, 390), (410, 490)])
    bounds = [5.0, 100.0, 206.0, 300.0, 400.0, 500.0]
    monkeypatch.setattr(bn, "score", _fake_score([100, 160, 300, 400]))
    out = bn.refine_bounds("x", img, (0, 60), _cells(bounds), 100.0, p_old=0.05)
    assert out is not None
    moves, log = out
    assert [j for j, _ in moves] == [1]
    assert abs(moves[0][1] - 160) <= 6


def test_keeps_confident_lines(monkeypatch):
    img = _col([(10, 90), (110, 190), (210, 290), (310, 390), (410, 490)])
    bounds = [5.0, 100.0, 200.0, 300.0, 400.0, 500.0]
    monkeypatch.setattr(bn, "score", _fake_score([100, 200, 300, 400]))
    assert bn.refine_bounds("x", img, (0, 60), _cells(bounds), 100.0, p_old=0.05) is None


def test_skips_columns_with_jiazhu(monkeypatch):
    img = _col([(10, 90), (110, 190), (210, 290), (310, 390), (410, 490)])
    bounds = [5.0, 100.0, 200.0, 300.0, 400.0, 500.0]
    monkeypatch.setattr(bn, "score", _fake_score([]))
    kinds = ["char", "char", "jiazhu_a", "char", "char"]
    assert bn.refine_bounds("x", img, (0, 60), _cells(bounds, kinds), 100.0, p_old=0.05) is None


def test_mixed_refines_char_run_beside_jiazhu(monkeypatch):
    # 前四格正文、后两格小注：mixed 开时正文段里落在字内白缝的线照样挪，正文｜小注那条线不动
    img = _col([(10, 90), (110, 150), (170, 200), (212, 290), (310, 390), (410, 490), (510, 590)])
    bounds = [5.0, 100.0, 206.0, 300.0, 400.0, 500.0, 600.0]
    kinds = ["char", "char", "char", "char", "jiazhu_a", "jiazhu_a"]
    monkeypatch.setattr(bn, "score", _fake_score([100, 160, 300, 500]))
    cells = _cells(bounds, kinds)
    assert bn.refine_bounds("x", img, (0, 60), cells, 100.0, p_old=0.05) is None
    out = bn.refine_bounds("x", img, (0, 60), cells, 100.0, p_old=0.05, mixed=True)
    assert out is not None
    moves, _ = out
    assert [j for j, _ in moves] == [1]
    assert abs(moves[0][1] - 160) <= 6


def test_swap_drops_split_line_and_splits_tall_cell(monkeypatch):
    # 首字 A 被 50 劈成两格，下面 D、E 两个扁字挤在 300–430 一格：去掉 50、在 D｜E 缝里补线，格数不变
    img = _col([(10, 90), (110, 190), (210, 290), (310, 358), (372, 420), (440, 520), (540, 620)], h=700)
    bounds = [5.0, 50.0, 100.0, 200.0, 300.0, 430.0, 530.0, 630.0]
    monkeypatch.setattr(bn, "score", _fake_score([100, 200, 300, 365, 430, 530]))
    cells = _cells(bounds)
    out0 = bn.refine_bounds("x", img, (0, 60), cells, 100.0, p_old=0.05)
    assert out0 is None
    out = bn.refine_bounds("x", img, (0, 60), cells, 100.0, p_old=0.05, swap=1)
    assert out is not None
    moves, _ = out
    new = [50.0, 100.0, 200.0, 300.0, 430.0, 530.0]
    for j, y in moves:
        new[j] = y
    assert new[:3] == [100.0, 200.0, 300.0]
    assert abs(new[3] - 365) <= 6 and new[4:] == [430.0, 530.0]


def test_cross_hint_marks_only_components_crossing_the_line():
    """两通道版的提示通道：横跨中线的连通块整块亮；中线落在白缝里全 0。"""
    import numpy as np
    from open_guji_cv.impl.keben import boundary_net as BN
    g = np.full((300, 60), 255, np.uint8)
    g[100:140, 20:40] = 0
    g[140:180, 20:40] = 0                       # 两块上下相触：线在 140 劈开连着的墨
    win = BN._window(g, 140, 60, 255)
    h = BN.cross_hint(win, 60)
    assert h.shape == win.shape and int((h > 0).sum()) == 40 * 20 * 2
    g[139:141, :] = 255                          # 中间有白缝：线落在缝里
    assert not BN.cross_hint(BN._window(g, 140, 60, 255), 60).any()
    p = BN.patch2(g, 140, 60)
    assert p.shape == (2, BN.PH, BN.PW) and p.dtype == np.uint8


def test_tensor_inverts_only_gray_channel():
    import pytest
    pytest.importorskip("torch")          # tensor() 返回 torch 张量；没装 torch 的环境跳过（只放这一条，同文件别的测试不依赖 torch）
    import numpy as np
    from open_guji_cv.impl.keben import boundary_net as BN
    x = np.zeros((1, 2, 4, 4), np.uint8)
    x[:, 0] = 255                                # 白纸
    x[:, 1] = 255                                # 提示全亮
    t = BN.tensor(x, 2)
    assert float(t[0, 0].max()) == 0.0 and float(t[0, 1].min()) == 1.0
    t1 = BN.tensor(x[:, 0], 1)
    assert tuple(t1.shape) == (1, 1, 4, 4) and float(t1.max()) == 0.0
