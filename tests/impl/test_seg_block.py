"""块内切字（impl/seg_block.py）：一维切分和一条短行切成字。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.seg_block import Lane, best_split, is_chip, segment_block, split_line


def _prof(n, *spans):
    p = np.zeros(n)
    for a, b, v in spans:
        p[a:b] = v
    return p


def test_best_split_gap_and_touching():
    assert best_split(_prof(300, (10, 90, 20), (110, 190, 20)), 80)[0] == [(10, 90), (110, 190)]
    # 挨着、中间只剩一点墨：在谷底切
    segs = best_split(_prof(300, (10, 90, 20), (90, 94, 3), (94, 174, 20)), 80)[0]
    assert len(segs) == 2 and 88 <= segs[0][1] <= 96
    assert best_split(np.zeros(50), 20) == ([], 0.0)


def test_best_split_first_size_and_no_cut_through_flat_ink():
    p = _prof(400, (0, 160, 30), (180, 260, 20))
    assert best_split(p, 80, first=160)[0] == [(0, 160), (180, 260)]
    # 一条墨量不变的横画没有谷，不从中间切成两个字
    assert best_split(_prof(200, (20, 150, 10)), 80)[0] == [(20, 150)]


def test_best_split_gap_penalty_separates_two_narrow_lines():
    p = _prof(200, (10, 55, 20), (85, 130, 20))            # 两条窄行，合起来一个字身多点
    assert len(best_split(p, 100)[0]) == 1
    assert len(best_split(p, 100, gap=True)[0]) == 2


def test_segment_block_whole_strokes_and_thin_chars():
    ink = np.zeros((300, 200), bool)
    ink[10:80, 110:180] = True                             # 第一行上字
    ink[70:78, 90:112] = True                              # 它的一笔伸进第二行
    ink[120:130, 110:180] = True                           # 第一行下面一个「一」
    ink[10:70, 20:88] = True                               # 第二行
    ink[200:206, 30:45] = True                             # 第二行里一小截残线
    lanes = [Lane(np.full(300, 100), np.full(300, 199), 1), Lane(np.full(300, 0), np.full(300, 99), 2)]
    out = [(c.line, c.seq, c.box) for c in segment_block(ink, lanes, em=70)]
    assert out == [(1, 1, (90, 10, 180, 80)), (1, 2, (110, 120, 180, 130)), (2, 1, (20, 10, 88, 70))]


def test_is_chip():
    assert is_chip(12, 30, 300, 80) and is_chip(60, 60, 50, 80)
    assert not is_chip(80, 10, 800, 80)                    # 「一」薄但够长


def test_tall_narrow_lane_is_two_small_chars():
    """很窄、又高到行宽 1.6 倍以上的一条（一字高里叠两个小注字），按行宽切成两个字。"""
    prof = np.zeros(140)
    prof[5:62] = prof[66:125] = 30
    assert len(split_line(prof, 110.0, 66.0)[0]) == 2
