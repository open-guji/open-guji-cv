"""线检假线判据（12-22）：挤在一起的线（gap_rel<0.1）不看 score 一律降级，整条穿字的线（cross≥0.2）同。"""
import numpy as np
from open_guji_cv.impl.table.grid import _weak_demote


def _hl(a, score=1.0):
    return {"a": float(a), "b": 0.0, "xc": 400.0, "xr": [100, 700], "w": 3, "occ": 1.0, "cover": 1.0, "score": score}


def test_crowded_lines_demoted_regardless_of_score():
    ink = np.zeros((1000, 1000), bool)
    hl = [_hl(100), _hl(300), _hl(305), _hl(500), _hl(700)]
    assert _weak_demote(ink, hl, 2, 1000, 1000)           # 305 离 300 只有 5，行距中位数 ~195：gap_rel≈0.03
    assert not _weak_demote(ink, hl, 0, 1000, 1000)       # 孤立真线保留
    assert not _weak_demote(ink, hl, 2, 1000, 1000, strong=False)  # 旧判据只看 score<0.7


def test_line_through_text_demoted():
    ink = np.zeros((1000, 1000), bool)
    ink[388:398, :] = True; ink[403:413, :] = True         # 线 y=400 上下都是墨：穿字
    hl = [_hl(100), _hl(400), _hl(700)]
    assert _weak_demote(ink, hl, 1, 1000, 1000)
