"""笔画归属（`seg/stroke_owner.py`、`scripts/read_alt_cells.py`）：隔白的横画归上字还是归下字，由「两边都成字」定。

认字用假的（按图里几道横、有没有竖来认），不要模型；真列那条用冻结列图（tests/fixtures/cutline p179 第 1 列「一百三十」）。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.seg import stroke_owner as SO

ROOT = Path(__file__).resolve().parents[2]
P = 100.0
BAR = 8


def _script():
    spec = importlib.util.spec_from_file_location("read_alt_cells", ROOT / "scripts" / "read_alt_cells.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def bar(ink, y, x0=10, x1=90):
    ink[y:y + BAR, x0:x1] = True


def block(ink, y0, y1):
    ink[y0:y1, 20:80] = True


def runs(on):
    d = np.diff(np.concatenate([[0], on.astype(int), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def read(glyphs):
    """假认字：n 道横＝一二三；实心块＝日；横＋块＝百／旦；别的不像字。"""
    out = []
    for g in glyphs:
        kinds = "".join("-" if b - a <= BAR else "#" for a, b in runs(g.any(axis=1)))
        out.append({"-": ("一", .9), "--": ("二", .9), "---": ("三", .9), "#": ("日", .3), "-#": ("百", .9)}.get(kinds, ("?", .02)))
    return out


def yi_bai_san():
    """一、百、三：现行线把百的顶横给了一（成「二」），三的顶横给了百。"""
    ink = np.zeros((300, 100), bool)
    bar(ink, 30)
    bar(ink, 75), block(ink, 95, 150)
    bar(ink, 175), bar(ink, 205), bar(ink, 235)
    owner = np.full(ink.shape, -1, np.int16)
    for i, (a, b) in enumerate(((0, 90), (90, 195), (195, 300))):
        owner[a:b][ink[a:b]] = i
    return ink, owner


def test_top_bar_goes_back_to_its_char():
    ink, owner = yi_bai_san()
    mv = SO.reassign(owner, 3, P, read)
    assert [(i, new[0]) for i, _old, new in mv.changed] == [(0, "一"), (1, "百"), (2, "三")]
    assert 38 < mv.lines[0] < 75 and 150 < mv.lines[1] < 175        # 线落在字间，不在笔画上
    assert np.array_equal(mv.owner >= 0, ink)                       # 墨一点不少，每点只归一格


def test_keeps_current_when_not_better():
    ink, owner = yi_bai_san()
    fixed = SO.reassign(owner, 3, P, read).owner
    assert SO.reassign(fixed, 3, P, read) is None                   # 已经对的不动
    assert SO.reassign(owner, 3, P, lambda gs: [("?", .5)] * len(gs)) is None      # 认字分不出高下：维持现状


def test_specks_do_not_move_alone():
    ink = np.zeros((200, 100), bool)
    block(ink, 20, 80), block(ink, 120, 180)
    ink[95:98, 40:44] = True                                        # 字间墨点
    owner = np.where(ink, (np.arange(200)[:, None] >= 90).astype(int), -1).astype(np.int16)
    assert len(SO.strokes(owner, 2, P)) == 2


def test_strokes_sharing_a_few_rows_stay_apart():
    """上字的捺脚比下字的头低几行：行上没有白缝，也要分成两截（簡明目錄 2:8「之書」）。"""
    ink = np.zeros((200, 100), bool)
    ink[20:80, 10:50] = True
    ink[76:130, 60:90] = True
    assert [(s.y0, s.y1) for s in SO.strokes(np.where(ink, 0, -1), 1, P)] == [(20, 80), (76, 130)]


def test_lost_top_bar_found_and_frame_scrap_ignored():
    ink = np.zeros((300, 100), bool)
    bar(ink, 20), bar(ink, 50), bar(ink, 80)                        # 三：收框只框到下两横
    block(ink, 180, 240)
    bar(ink, 262, 30, 80)                                           # 版框残段
    boxes = [(10, 50, 90, 88), (20, 180, 80, 240)]
    assert len(SO.orphan_strokes(ink, boxes, P, (0, 100))) == 2
    got = SO.lost_strokes(ink, boxes, P, read, (0, 100))
    assert [(d["cell"], d["old"][0], d["new"][0]) for d in got] == [(0, "二", "三")]


def _cell(slot, y0, y1, kind="char", sub=None, x0=0.0, x1=100.0):
    return NS(slot=slot, sub=sub, kind=kind, x0=x0, x1=x1, y0=float(y0), y1=float(y1), seam_top=None, seam_bottom=None)


def test_row_keeps_every_cell_and_number():
    """备选表的行：格数、格号、种类一个不变（空格也带着），只有挪了的线变。"""
    m = _script()
    ink, _ = yi_bai_san()
    img = np.where(np.vstack([ink, np.zeros((100, 100), bool)]), 0, 255).astype(np.uint8)
    cells = [_cell(1, 0, 90), _cell(2, 90, 195), _cell(3, 195, 300), _cell(4, 300, 400, "blank")]
    row = m.column_row(img, NS(cells=cells, content_x=(0.0, 100.0)), P, read)
    assert [(c["slot"], c["kind"]) for c in row["cells"]] == [(1, "char"), (2, "char"), (3, "char"), (4, "blank")]
    assert all(a["y1"] == b["y0"] for a, b in zip(row["cells"], row["cells"][1:]))
    assert row["cells"][3]["y1"] == 400 and row["cells"][0]["y1"] < 75
    assert [n["new"] for n in row["read"]] == ["一", "百", "三"]


def test_tracks_split_at_blank_and_note_side():
    m = _script()
    cells = [_cell(1, 0, 100), _cell(2, 100, 200), _cell(3, 200, 300, "blank"), _cell(4, 300, 400),
             _cell(5, 400, 450, "jiazhu_a", "a"), _cell(6, 450, 500, "jiazhu_a", "a"), _cell(5, 400, 450, "jiazhu_b", "b")]
    assert [[(c.slot, c.sub) for c in t] for t in m.tracks(cells)] == [[(1, None), (2, None)], [(5, "a"), (6, "a")]]


@pytest.mark.needs_r2   # 要 models/glyph_cnn_r5（R2 按 sha 钉死，缺了跳过）
def test_real_column_yi_bai_san():
    """殿本 vol02 179:1「…要一百三十」：真列、真认字模型。喂的是 2026-12-25 dev 切出来的线，百、三的顶横都归了上一格
    （折线当直线喂，「十」的头也落在上一格）。"""
    pytest.importorskip("torch")
    from PIL import Image
    m = _script()
    cut = ROOT / "tests" / "fixtures" / "cutline"
    c = json.loads((cut / "manifest.json").read_text(encoding="utf-8"))["columns"]["p179_c1"]
    img = np.array(Image.open(cut / c["file"]).convert("L"))
    kw = c["segment_kwargs"]
    x0, x1 = kw["content_x"]
    ys = [1818, 1935, 2048, 2158, 2271, 2351]
    cells = [_cell(17 + i, a, b, x0=x0, x1=x1) for i, (a, b) in enumerate(zip(ys, ys[1:]))]
    row = m.column_row(img, NS(cells=cells, content_x=(x0, x1)), kw["period"], m.reader())
    assert "".join(n["new"] for n in row["read"]) == "一百三十"
