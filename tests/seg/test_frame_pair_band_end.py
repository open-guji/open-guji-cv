"""`select_frame_pair`：右端点是又宽又弱的字带时换成外侧约一列距内的细实线（全上古文 001 p8/p76 右缘）。"""
from open_guji_cv.seg.grid import select_frame_pair
from open_guji_cv.seg.lines import LineMatch


def _m(x, score, width):
    return LineMatch(position=float(x), slope=0.0, score=float(score), width=float(width), proj=float(score) * 10)


def _pool(with_rule):
    # 13 个槽（n_lines=14）：左框 470，列距 ≈236；右侧字带 3398（宽 125 分 13），真框细线 3521（宽 6 分 507）
    pool = [_m(470 + k * 236.0, 300, 5) for k in range(1, 8)]          # 左半的细界行，给字带对撑出更高的支持数
    pool += [_m(470, 24, 78), _m(3398, 13, 125)]
    if with_rule:
        pool.append(_m(3521, 507, 6))
    return pool


def test_band_end_replaced_by_thin_rule():
    a, b = select_frame_pair(_pool(True), 14, 236.0)
    assert round(b.position) == 3521 and round(a.position) == 470


def test_band_end_kept_without_outer_rule():
    a, b = select_frame_pair(_pool(False), 14, 236.0)
    assert round(b.position) == 3398
