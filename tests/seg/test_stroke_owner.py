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
    assert mv.moved == [0, 1]
    (a, cut_a), (b, cut_b) = SO.straight_lines(mv.owner, 3)
    assert 38 <= a <= 75 and 150 <= b <= 175 and cut_a == cut_b == 0       # 线落在字间，不切笔画
    assert np.array_equal(mv.owner >= 0, ink)                       # 墨一点不少，每点只归一格


def test_keeps_current_when_not_better():
    ink, owner = yi_bai_san()
    fixed = SO.reassign(owner, 3, P, read).owner
    assert SO.reassign(fixed, 3, P, read) is None                   # 已经对的不动
    assert SO.reassign(owner, 3, P, lambda gs: [("?", .5)] * len(gs)) is None      # 认字分不出高下：维持现状


def like(glyphs, chars):
    """假的「像不像」：首位字照 `read`；另外「一」「二」互相也有一点像（少一横仍是个像样的字）。"""
    near = {"一": "二", "二": "一"}
    return [{c: q for c, q in ((ch, p), (near.get(ch), .01)) if c in chars} for ch, p in read(glyphs)]


def test_known_text_decides_when_both_sides_read_well():
    """「二｜日」和「一｜旦」（这里横＋块读作百）两边都成字，认字的首位分不出；知道整理本是「二日」就归上字，是「一百」就归下字。"""
    ink = np.zeros((200, 100), bool)
    bar(ink, 20), bar(ink, 70), block(ink, 100, 160)
    up, down = (np.where(ink, (np.arange(200) >= cut)[:, None].astype(np.int16), np.int16(-1)) for cut in (85, 50))
    assert SO.reassign(up, 2, P, read, [{"二"}, {"日"}], like) is None
    got = SO.reassign(up, 2, P, read, [{"一"}, {"百"}], like)
    assert np.array_equal(got.owner, down) and set(got.fits) == {0, 1} and SO.by_ref(got)
    # 只有一边更像、另一边没变：不算整理本支持
    from dataclasses import replace
    assert not SO.by_ref(replace(got, fits={0: (.5, .5), 1: (.01, .8)}))
    # 上格没有整理本字可比：下格从不像变成很像才算，一二三不能单独作证
    one = replace(got, fits={1: (.01, .8)})
    assert SO.by_ref(one, {1: "高"}) and not SO.by_ref(one, {1: "二"}) and not SO.by_ref(replace(got, fits={1: (.6, .8)}), {1: "高"})
    # 挪了两条格界，另一条两侧都没有字可比：不算
    assert SO.ref_supports([0, 1], [0], {1: (.01, .8)}) and not SO.ref_supports([0, 1, 4, 5], [0, 4], {1: (.01, .8)})
    # 两格都只涨一点：不算（三国志 06:126:8「遷轉」）
    assert not SO.ref_supports([0, 1], [0], {0: (.546, .706), 1: (.469, .678)}) and SO.ref_supports([0, 1], [0], {0: (.546, .706), 1: (.4, .678)})
    assert np.array_equal(SO.reassign(down, 2, P, read, [{"二"}, {"日"}], like).owner, up)
    # 该有的字怎么分都认不出来：那一格退回看首位概率，不算「按整理本比过」
    got = SO.reassign(up, 2, P, read, [{"一"}, {"龜"}], like)
    assert got is not None and set(got.fits) == {0}


def shape(draw):
    m = np.zeros((40, 100), bool)
    draw(m)
    return SO.bar_shape(m, P)


def test_only_bars_and_dot_bars_may_move():
    def slanted(m):
        for x in range(10, 90):
            m[20 - x // 8:27 - x // 8, x] = True

    def tou(m):
        m[25:32, 5:95] = m[5:26, 45:55] = True                      # 亠

    def grass(m):
        m[15:21, 5:95] = m[2:30, 25:32] = m[2:30, 65:72] = True     # 艹

    def roof(m):
        m[5:12, 5:95] = m[5:35, 5:12] = m[5:35, 88:95] = True       # 冖

    def legs(m):
        for i in range(30):
            m[i, 40 - i:46 - i] = m[i, 55 + i:61 + i] = True        # 八
    assert [shape(f) for f in (lambda m: bar(m, 10), slanted, tou, grass, roof, legs)] == ["bar", "bar", "dot_bar", None, None, None]


def test_other_parts_stay_even_if_they_read_better():
    """「自｜箠」：竹头归了上字认字分更高，也不许挪。"""
    ink = np.zeros((200, 100), bool)
    block(ink, 10, 80)
    ink[100:106, 10:90] = ink[92:118, 25:32] = ink[92:118, 65:72] = True
    block(ink, 130, 190)
    owner = np.where(ink, (np.arange(200)[:, None] >= 90).astype(int), -1).astype(np.int16)

    def greedy(gs):                                                 # 越匀越高分：专门诱它把头划走
        return [("息", .9) if 100 < g.shape[0] or g.shape[0] == 60 else ("箠", .1) for g in gs]
    assert SO.reassign(owner, 2, P, greedy) is None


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


def test_row_writes_only_moved_lines():
    """表行只写挪过的格界：上面那格的格号、新旧位置，整字列带逐 x 的折线。"""
    from open_guji_cv.products.kinds.cells import seam_ys
    m = _script()
    ink, _ = yi_bai_san()
    img = np.where(np.vstack([ink, np.zeros((100, 100), bool)]), 0, 255).astype(np.uint8)
    cells = [_cell(1, 0, 90), _cell(2, 90, 195), _cell(3, 195, 300), _cell(4, 300, 400, "blank")]
    row = m.column_row(img, NS(cells=cells, content_x=(0.0, 100.0)), P, read)
    assert [(ln["slot"], ln["was"]) for ln in row["lines"]] == [(1, 90.0), (2, 195.0)] and row["lines"][0]["y"] < 75
    assert all(len(seam_ys(ln["seam"])) == 100 for ln in row["lines"])
    assert [n["new"] for n in row["read"]] == ["一", "百", "三"]


def test_frame_line_is_not_a_bar_witness():
    """列头列尾的「二」让出一横：版框线会被算成一横，整理本不作证（漢書 02:65:3「周廻二」）；补进一横的、列中间的照算。"""
    m = _script()
    cells = [_cell(1, 0, 100), _cell(2, 100, 200), _cell(3, 200, 300)]
    down, up = ({"slot": 2, "was": 200.0, "y": y} for y in (240.0, 160.0))
    assert m.frame_as_bar(cells, cells, [down], ["廻", "廻", "二"])
    assert not m.frame_as_bar(cells, cells, [up], ["廻", "廻", "二"])
    assert not m.frame_as_bar(cells, cells, [down], ["廻", "廻", "高"])
    assert not m.frame_as_bar([*cells, _cell(4, 300, 400)], cells, [down], ["廻", "廻", "二"])
    assert m.frame_as_bar(cells, cells, [{"slot": 1, "was": 100.0, "y": 60.0}], ["二", "廻", "廻"])
    assert not m.frame_as_bar(cells, cells, [{"slot": 1, "was": 100.0, "y": 140.0}], ["二", "廻", "廻"])


def test_seam_line_follows_interleaved_strokes():
    """上字的脚伸进下字头的行里：直线必切掉一块，折线一个像素不切；没墨的 x 落在直线上。"""
    ink = np.zeros((200, 100), bool)
    ink[40:110, 60:90] = True
    owner = np.where(ink, 0, -1).astype(np.int16)
    owner[80:180, 5:40] = 1
    y, wrong = SO.straight_lines(owner, 2)[0]
    seam, cut = SO.seam_line(owner, 0, 0, 100, y)
    assert wrong > 0 and cut == 0 and len(seam) == 100
    assert max(seam[5:40]) <= 80 and min(seam[60:90]) >= 110 and seam[50] == round(y)


def test_apply_lines_copies_main_cut():
    """row_segment 套 `lines`：只换写到的格界，其余格、格号、种类原样；主切法变过（对不上 `was`）整行不用。"""
    from open_guji_cv.products.kinds.cells import CellRec, ColumnCells
    from open_guji_cv.steps.row_segment import ALT_STROKE_FLAG, _apply_stroke_lines
    img = np.full((400, 100), 255, np.uint8)
    img[195:205, 10:90] = 0
    cells = [CellRec(slot=i + 1, pos=i + 1, y0=100.0 * i, y1=100.0 * (i + 1), x0=0.0, x1=100.0, kind="char", order=i) for i in range(4)]
    main = ColumnCells(col=1, ok=True, n_body_slots=4, content_x=(0.0, 100.0), boundaries=[0.0, 100.0, 200.0, 300.0, 400.0], cells=cells)
    before = main.model_dump()
    got = _apply_stroke_lines(main, [{"slot": 2, "sub": None, "y": 190.0, "was": 200.0, "seam": {"n": 100, "runs": [[0, 190], [50, 185]]}}],
                              img, None, 0)
    assert got.origin == "model" and ALT_STROKE_FLAG in got.flags and got.boundaries == [0.0, 100.0, 190.0, 300.0, 400.0]
    assert got.cells[0] == cells[0] and got.cells[3] == cells[3]
    assert got.cells[1].seam_bottom == got.cells[2].seam_top == [190] * 50 + [185] * 50 and got.cells[2].ink_ratio > 0
    assert main.model_dump() == before
    assert _apply_stroke_lines(main, [{"slot": 2, "sub": None, "y": 190.0, "was": 210.0}], img, None, 0) is None     # 主切法变了
    assert _apply_stroke_lines(main, [{"slot": 4, "sub": None, "y": 390.0, "was": 400.0}], img, None, 0) is None     # 下面没有格


def test_stroke_alt_keeps_other_alts_and_skips_pinned():
    """套在最后的主切法上：本列已有别的备选就排第二（a2）不挤掉它；人裁过的列、列图高变了的列不套；没有这种行时原样返回。"""
    from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
    from open_guji_cv.steps.row_segment import RowSegmentStep
    cells = [CellRec(slot=i + 1, pos=i + 1, y0=100.0 * i, y1=100.0 * (i + 1), x0=0.0, x1=100.0, kind="char", order=i) for i in range(3)]

    def col(n, flags=()):
        return ColumnCells(col=n, ok=True, n_body_slots=3, content_x=(0.0, 100.0), cells=cells, flags=list(flags))
    pc = PageCells(page=7, period=100.0, ref_w=100.0, columns=[col(n) for n in (1, 2, 3)] + [col(4, ["roster"])], alt_columns=[col(2)])
    row = {"lines": [{"slot": 1, "sub": None, "y": 90.0, "was": 100.0}], "lines_h": 300}
    ctx = NS(image=lambda kind, key: np.full((300, 100), 255, np.uint8))
    wins = NS(column=lambda c: None, page_size=(100, 300))
    ov = NS(column=lambda page, c: NS(blocks_layout=c == 3))

    def run(table):
        return RowSegmentStep._stroke_alts(ctx, NS(ink_threshold=128), 7, pc, table, wins, ov)
    got = run({(7, n): row for n in (1, 2, 3, 4)})
    assert [(a.col, a.alt_id, a.origin) for a in got.alt_columns] == [(2, None, None), (1, None, "model"), (2, "a2", "model")]
    assert got.columns == pc.columns
    # 挪过的每一格都按整理本字比过才带上那份依据
    said = [{"slot": 1, "sub": None, "ref": "一"}, {"slot": 2, "sub": None, "ref": "百"}]
    flags = [run({(7, 1): {**row, "read": said, "by_ref": ok}}).alt_columns[-1].flags[-1] for ok in (True, False)]
    assert flags[0] == "stroke_ref：1=一,2=百" and flags[1].startswith("stroke_move")
    assert run({(7, 1): {**row, "lines_h": 310}}) is pc and run({(7, 1): {"cells": []}}) is pc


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
    row = m.column_row(img, NS(cells=cells, content_x=(x0, x1)), kw["period"], m.reader()[0])
    assert "".join(n["new"] for n in row["read"]) == "一百三十"
