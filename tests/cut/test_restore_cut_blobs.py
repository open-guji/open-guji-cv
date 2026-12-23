"""column_band.rule_keep_blobs：抹界行抹到半截的字笔块还回去（CV2 2026-12-22，全上古文 001 夹注 a 半右缘被削）。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.side_cut import restore_cut_blobs

H, W = 4700, 240
CUT = 207


def _page():
    den = np.full((H, W), 255, np.uint8)
    return den


def _strip(den):
    out = den.copy()
    out[:, CUT:] = 255
    return out


def test_char_crossing_cut_is_restored():
    den = _page()
    den[100:280, 150:238] = 0            # 字：一部分在抹白线（x=207）内、一部分在外
    out = restore_cut_blobs(den, _strip(den))
    assert (out[100:280, 150:238] == 0).all()


def test_detached_stroke_piece_near_kept_ink_is_restored():
    den = _page()
    den[100:280, 150:204] = 0            # 留下的字身
    den[130:240, 208:236] = 0            # 隔条缝的右捺，整块在被抹区，离字身 8px 内（≤ 约 4% 列宽）；字身右缘在 204
    out = restore_cut_blobs(den, _strip(den))
    assert (out[130:240, 208:236] == 0).all()


def test_far_or_thin_pieces_are_not_restored():
    den = _page()
    den[100:280, 150:200] = 0
    den[400:520, 220:226] = 0            # 细竖条（界行渣）：宽 6px < 5% 列宽
    den[600:700, 215:236] = 0            # 离留下的墨很远的一块（邻列伸来的）
    out = restore_cut_blobs(den, _strip(den))
    assert (out[400:520, 220:226] == 255).all()
    assert (out[600:700, 215:236] == 255).all()


def test_rule_joined_tall_blob_and_frame_band_are_not_restored():
    den = _page()
    den[:, 200:212] = 0                  # 贯通整列的界行，字笔粘在上面成一整条高墨块
    den[100:280, 150:212] = 0
    den[4650:4690, :] = 0                  # 横贯整列宽的版框带
    out = restore_cut_blobs(den, _strip(den))
    assert (out[:4600, CUT:] == 255).all()
    assert (out[4650:4690, CUT:] == 255).all()


def test_neighbour_half_char_mostly_in_stripped_zone_is_not_restored():
    den = _page()
    den[300:480, 195:238] = 0            # 邻列字被窗口缘截断，只有 12px 在留下的区里
    out = restore_cut_blobs(den, _strip(den))
    assert (out[300:480, CUT:] == 255).all()


def test_nothing_stripped_returns_same_object():
    den = _page()
    den[100:200, 20:80] = 0
    assert restore_cut_blobs(den, den.copy()).shape == den.shape
