# -*- coding: utf-8 -*-
"""`align_ref` 页钉位（`page_pins`，2026-10-28，GUJI-750 史记文渊阁）。

手写本冷启动，载体串全是乱码、8-gram 锚不上；但我们的页与整理本半叶的对应是确定的，
所以给一份 `{book, page, head}` 钉位表，直接按半叶头定窗口起点 / 列→行。
钉住：半叶头进行表、钉位只在配了且找得到半叶头时生效、坐标对位按半叶头对列、
现役对位以半叶起点为窗口（乱码载体也能对上）、对不上不硬出标签、没配钉位时参数 dump 不变。
"""
from __future__ import annotations

import json

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, write_product
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch
from open_guji_cv.steps import align_ref as A
from open_guji_cv.steps import align_ref_coord as C
from open_guji_cv.steps.align_ref import AlignRefParams, AlignRefStep

BOOK, PAGE = "tbook", 1
HEADS = ["0243-0005 243-1b h0", "0243-0005 243-1b h1", "0243-0008 243-2a h0"]


def _body(n, width=8):
    base = 0x4E00
    return ["".join(chr(base + i * width + k) for k in range(width)) for i in range(n)]


def _grid(tmp_path):
    body = _body(24)
    raw = "".join(f"#@ {h}\n" + "\n".join(body[k * 8:(k + 1) * 8]) + "\n" for k, h in enumerate(HEADS))
    corpus = tmp_path / "grid.txt"
    corpus.write_text(raw, encoding="utf-8")
    return body, str(corpus)


def _pins(tmp_path, monkeypatch, rows):
    f = tmp_path / "pins.jsonl"
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(A, "_pin_file", lambda name: f)
    A._page_pin_heads.cache_clear()
    A._head_index.cache_clear()
    return "pins.jsonl"


def test_parse_lines_keeps_leaf_head_text(tmp_path):
    _body_, corpus = _grid(tmp_path)
    lines, _ = C.ref_lines(corpus)
    heads = {ln.head: ln.idx for ln in lines if ln.leaf_start}
    assert heads == {HEADS[0]: 0, HEADS[1]: 8, HEADS[2]: 16}
    assert all(ln.head == "" for ln in lines if not ln.leaf_start)


def test_page_pin_resolves_line_and_han_offset(tmp_path, monkeypatch):
    _b, corpus = _grid(tmp_path)
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": 1, "head": HEADS[1]},
                                         {"book": BOOK, "page": 2, "head": "不存在 的 头"}])
    p = AlignRefParams(corpus=corpus, page_pins=name)
    assert A.page_pin(p, BOOK, 1) == (HEADS[1], 8, 64)       # 第 2 个半叶：前面 8 列 × 8 字
    assert A.page_pin(p, BOOK, 2) is None                    # 头在整理本里找不到 → 当没钉
    assert A.page_pin(p, BOOK, 3) is None                    # 没钉这页
    assert A.page_pin(p, "别册", 1) is None                   # 钉位按册分
    assert A.page_pin(AlignRefParams(corpus=corpus), BOOK, 1) is None


def test_pin_map_columns_follow_leaf_head_and_stay_inside_leaf(tmp_path):
    body, corpus = _grid(tmp_path)
    lines, _ = C.ref_lines(corpus)
    carriers = [(c, body[8 + c - 1]) for c in range(1, 10)]   # 第 9 列已出本半叶
    pm = A._pin_map(carriers, lines, 8)
    assert pm.base == 8 and pm.col_line == {c: 8 + c - 1 for c in range(1, 9)}
    assert pm.past_leaf == [9]                                 # 过了本半叶末行的列单记（align_ref 2.5）
    # 整页载体乱码：不靠载体定位，列照样按半叶头对上
    pm = A._pin_map([(c, "龘龘龘龘") for c in range(1, 9)], lines, 16)
    assert pm.col_line == {c: 16 + c - 1 for c in range(1, 9)}


def _page(ctx, body_leaf, garbage):
    cols_m, cols_c = [], []
    for ci, text in enumerate(body_leaf, start=1):
        mrecs, crecs = [], []
        for i, ch in enumerate(text):
            slot = i + 1
            mrecs.append(MatchRec(id=f"{BOOK}:{PAGE}:{ci}:{slot}", slot=slot, verdict="unsure", cov=0.5,
                                  candidates=[("龘" if garbage else ch, 0.5)]))
            crecs.append(CellRec(slot=slot, pos=slot, y0=i * 100, y1=(i + 1) * 100, x0=0, x1=100,
                                 kind="char", order=i))
        cols_m.append(ColumnMatch(col=ci, ok=True, chars=mrecs))
        cols_c.append(ColumnCells(col=ci, ok=True, n_body_slots=8, period=100.0, border_top=0.0, cells=crecs))
    write_product(ctx, "glyph_match", PAGE, glyph_match=PageMatch(page=PAGE, columns=cols_m))
    write_product(ctx, "row_segment", PAGE, cells=PageCells(page=PAGE, period=100.0, ref_w=100.0, columns=cols_c))


def _run(ctx, corpus, pins, **kw):
    from open_guji_cv.core.step import RunContext
    p = AlignRefParams(corpus=corpus, coord="on", page_pins=pins, **kw)
    return AlignRefStep().run_page(
        RunContext(ctx.book, ctx.store, ctx.cache, params={"align_ref": p}, log=lambda s: None), PAGE)["align_ref"]


def test_pinned_page_aligns_even_when_carrier_is_mostly_wrong(tmp_path, monkeypatch):
    """载体 3/4 认错（8-gram 一个都不会命中）：不钉锚不上；钉了就以半叶起点为窗口，equal 字出标签。"""
    body, corpus = _grid(tmp_path)
    leaf = body[8:16]
    # 每列只保留第 1、2、5、6 字对的（连续对的 ≤2，凑不出 8-gram）
    noisy = ["".join(ch if k in (0, 1, 4, 5) else "龘" for k, ch in enumerate(t)) for t in leaf]
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    _page(ctx, noisy, garbage=False)
    free = _run(ctx, corpus, "")
    assert not free.anchored
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": PAGE, "head": HEADS[1]}])
    pinned = _run(ctx, corpus, name)
    assert pinned.anchored and pinned.anchor_via == "pin"
    got = {c.id: c.align_char for c in pinned.chars if c.align_op == "equal"}
    assert got[f"{BOOK}:{PAGE}:3:1"] == leaf[2][0]
    # 坐标对位：整列按半叶头配，不依赖认字
    assert pinned.coord_cols == list(range(1, 9)), pinned.coord_fallback
    assert "页钉位" in pinned.coord_note


def test_pinned_but_unmatched_page_is_not_forced(tmp_path, monkeypatch):
    """钉了但整页对不上（表页、半叶头钉错）：不拿错窗口硬出标签，note 写明。"""
    body, corpus = _grid(tmp_path)
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    _page(ctx, body[16:24], garbage=False)      # 实际是第 3 个半叶
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": PAGE, "head": HEADS[0]}])   # 钉错成第 1 个半叶
    r = _run(ctx, corpus, name)
    assert not r.anchored and "页钉位" in r.note and r.chars == []


def test_page_pins_off_leaves_params_dump_and_hash_unchanged():
    d = AlignRefParams(corpus="x").model_dump()
    assert "page_pins" not in d and "page_pins_fingerprint" not in d and "pin_min_equal_frac" not in d
    on = AlignRefParams(corpus="x", page_pins="pins.jsonl").model_dump()
    assert on["page_pins"] == "pins.jsonl" and on["page_pins_fingerprint"]


def test_leaf_col_shift_detects_whole_page_off_by_one(tmp_path):
    """整页错一列（半叶拆页偏了一列：后汉书册 30 p114，2026-12-14）：各列整体对上一行／下一行才对得上 → 报错位；
    正常页、只有个别列像邻行的页不报。"""
    body, corpus = _grid(tmp_path)
    lines, _ = C.ref_lines(corpus)
    # 页图右边裁掉了半叶第 1 列：图上第 c 列＝整理本第 c+1 行，第 8 列空
    right_cut = [(c, body[8 + c]) for c in range(1, 8)]
    assert C.leaf_col_shift(right_cut, lines, 8) == (1, 7)
    # 页图右边多出一条空白列：图上第 c 列＝整理本第 c−1 行，第 1 列空
    left_cut = [(c, body[8 + c - 2]) for c in range(2, 9)]
    assert C.leaf_col_shift(left_cut, lines, 8) == (-1, 7)
    assert C.leaf_col_shift([(c, body[8 + c - 1]) for c in range(1, 9)], lines, 8) == (0, 0)
    # 只有两列像邻行：不够 COORD_SHIFT_MIN_COLS，不报
    two = [(c, body[8 + c - 1]) for c in range(1, 7)] + [(7, body[8 + 7]), (8, body[8 + 8])]
    assert C.leaf_col_shift(two, lines, 8) == (0, 0)
    # 乱码载体不投票
    assert C.leaf_col_shift([(c, "龘龘龘龘") for c in range(1, 9)], lines, 8) == (0, 0)


def test_pinned_page_off_by_one_column_falls_back_with_shift_reason(tmp_path, monkeypatch):
    """钉了位、但页图整体错一列：不按错位硬配，整页每列退回 `COORD_COL_SHIFT`（不再记「列行对应不成立」散成逐格切分问题），note 写明。"""
    body, corpus = _grid(tmp_path)
    shifted = body[9:16]                     # 图上 7 列＝整理本这半叶第 2–8 行（第 1 行被裁掉）
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    _page(ctx, shifted, garbage=False)
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": PAGE, "head": HEADS[1]}])
    out = _run(ctx, corpus, name, coord_col_shift=False)
    assert out.coord_cols == []
    assert out.coord_fallback == {str(c): C.COORD_COL_SHIFT for c in range(1, 8)}
    assert "整页错一列" in out.coord_note and "c+1" in out.coord_note
    # 缺省（coord_col_shift，2027-01-01）：7 列的字一致说错一列，就照图挪过来对，note 照样写明
    out = _run(ctx, corpus, name)
    assert out.coord_cols == list(range(1, 8)) and not out.coord_fallback
    assert {c.ref_char for c in out.coord if c.col == 1} == set(body[9])
    assert "整页错一列" in out.coord_note and "c+1" in out.coord_note and "疑拆页偏移" in out.coord_note
    # 只有 3 列有字：票数不够照挪，仍整页退回等人看
    _page(ctx, shifted[:3], garbage=False)
    out = _run(ctx, corpus, name)
    assert out.coord_cols == [] and set(out.coord_fallback.values()) == {C.COORD_COL_SHIFT}


def test_stale_row_offset_is_corrected_by_page_text(tmp_path, monkeypatch):
    """页图重拆后，以前钉的 `row_offset` 成了错的（漢書 23:5–7、三國志 03:151）：整页的字都说不用挪，就不挪。"""
    body, corpus = _grid(tmp_path)
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    _page(ctx, body[8:16], garbage=False)
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": PAGE, "head": HEADS[1], "row_offset": 1}])
    assert _run(ctx, corpus, name, coord_col_shift=False).coord_cols == []
    out = _run(ctx, corpus, name)
    assert out.coord_cols == list(range(1, 9)) and "行偏移 +1 已过期" in out.coord_note


def test_col_shift_param_default_on_without_changing_fingerprint():
    assert "coord_col_shift" not in AlignRefParams().model_dump()
    off = AlignRefParams(coord_col_shift=False)
    assert AlignRefParams(**off.model_dump()).coord_col_shift is False


# ── row_offset（钉位行可选整数：识别第 c 列对半叶头后第 c−1+row_offset 行，2026-12-17 汉书23 p5/p6/p7）──

def test_page_pin_row_offset_shifts_han_offset_but_not_head_line(tmp_path, monkeypatch):
    _b, corpus = _grid(tmp_path)
    name = _pins(tmp_path, monkeypatch, [
        {"book": BOOK, "page": 1, "head": HEADS[1], "row_offset": 1},
        {"book": BOOK, "page": 2, "head": HEADS[1], "row_offset": -2},
        {"book": BOOK, "page": 3, "head": HEADS[1], "row_offset": 0},
        {"book": BOOK, "page": 4, "head": HEADS[1], "row_offset": "x"}])
    p = AlignRefParams(corpus=corpus, page_pins=name)
    assert A.page_pin(p, BOOK, 1) == (HEADS[1], 8, 72) and A.page_pin_row_offset(p, BOOK, 1) == 1
    assert A.page_pin(p, BOOK, 2) == (HEADS[1], 8, 48) and A.page_pin_row_offset(p, BOOK, 2) == -2
    assert A.page_pin(p, BOOK, 3) == (HEADS[1], 8, 64) and A.page_pin_row_offset(p, BOOK, 3) == 0
    assert A.page_pin(p, BOOK, 4) == (HEADS[1], 8, 64) and A.page_pin_row_offset(p, BOOK, 4) == 0   # 非整数当 0
    assert A.page_pin_row_offset(p, BOOK, 9) == 0                                                   # 没钉


def test_pin_map_row_offset_shifts_lines_and_window(tmp_path):
    body, corpus = _grid(tmp_path)
    lines, _ = C.ref_lines(corpus)
    pm = A._pin_map([(c, "龘龘龘龘") for c in range(1, 9)], lines, 8, 1)
    assert pm.col_line == {c: 8 + c for c in range(1, 9)} and not pm.past_leaf   # 半叶行区间整体后挪一行
    pm = A._pin_map([(c, "龘龘龘龘") for c in range(1, 10)], lines, 8, -1)
    assert pm.col_line == {c: 8 + c - 2 for c in range(1, 9)} and pm.past_leaf == [9]
    assert "行偏移 -1" in pm.note


def test_pin_map_extra_column_from_next_leaf_needs_its_text(tmp_path):
    """拆页多带进邻叶一整列：字对得上顺延那一行才对；页边裁剩半列、认出乱字的仍算过了半叶。"""
    body, corpus = _grid(tmp_path)
    lines, _ = C.ref_lines(corpus)
    for off, li in ((0, 16), (-1, 15)):
        extra = lines[li].text
        assert A._pin_map([(9, extra)], lines, 8, off, over_leaf=True).col_line == {9: li}
        assert A._pin_map([(9, extra)], lines, 8, off).past_leaf == [9]                      # 缺省不认
        pm = A._pin_map([(9, extra[:3] + "龘龘龘龘")], lines, 8, off, over_leaf=True)
        assert not pm.col_line and pm.past_leaf == [9]


def test_pinned_page_with_row_offset_aligns_shifted_leaf(tmp_path, monkeypatch):
    """整理本这一半叶的行界与页差一行：页上第 c 列是整理本 8+c 行；不带 row_offset 对不上，带了整页对上。"""
    body, corpus = _grid(tmp_path)
    page_lines = body[9:17]                             # 页上 8 列＝整理本第 9–16 行（head 的行 8 再往后一行）
    noisy = ["".join(ch if k in (0, 1, 4, 5) else "龘" for k, ch in enumerate(t)) for t in page_lines]
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    _page(ctx, noisy, garbage=False)
    name = _pins(tmp_path, monkeypatch, [{"book": BOOK, "page": PAGE, "head": HEADS[1], "row_offset": 1}])
    r = _run(ctx, corpus, name)
    assert r.anchored and r.anchor_via == "pin"
    got = {c.id: c.align_char for c in r.chars if c.align_op == "equal"}
    assert got[f"{BOOK}:{PAGE}:3:1"] == page_lines[2][0]
    assert r.coord_cols == list(range(1, 9)), r.coord_fallback
    assert "行偏移 +1" in r.coord_note
