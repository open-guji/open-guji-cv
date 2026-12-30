"""`layout_unmerge` 候选守卫（Round 4-C，史記 42:18:8「夷／也／是」）。"""
from open_guji_cv.steps.row_segment import _unmerge_trial_ok


def test_rejects_same_bad_split_when_max_h_grows():
    # 史記 42:18:8：坏格／劈字／格高不匀 0/0/0→0/0/0、穿字 4→3，但最高格 144→150（劈开「是」把「日」并进 13a/b）
    assert not _unmerge_trial_ok((0, 0, 0, 4), (0, 0, 0, 3), 144.0, 150.0)


def test_rejects_worse_uneven():
    # 去掉列首线导致格高不匀 0→1，即使最高格变矮也不换
    assert not _unmerge_trial_ok((0, 0, 0, 4), (0, 0, 1, 4), 144.0, 140.0)


def test_accepts_genuine_unmerge():
    # 真实挤格（2 字并 1 格）：最高格变矮、得分不变差或严格变好
    assert _unmerge_trial_ok((0, 0, 1, 4), (0, 0, 0, 4), 220.0, 125.0)
    assert _unmerge_trial_ok((0, 0, 0, 4), (0, 0, 0, 3), 144.0, 130.0)
    # 坏格／劈字严格变少时放行
    assert _unmerge_trial_ok((1, 1, 0, 4), (0, 0, 0, 4), 144.0, 150.0)


def test_end_cell_with_ink_not_droppable():
    """`layout_unmerge` 去端线不许丢有字的端格（汉书 37:64:7「官」、52:88:3「責」被吞），空白端格仍可丢。"""
    import numpy as np
    from open_guji_cv.steps.row_segment import _end_cell_inked
    img = np.full((600, 200), 255, np.uint8)
    img[40:120, 60:140] = 0                    # 首格里有一个字
    lines = [30.0, 150.0, 300.0, 450.0, 580.0]
    assert _end_cell_inked(img, lines, 0)       # 去首线会丢掉有字的首格
    assert not _end_cell_inked(img, lines, len(lines) - 1)   # 尾格空白，可丢
    assert not _end_cell_inked(img, [160.0, 300.0, 450.0], 0)    # 首格（160–300）空白
