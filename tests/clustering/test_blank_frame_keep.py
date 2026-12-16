"""cell_shrink.blank_frame_keep（GUJI-792 后续，2026-12-16）：row_segment 记空的版框带格仍占一格交给 extractor，取完块丢实例。

新唐书12 110:2：列首是版框带（blank＋旗 frame_line），整格拿掉后紧邻的真字「相」取块时地盘上伸，整条黑带被收进字框；
105:8：夹注列末对取半边要靠相邻格图块拼画布，带格不在了末对发不出。整册 A/B 见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/。
"""
from types import SimpleNamespace

import cv2
import numpy as np

from open_guji_cv.products.kinds.cells import CellRec, ColumnCells
from open_guji_cv.steps.cell_shrink import CellShrinkParams, CellShrinkStep, frame_band_placeholder

W, PERIOD, N = 100, 100, 6


def _rec(pos, kind="char", flags=(), sub=None, x0=0.0, x1=100.0):
    return CellRec(slot=pos, pos=pos, y0=pos * 10.0, y1=pos * 10.0 + 10, x0=x0, x1=x1, kind=kind, sub=sub, order=pos, flags=list(flags))


def test_placeholder_only_flagged_blank_whole_cells():
    cells = [_rec(1, "blank", ["frame_line"]), _rec(2, "blank"), _rec(3, "char", ["frame_line"]),
             _rec(4, "blank", ["frame_line"], sub="a"), _rec(5, "char")]
    out, band = frame_band_placeholder(cells)
    assert band == {1}
    assert [(c.pos, c.kind) for c in out] == [(1, "char"), (2, "blank"), (3, "char"), (4, "blank"), (5, "char")]
    assert "layout_char" in out[0].flags and "frame_line" not in out[0].flags


def test_placeholder_jiazhu_band_two_halves_become_a_b():
    cells = [_rec(1, "jiazhu_a", sub="a", x0=110, x1=200), _rec(1, "jiazhu_b", sub="b", x0=0, x1=110),
             _rec(2, "blank", ["frame_line"], x0=0, x1=110), _rec(2, "blank", ["frame_line"], x0=110, x1=200)]
    out, band = frame_band_placeholder(cells)
    assert band == {2}
    got = [(c.pos, c.kind, c.sub, c.x0) for c in out if c.pos == 2]
    assert got == [(2, "jiazhu_a", "a", 110), (2, "jiazhu_b", "b", 0)]


def test_no_band_returns_same_cells():
    cells = [_rec(1), _rec(2, "blank")]
    out, band = frame_band_placeholder(cells)
    assert band == set() and out == cells


def test_param_default_on():
    assert CellShrinkParams().blank_frame_keep is True


def _col(flags):
    cells = [CellRec(slot=i + 1, pos=i + 1, y0=i * PERIOD, y1=(i + 1) * PERIOD, x0=0, x1=W,
                     kind="blank" if i == 0 else "char", order=i + 1, flags=list(flags) if i == 0 else [])
             for i in range(N)]
    return ColumnCells(col=1, ok=True, n_body_slots=N, period=PERIOD, ref_w=W, content_x=(0, W), border_top=0,
                       border_bottom=N * PERIOD, boundaries=[float(i * PERIOD) for i in range(N + 1)], cells=cells)


def _img():
    img = np.full((N * PERIOD, W), 255, np.uint8)
    cv2.rectangle(img, (5, 40), (W - 6, 80), 0, -1)                     # 版框带格里的粗条
    for i in range(1, N):
        cv2.rectangle(img, (25, i * PERIOD + 25), (75, i * PERIOD + 75), 0, -1)
    return img


def _ids(keep, flags=("frame_line",)):
    ctx = SimpleNamespace(book=SimpleNamespace(id="t"),
                          params_for=lambda _s: CellShrinkParams(blank_frame_keep=keep, padding_ratio=0.0))
    pairs = CellShrinkStep()._extract_column(ctx, 1, _col(flags), _img())
    return sorted(inst.idx for inst, _pt in pairs)


def test_band_cell_instance_dropped_neighbors_kept():
    assert _ids(True) == [1, 2, 3, 4, 5]               # 带格（idx0）不出实例，真字照出
    assert _ids(False) == [1, 2, 3, 4, 5]              # 关着＝记空后的旧行为：同样不出
    assert _ids(True, flags=()) == [1, 2, 3, 4, 5]     # 没有 frame_line 旗的空格不占位，也不出实例
