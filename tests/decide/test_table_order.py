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


def test_count_in_the_middle_is_not_read_into_the_sentence():
    """「元光四年｜九｜侯梧元年」：居中的年数和两边一样大、排在一行里，也不读进句子。拿出来句子不更通的（「十一年」的「一」）不动。"""
    line, text = [(800 - 100 * i, 0, 880 - 100 * i, 80) for i in range(9)], "元光四年九侯梧元年"
    said = dict(zip(line, text, strict=True))
    rows = [ro.Row(line, "h")]
    new, gain = ro.reorder(rows, said, 880, 80, _pairs("元光四年侯梧元年"))
    assert _read([r for r in new if r.big], said) == "九" and _read([r for r in new if not r.big], said) == "元光四年侯梧元年" and gain > 0
    said = dict(zip(line, "元光四年九月侯薨", strict=False))
    assert ro.reorder([ro.Row(line[:8], "h")], said, 880, 80, _pairs("元光四年九月侯薨"))[1] == 0


class _Rec:
    def __init__(self, i, box):
        self.id, self.bbox_page = i, box


def _notes(text, big=()):
    """每条短行一个字，`big` 是居中大字的下标；返回当成注的字。"""
    rows = [ro.Row([(-100 * i, 0, 80 - 100 * i, 80)], big=i in big) for i in range(len(text))]
    got = ro.notes(rows, {r.boxes[0]: c for r, c in zip(rows, text, strict=True)})
    return got if got is None else "".join(c for r, c in zip(rows, text, strict=True) if got[r.boxes[0]])


def test_note_starts_at_the_commentator():
    assert _notes("重侯擔師古曰擔音丁甘反") == "師古曰擔音丁甘反"
    assert _notes("沅陵索隠縣近長沙") == "索隠縣近長沙"
    assert _notes("孟康日音俱") == "孟康日音俱"                            # 「曰」认成「日」
    assert _notes("周史曰十年齊君晉君死") is None


def test_note_ends_at_the_next_big_number():
    assert _notes("侯唊元年如淳曰唊音頰一四年侯唊薨", big=(10,)) == "如淳曰唊音頰"


def test_name_in_the_middle_reads_before_its_note():
    rows = [ro.Row([(-100 * i, 0, 80 - 100 * i, 80)], big=c in "重侯") for i, c in enumerate("師古曰重侯音丈")]
    said = {r.boxes[0]: c for r, c in zip(rows, "師古曰重侯音丈", strict=True)}
    assert _read(ro.names_first(rows, said), said) == "重侯師古曰音丈"
    said = {r.boxes[0]: c for r, c in zip(rows, "元年春七侯立薨", strict=True)}
    assert ro.names_first(rows, said) is rows
    # 切字时没认出是大字，只是比两边的注大一圈
    rows = [ro.Row([(-100 * i, 0, (100 if c in "重侯" else 80) - 100 * i, 80)]) for i, c in enumerate("師古曰重侯音丈")]
    said = {r.boxes[0]: c for r, c in zip(rows, "師古曰重侯音丈", strict=True)}
    got = ro.names_first(rows, said)
    assert _read(got, said) == "重侯師古曰音丈" and [r.big for r in got[:3]] == [True, True, False]


def test_label_in_the_middle_reads_first():
    """居中的「六世」「濟北」先读；居中的年数照高低排，不动。"""
    small = [ro.Row([(300, 0, 340, 40)]), ro.Row([(0, 0, 40, 40)])]
    for text, moved in (("六世", True), ("濟北", True), ("十二", False)):
        big = ro.Row([(150, 0, 200, 50), (150, 60, 200, 110)], big=True)
        rows = [small[0], big, small[1]]
        said = {**dict(zip(big.boxes, text, strict=True)), small[0].boxes[0]: "侯", small[1].boxes[0]: "嗣"}
        got = ro.labels_first(rows, said)
        assert (got == [big, *small]) if moved else (got is rows)
        assert ro.labels_first(got, said) is got


def _one_line(kinds, text):
    """一条竖行的格：`kinds` 是切字时给的 (kind, note_from)。"""
    cell = TableCell(at=[1, 1], quad=[[600, 0], [1000, 0], [1000, 900], [600, 900]],
                     lines=[TableLine(line=1, n=len(text), kind=kinds[0], note_from=kinds[1])])
    got = {1: [_Rec(f"b:1:1010101:{j + 1}", (100, 110 * j, 180, 110 * j + 80)) for j in range(len(text))]}
    return cell, got, {r.id: c for r, c in zip(got[1], text, strict=True)}


def test_step_corrects_main_and_note():
    pairs = _pairs("天地")
    cell, got, said = _one_line(("main", None), "重侯師古曰")
    (out,) = _cell(1, cell, got, said, 80, pairs)
    assert out.gain == 0 and out.lines[0].note == 3
    cell, got, said = _one_line(("note", None), "二年五月")                # 小字的正文，切字时当成注
    (out,) = _cell(1, cell, got, said, 80, pairs)
    assert out.lines[0].note is None
    assert _cell(1, cell, got, said, 80, pairs, bare=True) == []           # 注没有起头字的册：照切字时的
    cell, got, said = _one_line(("mixed", 3), "重侯師古曰")                # 本来就对，不记
    assert _cell(1, cell, got, said, 80, pairs) == []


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
