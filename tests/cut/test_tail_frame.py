"""seg/tail_frame：末格只框住版框线、其余全满、整理本说末格有字的列少分了一格，按首末墨重排（三史 66 列，2026-12-29）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.eval import seg_screen as ss
from open_guji_cv.seg import tail_frame as tf
from open_guji_cv.steps.row_segment_params import RowSegmentParams

P, N, W = 100, 12, 160
FULL = set(range(1, N + 1))


def _img(top: int = 20) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """N 个字（口字形块，高 80、隔 20），下面一条粗版框线。"""
    g = np.full((top + N * P + 90, W), 255, np.uint8)
    spans = []
    for i in range(N):
        a = top + i * P
        g[a:a + 80, 30:130] = 0
        g[a + 15:a + 65, 45:115] = 255
        spans.append((a, a + 80))
    g[top + N * P + 20:top + N * P + 45] = 0
    return g, spans


def _cells(bounds, blank_last=True):
    n = len(bounds) - 1
    return [NS(slot=i + 1, y0=float(bounds[i]), y1=float(bounds[i + 1]), x0=0.0, x1=float(W), sub=None, raised=False,
               kind="blank" if blank_last and i == n - 1 else "char", flags=["frame_line"] if blank_last and i == n - 1 else [])
            for i in range(n)]


def _hold_one_each(bounds, spans):
    return all(sum(a >= y0 - 1 and b <= y1 + 1 for a, b in spans) == 1 for y0, y1 in zip(bounds, bounds[1:]))


def test_head_char_left_out_is_recovered():
    """整列下滑一格：第 1 格从第 2 个字起，首字在格外。"""
    g, spans = _img()
    cells = _cells([110 + i * P for i in range(N)] + [g.shape[0]])
    assert tf.eligible(cells, N - 1, FULL, N)
    b = tf.propose(g, cells, P)
    assert len(b) == N + 1 and _hold_one_each(b, spans)


def test_two_chars_in_one_cell_are_split():
    g, spans = _img()
    ys = [10 + i * P for i in range(N + 1)]
    ys = ys[:5] + ys[6:] + [g.shape[0]]                 # 第 5、6 字并在一格
    b = tf.propose(g, _cells(ys), P)
    assert _hold_one_each(b, spans)


def test_eligible_needs_table_and_full_column():
    g, _ = _img()
    cells = _cells([110 + i * P for i in range(N)] + [g.shape[0]])
    assert not tf.eligible(cells, N - 1, FULL - {N}, N)          # 整理本说末格没字：本来就短一字
    assert not tf.eligible(cells, N - 1, set(), N)
    cells[3].kind = "blank"
    assert not tf.eligible(cells, N - 1, FULL, N)                # 中间有空格：不是满列


def test_phantom_raised_cell_is_also_regridded():
    """表说没抬头，却在列首多出一格抬头（格号 -1）、末格框住版框线：字数齐、格号整列差一，同样按 N 格重排。"""
    g, spans = _img()
    cells = _cells([10 + i * P for i in range(N + 1)] + [g.shape[0]])
    for c, slot in zip(cells, [-1, *range(1, N + 1)]):
        c.slot = slot
    assert tf.eligible(cells, N, FULL, N)
    b = tf.propose(g, cells, P)
    assert len(b) == N + 1 and _hold_one_each(b, spans)
    assert not tf.eligible(cells, N, FULL | {-1}, N)             # 表说有抬头：不归这里管


def test_tail_split_into_two_half_cells():
    """末格的框线被当成夹注切成左右两半（同格号两条，三國志 18:119:1）：末字仍取上一格号的格，不把框线当字。"""
    g, spans = _img()
    cells = _cells([10 + i * P for i in range(N + 1)] + [g.shape[0]])
    for c, slot in zip(cells, [-1, *range(1, N + 1)]):
        c.slot = slot
    dup = _cells([cells[-1].y0, cells[-1].y1])[0]
    dup.slot = N
    b = tf.propose(g, [*cells, dup], P)
    assert len(b) == N + 1 and _hold_one_each(b, spans)


def test_screen_reports_old_products():
    g, _ = _img()
    col = NS(cells=_cells([110 + i * P for i in range(N)] + [g.shape[0]]))
    assert ss.tail_frame_short(col, {"slots": sorted(FULL)}) == N
    assert ss.tail_frame_short(col, {"slots": sorted(FULL - {N})}) is None
    assert ss.tail_frame_short(col, None) is None
    col.cells[-1].flags = []
    assert ss.tail_frame_short(col, {"slots": sorted(FULL)}) is None


def test_param_default_on_without_changing_fingerprint():
    a, off, on = RowSegmentParams(), RowSegmentParams(tail_frame_regrid=False), RowSegmentParams(tail_frame_regrid=True)
    assert a.tail_frame_regrid is True
    assert "tail_frame_regrid" not in a.model_dump() and "tail_frame_rev" not in a.model_dump()
    assert type(off)(**off.model_dump()).tail_frame_regrid is False
    assert on.model_dump()["tail_frame_rev"] == tf.TAIL_FRAME_REV


def test_align_drift_skips_long_released_column_without_reference():
    assert ss.align_drift("NNNNNNNNNnnNNNNNNNnNNNNnN") == []         # 漢書 13:17:7：切对，整列没配到参校字
    assert ss.align_drift("nnnNnn") == ["pair"]                       # 短列（题名）照报


def test_bar_only_sees_dashed_line_above_thick_bar():
    """版框印成「断成虚线的细线＋粗条」：细线每行墨宽只有五成，也认得是版框；格里有字、末字是「一」的不认。"""
    def col(y_ink=None, w=0.8):
        g = np.full((400, 200), 255, np.uint8)
        g[330:336, 20:180:2] = 0                    # 细虚线
        g[350:380] = 0                              # 粗条
        if y_ink is not None:
            g[y_ink:y_ink + 12, int(100 - 100 * w):int(100 + 100 * w)] = 0
        return g
    cell, x = (300.0, 400.0), (0, 200)
    assert tf.bar_only(col(), cell, x, 100.0)
    assert not tf.bar_only(col(305), (260.0, 400.0), x, 100.0)                       # 粗条上方还有一横：可能是「一」
    assert not tf.bar_only(np.full((400, 200), 255, np.uint8), cell, x, 100.0)       # 没有粗条
