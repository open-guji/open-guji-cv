# -*- coding: utf-8 -*-
"""抬头位里的版框线不当字（cell_shrink._is_raised_frame_bar，2026-09-25）。"""
from types import SimpleNamespace

import cv2
import numpy as np

from open_guji_cv.steps.cell_shrink import _is_raised_frame_bar

CC = SimpleNamespace(period=113.0, content_x=(5.0, 185.0),
                     cells=[SimpleNamespace(slot=1, sub=None, y0=10.0, y1=123.0)])


def test_flat_full_width_box_in_raised_slot_is_a_frame_bar():
    assert _is_raised_frame_bar(-1, "char", (20, 12, 175, 25), CC)       # vol02 p123c9：高 13、宽 155


def test_real_raised_char_and_body_slots_are_kept():
    assert not _is_raised_frame_bar(-1, "char", (40, 10, 150, 125), CC)  # 抬头「御」高 115
    assert not _is_raised_frame_bar(3, "char", (20, 500, 175, 513), CC)  # 正文里的「一」不管
    assert not _is_raised_frame_bar(1, "char", (20, 60, 175, 72), CC)    # 首格居中的「一」不管
    assert not _is_raised_frame_bar(-1, "char", (80, 12, 110, 25), CC)   # 窄的小墨点不是框线
    assert not _is_raised_frame_bar(-1, "empty", (20, 12, 175, 25), CC)


def test_top_frame_line_in_first_slot():
    assert _is_raised_frame_bar(1, "char", (20, 14, 175, 28), CC)       # vol02 p58c4：贴格顶的上边框线


def _img(draw):
    img = np.full((200, 190), 255, np.uint8)
    draw(img)
    return img


def test_rising_stroke_in_first_slot_is_a_char():
    img = _img(lambda a: cv2.line(a, (45, 40), (145, 30), 0, 8))      # 列首「一」：右上斜、两侧留空
    assert not _is_raised_frame_bar(1, "char", (40, 25, 150, 46), CC, img)


def test_roof_radical_with_hooks_is_a_char():
    def draw(a):
        cv2.line(a, (35, 20), (145, 20), 0, 6)
        cv2.line(a, (35, 20), (30, 45), 0, 9)
        cv2.line(a, (145, 20), (150, 45), 0, 9)
    assert not _is_raised_frame_bar(1, "char", (25, 16, 155, 50), CC, _img(draw))   # 「冖」


def test_level_rule_is_still_a_frame_bar():
    img = _img(lambda a: cv2.rectangle(a, (20, 14), (175, 24), 0, -1))
    assert _is_raised_frame_bar(1, "char", (20, 14, 175, 25), CC, img)
    assert _is_raised_frame_bar(-1, "char", (20, 14, 175, 25), CC, img)
    thin = _img(lambda a: cv2.line(a, (40, 20), (150, 20), 0, 4))      # 细、平、匀：框线的一截
    assert _is_raised_frame_bar(1, "char", (40, 17, 152, 24), CC, thin)


def test_sliver_at_top_of_jiazhu_first_slot_is_a_frame_bar():
    cc = SimpleNamespace(period=122.0, content_x=(0.0, 247.0),
                         cells=[SimpleNamespace(slot=1, sub="a", y0=5.0, y1=127.0)])
    assert _is_raised_frame_bar(1, "char", (2, 24, 245, 32), cc)
    assert not _is_raised_frame_bar(1, "char", (60, 24, 200, 55), cc)  # 有高度、不通栏的照旧不管
