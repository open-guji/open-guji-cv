"""`select_frame_pair`：右端点是又宽又弱的字带时只换右端点为外侧约一列距内的细实线（全上古文 001 p8/p76 右缘）。"""
from open_guji_cv.seg.grid import band_end_outer_rule, select_frame_pair
from open_guji_cv.seg.lines import LineMatch


def _m(x, score, width):
    return LineMatch(position=float(x), slope=0.0, score=float(score), width=float(width), proj=float(score) * 10)


def _pool(with_rule):
    # 13 个槽（n_lines=14）：左框 470，列距 ≈236；右侧字带 3398（宽 125 分 13），真框细线 3521（宽 6 分 507）
    pool = [_m(470 + k * 225.5, 300, 5) for k in range(1, 8)]          # 左半的细界行，给字带对撑出更高的支持数
    pool += [_m(470, 24, 78), LineMatch(position=3398.0, slope=0.0, score=13.0, width=125.0, proj=99999.0)]   # 字带投影大，原选对挑它
    if with_rule:
        pool.append(_m(3521, 507, 6))
    return pool


def test_band_end_replaced_by_thin_rule():
    pool = _pool(True)
    a, b = select_frame_pair(pool, 14, 236.0)
    assert round(b.position) == 3398 and round(a.position) == 470      # 选对不变，内部槽位照旧
    assert round(band_end_outer_rule(pool, a, b, 14, 236.0).position) == 3521


def test_band_end_kept_without_outer_rule():
    pool = _pool(False)
    a, b = select_frame_pair(pool, 14, 236.0)
    assert round(b.position) == 3398 and band_end_outer_rule(pool, a, b, 14, 236.0) is None
