# -*- coding: utf-8 -*-
"""列尾夹注格被「逐列格位表认下的字格」放行时，拆 a/b 不能再套「半格孤『一』」名单（三国志 14:112 第3列 21a/b）。

列端渣格闸有两条放行路：①表认下的字格（`layout_char`）且有笔画；②`is_end_cell_junk` 的各种「一」逃生口（含夹注半格孤「一」，
放行名单 `half_rescue` 记是哪几半）。原先只要整格口径判渣、就用 `half_one_sides` 记名单——走①放行的格名单是空的，
拆 a/b 时两半都被「另一半是框线碎屑」跳过，`jiazhu_empty_half` 又把两半退成同一个整格空框，下游记 `lost_patch`、字丢。
合成列：4 格夹注（缝对齐），列尾一格是两个小字（各 46×40，整格口径是渣、两半都不是孤「一」），整列 `layout_char`。"""

from __future__ import annotations

import numpy as np

from open_guji_cv.clustering.extractor import CharExtractor

W, P, SEAM = 200, 120.0, 100


def _small(img, y, x0, x1):
    cx = (x0 + x1) // 2
    img[y + 40:y + 46, x0:x1] = 0                  # 横
    img[y + 30:y + 70, cx - 3:cx + 3] = 0          # 竖
    img[y + 62:y + 68, x0 + 3:x1 - 3] = 0          # 横


def _tiny(img, y, x0, x1):
    """矮小字（高 30 < 0.30 格高、跨度 < 0.35 格高）：整格口径是渣，两半也都不是孤「一」。"""
    cx = (x0 + x1) // 2
    img[y + 40:y + 46, x0:x1] = 0
    img[y + 38:y + 68, cx - 3:cx + 3] = 0
    img[y + 62:y + 68, x0 + 3:x1 - 3] = 0


def _column(tail_pair: bool = True):
    img = np.full((4 * int(P) + 40, W), 255, np.uint8)
    for k in range(3):
        y = 20 + k * int(P)
        _small(img, y, 108, 192)
        _small(img, y, 8, 92)
    y = 20 + 3 * int(P)
    _tiny(img, y, 130, 176)                        # 列尾：两个小字，窄于半格
    if tail_pair:
        _tiny(img, y, 24, 70)
    return img


def _grid(layout_char: bool):
    cells = [{"type": "char", "index": k, "y_top": 20 + k * P, "y_bottom": 20 + (k + 1) * P,
              "is_punct": False, "seam_top": None, "seam_bottom": None,
              "jiazhu_cx": float(SEAM), "jiazhu_tail_a": False, "jiazhu_subs": ["a", "b"],
              **({"layout_char": True} if layout_char else {})} for k in range(4)]
    return {"image_size": [W, 4 * int(P) + 40], "chars_per_line": 4,
            "grid": {"shear": 0.0, "period": float(W), "cell_h": P, "head_raise_rows": 0,
                     "frame_top": None, "frame_bottom": None, "frame_bar_strategy": "side_gap",
                     "jiazhu_authority": "step3", "jiazhu_empty_half": True, "tail_one_abs": True},
            "columns": [{"index": 1, "left_x": 0.0, "right_x": float(W),
                         "cell_left_x": 0.0, "cell_right_x": float(W), "cells": cells}]}


def _tail(res):
    return {i.sub: (i, p) for i, p in res if int(i.idx) == 3}


def test_layout_char_tail_pair_keeps_both_halves():
    t = _tail(CharExtractor().extract_page(_column(), _grid(True), "t", "1"))
    assert set(t) == {"a", "b"}
    for sub, (inst, patch) in t.items():
        assert inst.cell_type == "char", sub
        assert patch is not None and patch.shape[1] < 70, sub     # 半格里的小字块，不是整格 200 宽的空框
    assert t["a"][0].bbox != t["b"][0].bbox


def test_half_one_rescue_still_drops_the_other_half():
    """没有表认下（layout_char 无）、只靠半格孤「一」放行的列尾格：名单照旧，只发放行的那半。"""
    img = np.full((4 * int(P) + 40, W), 255, np.uint8)
    for k in range(3):
        y = 20 + k * int(P)
        _small(img, y, 108, 192)
        _small(img, y, 8, 92)
    y = 20 + 3 * int(P)
    img[y + 50:y + 63, 108:192] = 0                # 右半：一横（半格孤「一」）
    img[y + 100:y + 104, 10:90:2] = 0              # 左半：贴端虚线碎屑
    t = _tail(CharExtractor().extract_page(img, _grid(False), "t", "1"))
    assert set(t) == {"a"} and t["a"][0].cell_type == "char"
