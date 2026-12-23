"""切列后「疑似中缝切偏」信号（impl/keben/split_signals）：只看竖线宽度。"""
from open_guji_cv.impl.keben.split_signals import split_offset_flag, split_offset_signals

P = 200.0


def _page(widths, left=0.4, right=0.4):
    xs = [left * P]
    for w in widths:
        xs.append(xs[-1] + w * P)
    return xs, xs[-1] + right * P


def test_normal_half_leaf_quiet():
    xs, W = _page([1.0] * 8, 0.45, 0.35)
    assert split_offset_signals(xs, W) == []
    assert split_offset_flag(xs, W) is None


def test_banxin_window_inside_grid():
    xs, W = _page([1.0] * 7 + [0.69], 0.4, 0.4)          # 汉书 23:6 旧拆：版心条进了网格
    assert "版心窄窗进了列网格" in split_offset_signals(xs, W)
    assert split_offset_flag(xs, W).startswith("split_offset_suspect")


def test_whole_column_outside_grid():
    xs, W = _page([1.0] * 8, 0.3, 1.0)
    assert "网格外还有一列宽" in split_offset_signals(xs, W)


def test_benign_half_banxin_at_edge_not_flagged():
    xs, W = _page([1.0] * 7 + [0.33], 1.4, 0.02)         # 贴图边半条版心认成窄窗、对侧外框留白宽
    assert split_offset_signals(xs, W) == []


def test_half_column_pair_and_wide_edge():
    xs, W = _page([0.45, 0.55] + [1.0] * 7, 0.4, 0.4)
    assert "边上一列被劈成两半" in split_offset_signals(xs, W)
    xs, W = _page([1.0] * 7 + [1.5], 0.4, 0.4)
    assert "边列过宽" in split_offset_signals(xs, W)


def test_irregular_or_few_columns_not_judged():
    xs, W = _page([1.0, 0.6, 1.5, 0.7, 1.4, 1.0, 1.0, 1.0])
    assert split_offset_signals(xs, W) is None
    xs, W = _page([1.0] * 5)
    assert split_offset_signals(xs, W) is None


def test_orientation_agnostic():
    xs, W = _page([0.69] + [1.0] * 7, 0.4, 0.4)
    mirrored = [W - x for x in xs]
    assert split_offset_signals(xs, W) == split_offset_signals(mirrored, W)
