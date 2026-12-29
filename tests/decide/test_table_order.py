"""table_order：认出字以后重定表格格内读序，只记要改的格。"""
from __future__ import annotations

import numpy as np

import open_guji_cv.steps  # noqa: F401  —— 注册步骤
from open_guji_cv.impl.table import read_order as ro
from open_guji_cv.impl.table.cell_layout import arrange
from open_guji_cv.products.kinds.table_layout import TableCell, TableLine
from open_guji_cv.steps.table_order import _cell


def _pairs(*texts: str) -> ro.Pairs:
    """照给的几句话数连写次数，每句当见过 50 次。"""
    rows = [[ro.BOS, *(ro.norm(c) for c in t), ro.EOS] for t in texts]
    chars = sorted({c for r in rows for c in r} | set("一丁七丈"))
    ix, n = {c: i for i, c in enumerate(chars)}, len(chars)
    uni, bi, tri = np.full(len(chars), 100), {}, {}
    for r in rows:
        k = [ix[c] for c in r]
        for a, b in zip(k, k[1:]):
            bi[a * n + b] = bi.get(a * n + b, 0) + 50
        for a, b, c in zip(k, k[1:], k[2:]):
            q = (a * n + b) * n + c
            tri[q] = tri.get(q, 0) + 50

    def pack(d):
        return np.array(sorted(d), np.int64), np.array([d[k] for k in sorted(d)])
    return ro.Pairs("".join(chars), uni, pack(bi), pack(tri))


# 两排各四字，左右对齐：看位置当成四条竖行
BOX = [(300 - 100 * i, 110 * j, 380 - 100 * i, 110 * j + 80) for j in range(2) for i in range(4)]
ACROSS = "七年恭侯應元年二"


def _read(rows, said):
    return "".join(said[b] for r in rows for b in r.boxes)


def test_two_even_rows_follow_the_words():
    said = dict(zip(BOX, ACROSS, strict=True))
    rows = arrange(BOX, 400, 80)
    assert _read(rows, said) == "七應年元恭年侯二"                       # 看位置：竖着读
    new, gain = ro.reorder(rows, said, 400, 80, _pairs(ACROSS))
    assert _read(new, said) == ACROSS and gain > ro.KEEP and [r.dir for r in new] == ["h", "h"]


def test_unknown_words_keep_the_geometry():
    said = dict(zip(BOX, ACROSS, strict=True))
    rows = arrange(BOX, 400, 80)
    new, gain = ro.reorder(rows, said, 400, 80, _pairs("天地"))
    assert new is rows and gain == 0.0


def test_one_misread_char_does_not_undo_it():
    said = dict(zip(BOX, "七年恭侯□元年二", strict=True))
    new, _ = ro.reorder(arrange(BOX, 400, 80), said, 400, 80, _pairs(ACROSS))
    assert _read(new, said) == "七年恭侯□元年二"


class _Rec:
    def __init__(self, i, box):
        self.id, self.bbox_page = i, box


def test_step_records_ids_in_reading_order():
    left = 1000                                                          # 左边线，右上原点
    cell = TableCell(at=[2, 3], quad=[[600, 0], [1000, 0], [1000, 200], [600, 200]],
                     lines=[TableLine(line=k + 1, n=2, kind="main") for k in range(4)])
    got, said = {}, {}
    for k in range(4):
        for j in range(2):
            x0, y0, x1, y1 = BOX[j * 4 + k]
            i = f"b:1:102030{k + 1}:{j + 1}"
            got.setdefault(k + 1, []).append(_Rec(i, (left - x1, y0, left - x0, y1)))
            said[i] = ACROSS[j * 4 + k]
    (out,) = _cell(1, cell, got, said, 80, _pairs(ACROSS))
    assert out.at == [2, 3] and [ln.dir for ln in out.lines] == ["h", "h"]
    assert "".join(said[i] for ln in out.lines for i in ln.ids) == ACROSS
    assert _cell(1, cell, got, said, 80, _pairs("天地")) == []


def test_off_by_default():
    from open_guji_cv.steps.table_order import TableOrderParams
    assert TableOrderParams().model_dump() == {}
