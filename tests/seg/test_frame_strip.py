"""frame_strip（CV2 2026-12-08）：圆圈、八角框抹白，单条直线、囗旁字、二三不误伤。"""
import numpy as np
import cv2

from open_guji_cv.seg.frame_strip import FrameStripParams, frame_strip, frame_strip_mask

P = FrameStripParams()


def _glyph(h=80, w=80):
    g = np.full((h, w), 255, np.uint8)
    cv2.line(g, (14, 40), (66, 40), 0, 4)
    cv2.line(g, (40, 14), (40, 66), 0, 4)
    return g


def test_ring_removed_char_kept():
    g = _glyph()
    cv2.ellipse(g, (40, 40), (39, 39), 0, 0, 360, 0, 2)
    m = frame_strip_mask(g, P)
    assert m.any() and not m[40, 40] and not m[40, 30]
    out = frame_strip(g, P)
    assert out[40, 40] == 0 and (out[1, 40] == 255)


def test_octagon_corner_removed():
    g = _glyph()
    pts = np.array([[15, 1], [65, 1], [78, 14], [78, 66], [65, 78], [15, 78], [1, 66], [1, 14]], np.int32)
    cv2.polylines(g, [pts], True, 0, 1)
    m = frame_strip_mask(g, P)
    assert m[0:3, 40].any() and m[40, 0:3].any() and not m[40, 40]


def test_single_bar_and_er_not_touched():
    g = _glyph()
    g[:, 77:79] = 0                      # 只有一条贴边竖线：归列图条带层
    assert not frame_strip_mask(g, P).any()
    e = np.full((80, 80), 255, np.uint8)
    e[14:20, 15:65] = 0
    e[60:66, 5:75] = 0                   # 「二」
    assert not frame_strip_mask(e, P).any()


def test_lone_circle_char_kept():
    g = np.full((80, 80), 255, np.uint8)
    cv2.ellipse(g, (40, 40), (39, 39), 0, 0, 360, 0, 3)   # 「○」整格只有圈
    assert not frame_strip_mask(g, P).any()


def test_square_box_char_kept():
    g = np.full((80, 80), 255, np.uint8)
    cv2.rectangle(g, (2, 2), (77, 77), 0, 2)           # 「囗」字自己的外框：四角都是方的
    cv2.line(g, (25, 25), (55, 55), 0, 4)
    cv2.line(g, (25, 55), (55, 25), 0, 4)
    assert not frame_strip_mask(g, P).any()
