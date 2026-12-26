"""Phase 3B: stroke_moves_gen 读取定字收尾挑中的备选切法列（alt_cols），而非只看主切法。"""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core import stroke_moves as SM
from open_guji_cv.core.spec import page_key
from open_guji_cv.ops import stroke_moves_gen as G
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.recog import (
    AlignRec,
    AltDraft,
    AltMore,
    PageAdmit,
    PageAlignRef,
)
from open_guji_cv.products.store import ProductStore


def _make_col(col: int, origin: str = "grid", alt_id: str | None = None, flags: list[str] | None = None,
              y_shift: float = 0.0) -> ColumnCells:
    cells = [
        CellRec(slot=1, pos=1, x0=0.0, y0=0.0 + y_shift, x1=40.0, y1=40.0 + y_shift, kind="char", order=1),
        CellRec(slot=2, pos=2, x0=0.0, y0=40.0 + y_shift, x1=40.0, y1=80.0 + y_shift, kind="char", order=2),
    ]
    return ColumnCells(
        col=col,
        ok=True,
        n_body_slots=2,
        period=40.0,
        content_x=(0.0, 40.0),
        cells=cells,
        flags=list(flags or []),
        origin=origin,
        alt_id=alt_id,
    )


def _rec(col: int, slot: int, ch: str, sub: str | None = None) -> AlignRec:
    return AlignRec(
        id=f"b:1:{col}:{slot}{sub or ''}",
        col=col,
        slot=slot,
        sub=sub,
        align_char=ch,
        align_op="equal",
    )


def _write_json_step(store: ProductStore, book: str, step: str, page: int, payload: dict) -> None:
    p = store.path(book, step, page_key(page))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _make_ctx(tmp_path, book: str, page: int, cells: PageCells, align_ref: PageAlignRef,
              admit: PageAdmit | None = None, admit_step: str = "char_decide") -> NS:
    store = ProductStore(tmp_path)
    store.write(book, "row_segment", page_key(page), {"cells": cells})
    store.write(book, "align_ref", page_key(page), {"align_ref": align_ref})
    if admit is not None:
        _write_json_step(store, book, admit_step, page, {admit_step: admit.model_dump(mode="json")})
    products = {"cells": cells, "align_ref": align_ref}
    if admit is not None:
        products[admit_step] = admit
    return NS(
        book=NS(id=book),
        store=store,
        product=lambda kind, pg: products[kind],
    )


@pytest.fixture
def sm_table(tmp_path, monkeypatch):
    monkeypatch.setattr(SM, "table_path", lambda book: tmp_path / "stroke_moves" / f"{book}.jsonl")


def test_no_alt_cols_is_byte_identical(tmp_path, monkeypatch):
    c1 = _make_col(1, origin="grid")
    c2 = _make_col(2, origin="grid")
    c2_alt = _make_col(2, origin="noprior", alt_id="a1", flags=["alt_cut：x"], y_shift=3.0)
    cells = PageCells(page=1, columns=[c1, c2], alt_columns=[c2_alt], period=40.0, ref_w=40.0)
    ar = PageAlignRef(
        page=1,
        anchored=True,
        chars=[_rec(1, 1, "甲"), _rec(2, 1, "乙")],
        alt_cand=[2],
        alt_draft=AltDraft(chars=[_rec(2, 1, "丙")]),
    )
    ctx = _make_ctx(tmp_path, "b_noalt", 1, cells, ar, admit=PageAdmit(page=1))

    win = G.winning_columns(ctx, 1, cells)
    assert [(c.col, c.origin, aid) for c, aid in win] == [(1, "grid", None), (2, "grid", None)]
    assert G.ref_chars(ctx, 1) == {(1, 1, ""): "甲", (2, 1, ""): "乙"}

    expected_raw = json.dumps(
        [G.REV, [c.model_dump(mode="json") for c in cells.columns], [[1, 1, "", "甲"], [2, 1, "", "乙"]]],
        sort_keys=True,
        ensure_ascii=False,
    )
    assert G.input_key(ctx, 1) == hashlib.sha256(expected_raw.encode()).hexdigest()[:16]

    monkeypatch.setattr(G, "_image", lambda *a: np.zeros((100, 40), dtype=np.uint8))
    seen = []

    def fake_col_row(img, col, period, read, refs, like):
        seen.append((col.col, col.origin, dict(refs)))
        return {"lines": [{"slot": 1, "sub": None, "y": 38.0, "was": 40.0}], "by_ref": True, "gain": 1.0, "read": []}

    monkeypatch.setattr(G, "column_row", fake_col_row)
    rows = G.look_page(ctx, 1, None, None)
    assert seen == [(1, "grid", {(1, ""): "甲"}), (2, "grid", {(1, ""): "乙"})]
    assert len(rows) == 2
    for r in rows:
        assert "base_alt_id" not in r
    assert list(rows[0].keys()) == ["vol", "page", "col", "lines_h", "src", "lines", "by_ref", "gain", "read"]


def test_list_alt_cols_selects_a1_and_tags_only_alt_row(tmp_path, monkeypatch):
    c1 = _make_col(1, origin="grid")
    c2 = _make_col(2, origin="grid")
    # Legacy alt column with alt_id=None must still match a1
    c2_a1 = _make_col(2, origin="noprior", alt_id=None, flags=["alt_cut：yolo"], y_shift=5.0)
    cells = PageCells(page=1, columns=[c1, c2], alt_columns=[c2_a1], period=40.0, ref_w=40.0)
    ar = PageAlignRef(
        page=1,
        anchored=True,
        chars=[_rec(1, 1, "甲"), _rec(2, 1, "旧"), _rec(2, 2, "漏")],
        alt_cand=[2],
        alt_draft=AltDraft(chars=[_rec(2, 1, "新")]),
    )
    admit = PageAdmit(page=1, alt_cols=[2])
    ctx = _make_ctx(tmp_path, "b_list", 1, cells, ar, admit=admit)

    win = G.winning_columns(ctx, 1, cells)
    assert [(c.col, c.origin, aid) for c, aid in win] == [(1, "grid", None), (2, "noprior", "a1")]
    assert win[1][0] is c2_a1

    # Stale main slot (2, 2) must NOT leak when alt_draft.chars replaces col 2
    assert G.ref_chars(ctx, 1) == {(1, 1, ""): "甲", (2, 1, ""): "新"}

    monkeypatch.setattr(G, "_image", lambda *a: np.zeros((100, 40), dtype=np.uint8))
    seen = []

    def fake_col_row(img, col, period, read, refs, like):
        seen.append((col.col, col.origin, dict(refs)))
        return {"lines": [{"slot": 1, "sub": None, "y": 43.0, "was": 45.0}], "by_ref": True, "gain": 2.0, "read": []}

    monkeypatch.setattr(G, "column_row", fake_col_row)
    rows = G.look_page(ctx, 1, None, None)
    assert seen == [(1, "grid", {(1, ""): "甲"}), (2, "noprior", {(1, ""): "新"})]
    by_col = {r["col"]: r for r in rows}
    assert "base_alt_id" not in by_col[1]
    assert by_col[2]["base_alt_id"] == "a1"


def test_dict_alt_cols_multi_id_and_fallbacks(tmp_path, monkeypatch):
    c1 = _make_col(1, origin="grid")
    c2 = _make_col(2, origin="grid")
    c3 = _make_col(3, origin="grid")
    c4 = _make_col(4, origin="grid")
    c5 = _make_col(5, origin="grid")
    alts = [
        _make_col(2, origin="noprior", alt_id="a1", flags=["alt_cut：yolo"], y_shift=2.0),
        _make_col(3, origin="nojz", alt_id="a1", flags=["alt_nojz：x"], y_shift=1.0),
        _make_col(3, origin="table", alt_id="a2", flags=["alt_cuts：colnet"], y_shift=4.0),
        # col 4 deliberately missing a2 -> fallback to main
        # col 5 has a1 in alt_columns, but align_ref alt_draft lacks chars for col 5 -> fallback to main ref chars
        _make_col(5, origin="noprior", alt_id="a1", flags=["alt_cut：yolo"], y_shift=6.0),
    ]
    cells = PageCells(page=1, columns=[c1, c2, c3, c4, c5], alt_columns=alts, period=40.0, ref_w=40.0)
    ar = PageAlignRef(
        page=1,
        anchored=True,
        chars=[
            _rec(1, 1, "一"),
            _rec(2, 1, "旧二"),
            _rec(3, 1, "旧三"),
            _rec(4, 1, "四"),
            _rec(5, 1, "五"),
        ],
        alt_cand=[2],  # col 5 not in alt_cand -> fallback to main ref chars
        alt_draft=AltDraft(chars=[_rec(2, 1, "新二")]),
        alt_more={
            "a2": AltMore(cand=[3], draft=AltDraft(chars=[_rec(3, 1, "新三")])),
        },
    )
    admit = PageAdmit(page=1, alt_cols={2: "a1", 3: "a2", 4: "a2", 5: "a1"})
    ctx = _make_ctx(tmp_path, "b_multi", 1, cells, ar, admit=admit)

    win = G.winning_columns(ctx, 1, cells)
    assert [(c.col, c.origin, aid) for c, aid in win] == [
        (1, "grid", None),
        (2, "noprior", "a1"),
        (3, "table", "a2"),
        (4, "grid", None),
        (5, "noprior", "a1"),
    ]
    used_alt = {c.col: aid for c, aid in win if aid}
    assert G.ref_chars(ctx, 1, used_alt) == {
        (1, 1, ""): "一",
        (2, 1, ""): "新二",
        (3, 1, ""): "新三",
        (4, 1, ""): "四",
        (5, 1, ""): "五",
    }

    monkeypatch.setattr(G, "_image", lambda *a: np.zeros((100, 40), dtype=np.uint8))
    monkeypatch.setattr(
        G,
        "column_row",
        lambda *a: {"lines": [{"slot": 1, "sub": None, "y": 38.0, "was": 40.0}], "by_ref": True, "gain": 1.0, "read": []},
    )
    by_col = {r["col"]: r for r in G.look_page(ctx, 1, None, None)}
    assert "base_alt_id" not in by_col[1]
    assert by_col[2]["base_alt_id"] == "a1"
    assert by_col[3]["base_alt_id"] == "a2"
    assert "base_alt_id" not in by_col[4]
    assert by_col[5]["base_alt_id"] == "a1"


def test_legacy_seed_admit_dir_supported(tmp_path):
    c1 = _make_col(1, origin="grid")
    c2 = _make_col(2, origin="grid")
    c2_a2 = _make_col(2, origin="table", alt_id="a2", y_shift=2.0)
    cells = PageCells(page=1, columns=[c1, c2], alt_columns=[c2_a2], period=40.0, ref_w=40.0)
    ar = PageAlignRef(page=1, anchored=True, chars=[_rec(1, 1, "甲"), _rec(2, 1, "乙")])
    admit = PageAdmit(page=1, alt_cols={2: "a2"})
    ctx = _make_ctx(tmp_path, "b_legacy", 1, cells, ar, admit=admit, admit_step="seed_admit")

    win = G.winning_columns(ctx, 1, cells)
    assert [(c.col, c.origin, aid) for c, aid in win] == [(1, "grid", None), (2, "table", "a2")]


def test_stroke_move_alt_does_not_oscillate(tmp_path, sm_table):
    c2_main = _make_col(2, origin="grid")
    c2_yolo = _make_col(2, origin="noprior", alt_id="a1", flags=["alt_cut：yolo"], y_shift=2.0)
    c2_sm = _make_col(
        2,
        origin="model",
        alt_id="a2",
        flags=["stroke_move：主切法只挪了几条格界的备选（横画改归邻格），下游按列挑"],
        y_shift=3.0,
    )
    cells_no_yolo = PageCells(page=1, columns=[c2_main], alt_columns=[c2_sm.model_copy(update={"alt_id": "a1"})], period=40.0, ref_w=40.0)
    cells_with_yolo = PageCells(page=1, columns=[c2_main], alt_columns=[c2_yolo, c2_sm], period=40.0, ref_w=40.0)
    ar = PageAlignRef(page=1, anchored=True, chars=[_rec(2, 1, "甲")])

    # Case 1: stroke_move derived from main -> falls back to main, input_key matches main
    ctx_main = _make_ctx(tmp_path / "m1", "b_sm1", 1, cells_no_yolo, ar, admit=None)
    ctx_sm_main = _make_ctx(tmp_path / "m2", "b_sm2", 1, cells_no_yolo, ar, admit=PageAdmit(page=1, alt_cols=[2]))
    assert G.winning_columns(ctx_sm_main, 1, cells_no_yolo) == [(c2_main, None)]
    assert G.input_key(ctx_sm_main, 1) == G.input_key(ctx_main, 1)

    # Case 2: stroke_move derived from a1 -> prev_base restores (a1, "a1") stably
    SM.update("b_sm3", {1: {"page": 1, "in": "k", "rows": [{"col": 2, "base_alt_id": "a1", "lines": []}]}})
    ctx_sm_alt = _make_ctx(tmp_path / "m3", "b_sm3", 1, cells_with_yolo, ar, admit=PageAdmit(page=1, alt_cols={2: "a2"}))
    assert G.winning_columns(ctx_sm_alt, 1, cells_with_yolo) == [(c2_yolo, "a1")]


def test_input_key_changes_when_non_stroke_alt_wins(tmp_path):
    c2_main = _make_col(2, origin="grid")
    c2_yolo = _make_col(2, origin="noprior", alt_id="a1", flags=["alt_cut：yolo"], y_shift=4.0)
    cells = PageCells(page=1, columns=[c2_main], alt_columns=[c2_yolo], period=40.0, ref_w=40.0)
    ar = PageAlignRef(
        page=1,
        anchored=True,
        chars=[_rec(2, 1, "甲")],
        alt_cand=[2],
        alt_draft=AltDraft(chars=[_rec(2, 1, "乙")]),
    )
    ctx_main = _make_ctx(tmp_path / "k1", "b_ik", 1, cells, ar, admit=PageAdmit(page=1))
    ctx_alt = _make_ctx(tmp_path / "k2", "b_ik", 1, cells, ar, admit=PageAdmit(page=1, alt_cols=[2]))
    assert G.input_key(ctx_main, 1) != G.input_key(ctx_alt, 1)
