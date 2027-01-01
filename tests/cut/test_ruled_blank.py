"""空表格页记空（row_segment.ruled_blank，seg/ruled_blank）：漢書 11:175 全页横格线被切成 53 个「一」（2026-12-31）。"""
from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.seg import ruled_blank as rb
from open_guji_cv.steps.row_segment import _apply_ruled_blank
from open_guji_cv.steps.row_segment_params import RowSegmentParams

W, P, N, NC = 200, 200, 8, 5


def _page(chars=False, frag_col=None):
    g = np.full((P * N + 40, W * NC), 255, np.uint8)
    for k in range(1, NC):
        g[:, k * W - 2:k * W + 2] = 0                       # 界行
    for y in range(P, P * N, P):
        g[y:y + 6, :] = 0                                   # 横格线穿过全部列
    if frag_col is not None:                                # 一列里线磨断，只剩短截
        a = (NC - frag_col) * W
        g[:, a + 4:a + W - 4] = 255
        for y in range(P, P * N, P):
            g[y:y + 6, a + 70:a + 130] = 0
    if chars:                                               # 每格一个真「一」：不穿界行、不落在横格线上
        g[:] = 255
        for c in range(NC):
            for k in range(N):
                g[k * P + 90:k * P + 100, c * W + 40:c * W + 160] = 0
    return g


def _cols():
    return [{"col": c, "box": ((NC - c) * W, 0, (NC - c + 1) * W, P * N), "ink": [0.03] * N} for c in range(1, NC + 1)]


def test_ruled_page_columns_are_blank():
    assert rb.ruled_blank_cols(_page(), _cols(), W, P) == [1, 2, 3, 4, 5]


def test_real_yi_columns_are_kept():
    assert rb.ruled_blank_cols(_page(chars=True), _cols(), W, P) == []


def test_ruled_page_with_a_char_keeps_that_column():
    g = _page()
    g[P + 60:P + 160, W + 60:W + 140] = 0                   # 第 4 列一个字
    assert rb.ruled_blank_cols(g, _cols(), W, P) == [1, 2, 3, 5]


def test_broken_rule_fragments_follow_confirmed_page():
    assert rb.ruled_blank_cols(_page(frag_col=2), _cols(), W, P) == [1, 2, 3, 4, 5]


def test_few_or_dense_columns_skip_early():
    assert rb.ruled_blank_cols(_page(), _cols()[:2], W, P) == []
    assert rb.ruled_blank_cols(_page(), [{**c, "ink": [0.2] * N} for c in _cols()], W, P) == []


def _pc(ink=0.03):
    from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
    out = []
    for c in range(1, NC + 1):
        x0 = (c - 1) * W                                     # quad_page 右上原点
        cells = [CellRec(slot=k + 1, pos=k + 1, y0=k * P, y1=(k + 1) * P, x0=0, x1=W, kind="char", sub=None, order=k + 1, ink_ratio=ink,
                         quad_page=[(x0, k * P), (x0 + W - 1, k * P), (x0 + W - 1, (k + 1) * P), (x0, (k + 1) * P)]) for k in range(N)]
        out.append(ColumnCells(col=c, ok=True, n_body_slots=N, cells=cells))
    return PageCells(page=1, period=P, ref_w=W, columns=out)


def test_step_blanks_cells_but_not_pinned_columns():
    ctx = NS(raw_page=lambda _p: _page())
    got = _apply_ruled_blank(_pc(), ctx, 1, {3})
    kinds = {c.col: {z.kind for z in c.cells} for c in got.columns}
    assert kinds == {1: {"blank"}, 2: {"blank"}, 3: {"char"}, 4: {"blank"}, 5: {"blank"}}
    assert any(f.startswith(rb.FLAG) for f in got.columns[0].flags) and len(got.columns[0].cells) == N


def test_normal_page_does_not_read_raw():
    pc = _pc(ink=0.15)
    assert _apply_ruled_blank(pc, NS(raw_page=None), 1, set()) is pc


def test_param_default_on_without_changing_fingerprint():
    a, off, on = RowSegmentParams(), RowSegmentParams(ruled_blank=False), RowSegmentParams(ruled_blank=True)
    assert a.ruled_blank and "ruled_blank" not in a.model_dump()
    assert type(off)(**off.model_dump()).ruled_blank is False
    assert on.model_dump()["ruled_blank_rev"] == rb.RULED_BLANK_REV
