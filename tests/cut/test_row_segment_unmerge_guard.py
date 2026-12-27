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
