"""表格短行、空行、大小字（impl/table/lanes.py）：自造格。"""
from __future__ import annotations

import cv2
import numpy as np

from open_guji_cv.impl.table.lanes import (CellInk, Line, drop_remnants, find_lines, note_lines, note_start, number_lines)

EM = 80


def _glyph(u, x, y, s=EM):
    """「田」字样的字；大字笔画也粗。"""
    t = max(6, s // 10)
    cv2.rectangle(u, (x + t // 2, y + t // 2), (x + s - t // 2, y + s - t // 2), 1, t)
    cv2.line(u, (x + s // 2, y), (x + s // 2, y + s), 1, t)
    cv2.line(u, (x, y + s // 2), (x + s, y + s // 2), 1, t)


def _cell(tier, chars, row=1, w=760, h=200):
    """chars：[(离右线的距离, y, 字身)…]。"""
    u = np.zeros((h, w), np.uint8)
    for x, y, s in chars:
        _glyph(u, x, y, s)
    return CellInk(1, row, tier, u > 0, 0, np.zeros(h, int))


def _col(k, n=2, s=EM, pitch=85):
    return [(10 + k * pitch, 8 + i * 92, s) for i in range(n)]


def test_blank_lines_need_three_cells():
    """「周公／旦／（空三行）／初封／武王」：同栏三格都在同一位置重新起头，才当空行。"""
    full = _col(0) + _col(1, 1) + _col(5) + _col(6)
    cells = [_cell(t, full) for t in (2, 3, 4)] + [_cell(5, _col(0) + _col(1))]
    find_lines(cells, EM)
    info = number_lines(cells, EM)
    assert [[ln.line for ln in c.lines] for c in cells] == [[1, 2, 6, 7]] * 3 + [[1, 2]]
    assert info[1, 1]["stops"] == [6] and abs(info[1, 1]["pitch"] - 85) <= 2
    # 只有一格这样：不占号，记待看
    solo = [_cell(2, full), _cell(3, _col(0) + _col(1)), _cell(4, _col(0))]
    find_lines(solo, EM)
    assert number_lines(solo, EM)[1, 1]["stops"] == []
    assert [ln.line for ln in solo[0].lines] == [1, 2, 3, 4] and solo[0].gap_solo == 1


def test_loose_gap_and_spread_layout_are_not_blank():
    """正文转注松到 1.5 倍行距、整格都排得松，都不是空行。"""
    loose = [_cell(t, _col(0) + [(10 + int(85 * 1.5), 8, 66), (10 + int(85 * 2.4), 8, 66)]) for t in (2, 3, 4)]
    find_lines(loose, EM)
    number_lines(loose, EM)
    assert all([ln.line for ln in c.lines] == [1, 2, 3] for c in loose)
    spread = [_cell(t, _col(0) + _col(2) + _col(4)) for t in (2, 3, 4)] + [_cell(5, _col(0) + _col(1) + _col(2))]
    find_lines(spread, EM)
    number_lines(spread, EM)
    assert all([ln.line for ln in c.lines] == [1, 2, 3] for c in spread)


def test_big_first_line_voted_by_group():
    """国名栏一格一个大字：整栏投票按大字切；旁边正文栏两行两列小字不会并成大字。"""
    big = [_cell(t, [(60, 15, 160)], row=1, w=300) for t in (2, 3, 4)]
    small = [_cell(t, _col(0) + _col(1), row=2, w=300) for t in (2, 3, 4)]
    find_lines(big + small, EM)
    assert all(len(c.lines) == 1 and c.lines[0].big for c in big)
    assert all(len(c.lines) == 2 and not c.lines[0].big for c in small)


def test_drop_remnants_keeps_one_and_drops_frame_line():
    u = np.zeros((300, 400), bool)
    u[20:28, 50:250] = True                     # 版框内线，离上边近，下面没有字
    u[140:150, 100:180] = True                  # 格中间的「一」
    u[200:205, 350:355] = True                  # 孤零零的污点
    out = drop_remnants(u, EM, 5, 295, 390, 14, 9)
    assert not out[20:28].any() and out[140:150, 100:180].all() and not out[200:205].any()


def test_note_start():
    h = [True, False] * 3
    assert note_start([1.0, 1.0, 0.72, 0.75, 0.7, 0.7], h) == 2
    assert note_start([1.0, 1.0, 0.72, 1.0, 0.95, 0.9], h) == 6              # 单个小字左右不了
    assert note_start([1.0, 0.95, 1.0, 0.65, 0.7, 0.7], h) == 3              # 一行中间转注
    assert note_start([1.0, 1.0, 0.6], [True, False, True]) == 3             # 只剩一个字不算注
    assert note_start([2.0, 2.0, 1.0, 0.98], [True, False] * 2) == 4


def test_note_lines_marks_note_and_mixed():
    c = CellInk(1, 1, 2, np.zeros((1, 1), bool), 0, np.zeros(1, int))
    c.lines = [Line(0, 80, EM, idx=i, line=i) for i in (1, 2, 3)]
    d = {1: [(84, 84), (84, 84)], 2: [(84, 84), (62, 62), (62, 62)], 3: [(62, 62), (62, 62)]}
    base = CellInk(1, 1, 3, np.zeros((1, 1), bool), 0, np.zeros(1, int))
    base.lines = [Line(0, 80, EM, idx=1, line=1)]
    note_lines([c, base], [d, {1: [(84, 84), (84, 84)]}])
    assert [(ln.kind, ln.note_from) for ln in c.lines] == [("main", 0), ("mixed", 2), ("note", 0)]


def test_middle_big_char_is_its_own_segment_in_place():
    """两边各几行小字、中间一条只有一个大字：大字按位置排号，记第 2 段。"""
    side = [q for k in (0, 1, 2, 5, 6, 7) for q in _col(k)]
    c = _cell(2, side, w=720)
    c.width = 716
    for y, d in ((10, 20), (50, 25), (90, 0)):                   # 一个「三」
        c.U[y:y + 16, 288 + d:428 - d] = True
    find_lines([c], EM)
    assert [ln.seg for ln in c.lines] == [1, 1, 1, 2, 1, 1, 1] and c.mid is None


def test_middle_big_char_under_small_lines_goes_last():
    """小字从上面横穿过去、大字居中在下面：大字单独成段，排在最后，不把压着的短行切断。"""
    c = _cell(2, [*(q for k in range(8) for q in _col(k)), (297, 205, 130)], w=730, h=350)
    c.width = 724
    find_lines([c], EM)
    assert [ln.seg for ln in c.lines] == [1] * 8 + [2]
    assert c.mid is not None and not c.U[205:].any()


def test_layout_line_keeps_seg_only_when_not_one():
    from open_guji_cv.products.kinds.table_layout import TableLine
    assert TableLine(line=4, n=1, kind="main", seg=2).model_dump() == {"line": 4, "n": 1, "kind": "main", "seg": 2}
    assert TableLine(line=1, n=2, kind="main").model_dump() == {"line": 1, "n": 2, "kind": "main"}


def test_drop_remnants_keeps_last_stroke_of_two():
    """「二」「三」的末笔离下边很近也留着；同一位置单独一条、或左右还有别的横段的，是格线残段。"""
    def cell(short=True, side=False, t=8):
        u = np.zeros((130, 400), bool)
        if short:
            u[40:50, 110:165] = True
        u[104:104 + t, 95:180] = True
        if side:
            u[105:111, 200:260] = True
        return drop_remnants(u, EM, 5, 125, 390, 14, 9)[104:104 + t, 95:180].all()
    assert cell()
    assert not cell(short=False) and not cell(side=True) and not cell(t=3)


def test_drop_remnants_keeps_first_stroke_of_two():
    """矮格里单独一个「二」：头一笔贴着上边，正下方不远处有一道更长的横，留着；左右还有横段的（虚线）、下面没有字的，去掉。"""
    def cell(long=True, side=False, tilt=0):
        u = np.zeros((130, 400), bool)
        u[24:34, 110:165] = True
        if long:
            u[76:88, 90:182] = True
            u[88:88 + tilt, 170:182] = True         # 末了一顿，整笔的框高了几个像素
        if side:
            u[25:31, 190:250] = True
        return drop_remnants(u, EM, 5, 125, 390, 14, 9)[24:34, 110:165].all()
    assert cell() and cell(tilt=int(0.25 * EM) - 12)
    assert not cell(long=False) and not cell(side=True)


def test_drop_remnants_keeps_one_near_the_edge():
    """贴着下边的「一」：上面是一个字（「十一」）、左右挨着字（横写）、单独居中的，留着；细的、同高还有横段的、偏在一边的，是残线。"""
    def cell(body=None, side=False, t=8, x=157):
        u = np.zeros((300, 400), bool)
        if body:
            y0, x0 = body
            u[y0:y0 + 70, x0 + 30:x0 + 42] = u[y0 + 30:y0 + 42, x0:x0 + 75] = True     # 一个「十」
        u[272:272 + t, x:x + 80] = True
        if side:
            u[273:279, x + 100:x + 160] = True
        return drop_remnants(u, EM, 5, 295, 390, 14, 9)[272:272 + t, x:x + 80].all()
    assert cell((170, 40), x=38) and cell((225, 130), x=230) and cell()
    assert not cell(t=3) and not cell(side=True) and not cell(x=40)
