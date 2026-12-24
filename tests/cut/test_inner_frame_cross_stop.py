# -*- coding: utf-8 -*-
"""cell_shrink.inner_frame_cross_stop：压线笔画只留到本处线的字侧沿（`_local_line_edge`），紧框外扩不越过内框线
（`clip_box_to_inner`）。汉书 02:146:7:21「軍」一类：竖画落在内细框线上，旧行为连那一截线一起留、紧框伸到线底。数据现造。"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from open_guji_cv.steps.cell_shrink import CellShrinkParams, clip_box_to_inner, cut_inner_frame


def _img(line_top: int = 92):
    img = np.full((110, 40), 255, np.uint8)
    img[line_top:line_top + 4, :] = 0        # 下框细线
    img[60:line_top + 4, 18:22] = 0          # 竖画压线（连到线底）
    return img


def _cut(img, fit_y: float, **kw):
    line = SimpleNamespace(text_edge=lambda x: fit_y)
    mapper = SimpleNamespace(to_page_tl=lambda x, y: (x, y))
    edges = {}
    out = cut_inner_frame(img, mapper, {"bottom": line}, keep_cross=True, edges_out=edges, **kw)
    return out, edges


def test_old_keep_cross_keeps_line_chunk():
    out, _ = _cut(_img(), 92.0)
    assert (out[92:96, 18:22] == 0).all()                      # 旧行为：线带里那一截跟着留


def test_cross_stop_keeps_stroke_to_line_top_only():
    out, edges = _cut(_img(), 92.0, cross_stop=True)
    assert (out[60:92, 18:22] == 0).all()                      # 笔画留到线上沿
    assert (out[92:, :] == 255).all()                          # 线带全抹
    assert edges["bottom"] == 91                              # 抹白起点中位数（拟合线位−INNER_CUT_MARGIN）


def test_cross_stop_uses_local_edge_when_fit_is_low():
    """整页拟合线位比本列实线低 3 行：压线列照本处实线的上沿抹，不照拟合位。"""
    out, _ = _cut(_img(line_top=92), 95.0, cross_stop=True)
    assert (out[92:, 18:22] == 255).all()
    assert (out[60:92, 18:22] == 0).all()


def test_clip_box_to_inner():
    patch = np.zeros((40, 10), np.uint8)
    bbox, p = clip_box_to_inner((5.0, 60.0, 15.0, 100.0), patch, {"bottom": 92})
    assert bbox == (5.0, 60.0, 15.0, 92.0) and p.shape[0] == 32
    bbox, p = clip_box_to_inner((5.0, 60.0, 15.0, 90.0), patch, {"bottom": 92})
    assert bbox == (5.0, 60.0, 15.0, 90.0) and p is patch      # 没越线不动
    bbox, _ = clip_box_to_inner((5.0, 8.0, 15.0, 40.0), None, {"top": 12})
    assert bbox == (5.0, 12.0, 15.0, 40.0)


def test_param_off_not_dumped():
    assert "inner_frame_cross_stop" not in CellShrinkParams().model_dump()
    assert CellShrinkParams(inner_frame_cross_stop=True).model_dump()["inner_frame_cross_stop"] is True


def test_clip_pad_only_keeps_ink():
    """inner_frame_clip_pad：只裁 padding，不裁字块自己的墨（压线笔画脚）。"""
    patch = np.full((40, 10), 255, np.uint8)
    patch[:30, 4:6] = 0                                         # 墨到第 30 行（y=90）
    bbox, p = clip_box_to_inner((5.0, 60.0, 15.0, 100.0), patch, {"bottom": 80}, pad_only=True)
    assert bbox[3] == 90.0 and p.shape[0] == 30                 # 裁到墨底，不裁到线上沿 80
    bbox, p = clip_box_to_inner((5.0, 60.0, 15.0, 100.0), patch, {"bottom": 95}, pad_only=True)
    assert bbox[3] == 95.0                                      # 线在墨下面：裁掉越线的 padding
    bbox, _ = clip_box_to_inner((5.0, 60.0, 15.0, 100.0), patch, {"bottom": 80})
    assert bbox[3] == 80.0                                      # 非 pad_only 旧行为


def test_clip_pad_param_off_not_dumped():
    assert "inner_frame_clip_pad" not in CellShrinkParams().model_dump()
    assert CellShrinkParams(inner_frame_clip_pad=True).model_dump()["inner_frame_clip_pad"] is True
