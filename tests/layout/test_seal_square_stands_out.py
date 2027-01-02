"""大印密度块被印下的纸面噪点拖长时，靠「正方形里比下面密得多」认回来（史記 36 册 p2）。"""
import numpy as np

from open_guji_cv.steps.seal_detect import square_stands_out

W, SQ = 1750, (90.0, 145.0, 1675.0, 1730.0)


def _dots(n_in, n_below):
    r = np.random.default_rng(0)
    return np.vstack([np.c_[r.uniform(80, 1650, n_in), r.uniform(150, 1725, n_in)],
                      np.c_[r.uniform(80, 1650, n_below), r.uniform(1735, 2550, n_below)]])


def test_seal_with_speckle_below():
    assert square_stands_out(_dots(5400, 760), SQ, W, 2560.0)


def test_evenly_dirty_page_is_not_a_seal():
    assert not square_stands_out(_dots(5400, 2700), SQ, W, 2560.0)


def test_clean_page_and_no_room_below():
    assert not square_stands_out(_dots(100, 0), SQ, W, 2560.0)
    assert not square_stands_out(_dots(5400, 0), SQ, W, 1740.0)
