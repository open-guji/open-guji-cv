# -*- coding: utf-8 -*-
"""Stage 2 wiring tests: lossless daizhige `runs_spec`, side-aware `half_a`/`half_b`, and exact `(k_a, k_b)` splitting."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.impl.keben import row_boundaries as rb
from open_guji_cv.steps import row_segment as rs
from open_guji_cv.steps import row_segment_pagemap as pm


def _make_col_img(h: int, w: int, rects: list[tuple[int, int, int, int]]) -> np.ndarray:
    """White grayscale column image with dark ink rectangles `(y0, y1, x0, x1)`."""
    img = np.full((h, w), 255, dtype=np.uint8)
    for y0, y1, x0, x1 in rects:
        img[y0:y1, x0:x1] = 20
    return img


def _even_rects(top: int, bot: int, n: int, x0: int, x1: int, fill: float = 0.72) -> list[tuple[int, int, int, int]]:
    pitch = (bot - top) / n
    out = []
    for i in range(n):
        cy = top + (i + 0.5) * pitch
        hh = max(4.0, pitch * fill)
        out.append((int(round(cy - hh / 2)), int(round(cy + hh / 2)), x0, x1))
    return out


# ── 1. Default-off invariance ────────────────────────────────────────────────


def test_default_off_params_dump_and_layout_kw():
    d_off = rs.RowSegmentParams().model_dump()
    assert "use_dzg_runs_spec" not in d_off

    d_on = rs.RowSegmentParams(use_dzg_runs_spec=True).model_dump()
    assert d_on["use_dzg_runs_spec"] is True

    lay = {
        "slots": [1, 2, 3, 4],
        "notes": [2, 3],
        "half": [4],
        "half_a": [],
        "half_b": [4],
        "runs_spec": [
            {"t": "text", "start": 1, "end": 1, "n": 1},
            {"t": "note", "start": 2, "end": 4, "n_a": 2, "n_b": 3, "a_slots": [2, 3], "b_slots": [2, 3, 4], "dense": False},
        ],
    }
    occ = {1, 2, 3, 4}

    kw_off, fjz_off, fmain_off = rs._layout_kw(lay, occ, 4, 0)
    assert set(kw_off) == {"slot_mask", "half_notes"}
    assert kw_off["half_notes"] == {4}
    assert fjz_off == {2, 3}
    assert fmain_off == {1}

    # With use_runs_spec=True and full signature
    kw_on, fjz_on, fmain_on = rs._layout_kw(
        lay, occ, 4, 0,
        use_runs_spec=True,
        seg_params={"half_a_notes", "half_b_notes", "note_run_counts"},
    )
    assert "half_a_notes" not in kw_on  # empty half_a omitted
    assert kw_on["half_b_notes"] == {4}
    assert kw_on["note_run_counts"] == [{"start": 2, "end": 4, "n_a": 2, "n_b": 3, "dense": False}]
    assert fjz_on == fjz_off and fmain_on == fmain_off

    # With older fork signature lacking the new kwargs
    kw_fork, _, _ = rs._layout_kw(lay, occ, 4, 0, use_runs_spec=True, seg_params={"slot_mask", "half_notes"})
    assert set(kw_fork) == {"slot_mask", "half_notes"}


# ── 2. row_segment_pagemap detail preservation ───────────────────────────────


@pytest.fixture
def dzg_pins_corpus(tmp_path, monkeypatch):
    dz = tmp_path / "daizhige"
    dz.mkdir()
    recs = [
        {
            "id": "0243-0001",
            "cols": [
                {
                    "no": 0,
                    "runs": [
                        {"t": "text", "start": 0, "s": "天"},
                        {"t": "note", "start": 1, "r": [[0, "甲乙"]], "l": [[0, "丙丁戊"]]},
                    ],
                },
                {
                    "no": 1,
                    "runs": [
                        {"t": "text", "start": 0, "s": "地"},
                        {"t": "note", "start": 1, "r": [[0, "子丑寅卯"]], "l": [[0, "辰巳午"]]},
                    ],
                },
                {
                    "no": 8,
                    "runs": [
                        {"t": "note", "start": 0, "r": [[0, "右一右二"]], "l": [[0, "左一"]]},
                    ],
                },
            ],
        },
        {
            "id": "0243-0002",
            "cols": [
                {
                    "no": 0,
                    "runs": [
                        {"t": "note", "start": 0, "r": [], "l": [[0, "孤左"]]},
                    ],
                }
            ],
        },
    ]
    (dz / "0243.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
        encoding="utf-8",
    )
    pins = [
        {"book": "01", "page": 1, "head": "0243-0001 243-1a h0"},
        {"book": "01", "page": 2, "head": "0243-0001 243-1a h0", "row_offset": 1},
        {"book": "01", "page": 3, "head": "0243-0001 243-1a h1", "row_offset": 8},
    ]
    (tmp_path / "page_pins.jsonl").write_text(
        "\n".join(json.dumps(p) for p in pins) + "\n",
        encoding="utf-8",
    )
    import open_guji_cv.core.workspace as ws
    monkeypatch.setattr(pm, "_dz_dir", lambda: dz)
    monkeypatch.setattr(ws, "corpus_path", lambda name: tmp_path / name)
    pm._SRC_SHA.clear()
    pm._LAYOUT_MEMO.clear()
    pm._LAYOUT_DETAIL_MEMO.clear()
    pm._HALVES.clear()
    return tmp_path


def test_build_from_pins_default_unchanged_and_detail_preserved(dzg_pins_corpus):
    plain = pm.build_from_pins("01", "page_pins.jsonl")
    assert all("half_a" not in r and "half_b" not in r and "runs_spec" not in r for r in plain)

    detail = pm.build_from_pins("01", "page_pins.jsonl", include_detail=True)
    detail2 = pm.build_from_pins_detail("01", "page_pins.jsonl")
    assert detail == detail2

    by_key = {(r["page"], r["col"]): r for r in detail}

    # Normal pin page 1, col 1: left-only half note at slot 4
    r11 = by_key[(1, 1)]
    assert r11["half"] == [4]
    assert r11["half_a"] == []
    assert r11["half_b"] == [4]
    assert r11["n_char"] == 1 and r11["n_a"] == 2 and r11["n_b"] == 3
    assert r11["runs_spec"][1] == {
        "t": "note", "start": 2, "end": 4, "n_a": 2, "n_b": 3,
        "a_slots": [2, 3], "b_slots": [2, 3, 4], "dense": False,
    }

    # row_offset=1 shifted pin: page 2, col 1 points to no=1
    r21 = by_key[(2, 1)]
    assert r21["half_a"] == [5] and r21["half_b"] == []
    assert r21["n_a"] == 4 and r21["n_b"] == 3

    # row_offset=1 shifted across half-leaf boundary: page 2, col 8 points to no=8 ("右一右二" vs "左一")
    r28 = by_key[(2, 8)]
    assert r28["dzg"] == "0243-0001h1"
    assert r28["half_a"] == [3, 4] and r28["half_b"] == []

    # row_offset=8 shifted across record boundary: page 3, col 1 points to 0243-0002 no=0
    r31 = by_key[(3, 1)]
    assert r31["dzg"] == "0243-0002h0"
    assert r31["half_a"] == [] and r31["half_b"] == [1, 2]
    assert r31["n_a"] == 0 and r31["n_b"] == 2


def test_layout_for_detail_separate_cache_does_not_mutate_base(dzg_pins_corpus, tmp_path):
    class _FakeStore:
        def step_dir(self, book_id, step_name):
            d = tmp_path / "products" / book_id / step_name
            d.mkdir(parents=True, exist_ok=True)
            return d

    ctx = SimpleNamespace(book=SimpleNamespace(id="01"), store=_FakeStore(), log=lambda *_: None)
    pm._ensure_pins(ctx, "page_pins.jsonl")
    cache_file = pm._cache_path(ctx)
    before = cache_file.read_text(encoding="utf-8")

    base = pm.layout_for(ctx, "pins", "page_pins.jsonl")
    assert "half_b" not in base[(1, 1)]

    det = pm.layout_for(ctx, "pins", "page_pins.jsonl", include_detail=True)
    assert det[(1, 1)]["half_b"] == [4]
    assert det[(2, 1)]["half_a"] == [5]
    assert det[(3, 1)]["half_b"] == [1, 2]

    # Base memo & cache file remain completely untouched
    base_again = pm.layout_for(ctx, "pins", "page_pins.jsonl")
    assert "half_b" not in base_again[(1, 1)]
    assert cache_file.read_text(encoding="utf-8") == before


def test_layout_for_detail_skips_overridden_row(dzg_pins_corpus, tmp_path):
    class _FakeStore:
        def step_dir(self, book_id, step_name):
            d = tmp_path / "products" / book_id / step_name
            d.mkdir(parents=True, exist_ok=True)
            return d

    ctx = SimpleNamespace(book=SimpleNamespace(id="01"), store=_FakeStore(), log=lambda *_: None)
    d = pm._ensure_pins(ctx, "page_pins.jsonl")
    # Tamper slots of (1, 1) as if overridden by a human
    for r in d["layout"]:
        if r["page"] == 1 and r["col"] == 1:
            r["slots"] = [1, 2, 3, 4, 5]
    pm._cache_path(ctx).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    pm._LAYOUT_DETAIL_MEMO.clear()

    det = pm.layout_for(ctx, "pins", "page_pins.jsonl", include_detail=True)
    assert "half_b" not in det[(1, 1)]
    assert det[(2, 1)]["half_a"] == [5]


# ── 3. _shift_lay and _reraise ───────────────────────────────────────────────


def test_shift_lay_and_reraise_update_detail_fields():
    lay_plain = {"slots": [1, 2, 3], "notes": [2], "half": [3], "raised": 0}
    assert rs._shift_lay(lay_plain, 1) == {"slots": [2, 3, 4], "notes": [3], "half": [4], "raised": 0}

    lay = {
        "slots": [-1, 1, 2, 3, 4],
        "notes": [2, 3],
        "half": [-1, 4],
        "raised": 1,
        "half_a": [-1],
        "half_b": [4],
        "runs_spec": [
            {"t": "text", "start": -1, "end": 1, "n": 2},
            {"t": "note", "start": 2, "end": 4, "n_a": 2, "n_b": 3, "a_slots": [2, 3], "b_slots": [2, 3, 4], "dense": False},
        ],
    }
    shifted = rs._shift_lay(lay, 1)
    assert shifted["half_a"] == []            # raised slot <= 0 dropped
    assert shifted["half_b"] == [5]
    assert shifted["runs_spec"] == [
        {"t": "note", "start": 3, "end": 5, "n_a": 2, "n_b": 3, "a_slots": [3, 4], "b_slots": [3, 4, 5], "dense": False},
    ]

    # _reraise: 1 -> 0
    down = rs._reraise(lay, 0)
    assert down["raised"] == 0
    assert down["slots"] == [1, 2, 3, 4, 5]
    assert down["half_a"] == [1]
    assert down["half_b"] == [5]
    assert down["runs_spec"][0] == {"t": "text", "start": 1, "end": 2, "n": 2}
    assert down["runs_spec"][1] == {
        "t": "note", "start": 3, "end": 5, "n_a": 2, "n_b": 3,
        "a_slots": [3, 4], "b_slots": [3, 4, 5], "dense": False,
    }

    # _reraise: 0 -> 1 (inverse)
    up = rs._reraise(down, 1)
    assert up == lay


# ── 4. segment_column: side-aware half_a_notes / half_b_notes ────────────────


def test_segment_column_half_b_note_emits_jiazhu_b():
    """Left-only half-note in `half_b_notes` emits `jiazhu_b`, even when right side has more ink noise."""
    w, period = 120, 100
    n_body = 4
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    # Slot 1: body char; slots 2-3: paired jiazhu; slot 4: left-side char (real) + slightly larger dark block on right
    rects = [
        (top + 10, top + 90, 20, 100),  # slot 1 body
    ]
    for s in (1, 2):  # slots 2 and 3 (0-indexed 1, 2)
        y0, y1 = top + s * period + 12, top + (s + 1) * period - 12
        rects.append((y0, y1, 10, 50))   # b (left)
        rects.append((y0, y1, 70, 110))  # a (right)
    # Slot 4: b has 20x60 = 1200 px ink; a has 26x60 = 1560 px ink (so ink-only heuristic picks a!)
    y0, y1 = top + 3 * period + 20, top + 4 * period - 20
    rects.append((y0, y1, 18, 38))   # b (left)
    rects.append((y0, y1, 72, 98))   # a (right, heavier ink)
    img = _make_col_img(h, w, rects)

    # Without half_b_notes: ink-majority chooses jiazhu_a
    res_plain = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3}, forced_main={1}, half_notes={4},
        jiazhu_rows=True,
    )
    s4_plain = [c for c in res_plain.cells if c.slot == 4]
    assert [c.kind for c in s4_plain] == ["jiazhu_a"]

    # With half_b_notes={4}: prefers reference side b -> emits jiazhu_b
    res_ref = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3}, forced_main={1}, half_notes={4},
        half_b_notes={4}, jiazhu_rows=True,
    )
    s4_ref = [c for c in res_ref.cells if c.slot == 4]
    assert [c.kind for c in s4_ref] == ["jiazhu_b"]

    # Even when half_a_left hook is set, half_b_notes still wins and emits jiazhu_b
    res_hook = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3}, forced_main={1}, half_notes={4},
        half_b_notes={4}, half_a_left=lambda patch, cxi, thr: 5,
        jiazhu_rows=True,
    )
    s4_hook = [c for c in res_hook.cells if c.slot == 4]
    assert [c.kind for c in s4_hook] == ["jiazhu_b"]


def test_segment_column_isolated_left_only_half_b_and_wide_guard():
    """Isolated left-only half-note (no other jiazhu run) still emits `jiazhu_b` even with wide_aspect guard."""
    w, period = 120, 100
    n_body = 2
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    rects = [
        (top + 10, top + 90, 20, 100),      # slot 1 body
        (top + 115, top + 185, 10, 48),     # slot 2 left-only note
    ]
    img = _make_col_img(h, w, rects)

    res = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_main={1}, half_notes={2}, half_b_notes={2},
        jiazhu_pair_wide_aspect=1.4, jiazhu_wide_guard=True,
    )
    s2 = [c for c in res.cells if c.slot == 2]
    assert [c.kind for c in s2] == ["jiazhu_b"]


def test_segment_column_half_b_fallback_when_left_empty():
    """If `half_b_notes` claims b but left half has zero ink, fall back to ink-majority (`jiazhu_a`)."""
    w, period = 120, 100
    n_body = 2
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    rects = [
        (top + 10, top + 90, 20, 100),
        (top + 115, top + 185, 72, 110),  # ink only on right half
    ]
    img = _make_col_img(h, w, rects)

    res = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_main={1}, half_notes={2}, half_b_notes={2},
    )
    s2 = [c for c in res.cells if c.slot == 2]
    assert [c.kind for c in s2] == ["jiazhu_a"]


# ── 5. segment_column: exact (k_a, k_b) dense jiazhu run splitting ───────────


def test_segment_column_dense_note_run_counts_exact():
    """4 right chars + 3 left chars packed into 3 grid slots emit exact 4 jiazhu_a + 3 jiazhu_b."""
    w, period = 120, 100
    n_body = 4
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    run_top, run_bot = top + period, top + 4 * period  # 300 px for 3 grid slots
    rects = [(top + 10, top + 90, 20, 100)]  # slot 1 body char
    rects.extend(_even_rects(run_top, run_bot, 4, 70, 110, fill=0.68))  # right (a): 4 chars
    rects.extend(_even_rects(run_top, run_bot, 3, 10, 50, fill=0.68))   # left (b): 3 chars
    img = _make_col_img(h, w, rects)

    res = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3, 4}, forced_main={1},
        jiazhu_rows=True,
        note_run_counts=[{"start": 2, "end": 4, "n_a": 4, "n_b": 3, "dense": True}],
    )
    a_cells = [c for c in res.cells if c.kind == "jiazhu_a"]
    b_cells = [c for c in res.cells if c.kind == "jiazhu_b"]
    assert len(a_cells) == 4
    assert len(b_cells) == 3
    assert res.row_split_extra == 1


def test_segment_column_single_side_dense_run_no_key_error():
    """Single-side dense run (k_a=3, k_b=0 in 2 grid slots) emits 3 jiazhu_a + 0 jiazhu_b without KeyError."""
    w, period = 120, 100
    n_body = 3
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    run_top, run_bot = top + period, top + 3 * period
    rects = [(top + 10, top + 90, 20, 100)]
    rects.extend(_even_rects(run_top, run_bot, 3, 70, 110, fill=0.68))  # right (a): 3 chars; left empty
    img = _make_col_img(h, w, rects)

    res = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3}, forced_main={1},
        jiazhu_rows=True,
        note_run_counts=[{"start": 2, "end": 3, "n_a": 3, "n_b": 0, "dense": True}],
    )
    a_cells = [c for c in res.cells if c.kind == "jiazhu_a"]
    b_cells = [c for c in res.cells if c.kind == "jiazhu_b"]
    assert len(a_cells) == 3
    assert len(b_cells) == 0


def test_segment_column_dense_run_not_swallowed_by_one_half():
    """Dense run with last slot marked in one_half is still split via fit_note_counts."""
    w, period = 120, 100
    n_body = 4
    h = n_body * period + 20
    top = 10
    bounds = [float(top + i * period) for i in range(n_body + 1)]
    run_top, run_bot = top + period, top + 4 * period
    rects = [(top + 10, top + 90, 20, 100)]
    rects.extend(_even_rects(run_top, run_bot, 4, 70, 110, fill=0.68))
    rects.extend(_even_rects(run_top, run_bot, 3, 10, 50, fill=0.68))
    img = _make_col_img(h, w, rects)

    res = rb.segment_column(
        img, period=period, n_body_slots=n_body, n_raised=0,
        border_top=top, border_bottom=top + n_body * period,
        ref_w=w, content_x=(0, w), grid_bounds=bounds,
        forced_jiazhu={2, 3}, forced_main={1},
        half_notes={4}, half_a_notes={4},
        jiazhu_rows=True,
        note_run_counts=[{"start": 2, "end": 4, "n_a": 4, "n_b": 3, "dense": True}],
    )
    a_cells = [c for c in res.cells if c.kind == "jiazhu_a"]
    b_cells = [c for c in res.cells if c.kind == "jiazhu_b"]
    assert len(a_cells) == 4
    assert len(b_cells) == 3
