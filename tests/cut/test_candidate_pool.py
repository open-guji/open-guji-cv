# -*- coding: utf-8 -*-
"""Phase 2 tests: declarative `seg_profile` and `CandidatePool` multi-candidate `a1..aK`."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.core.seg_profile import (
    DEFAULT_MAX_ALTS,
    MODEL_CAPABILITIES,
    SEG_PROFILE_NAMES,
    SEG_PROFILES,
    SegProfile,
    model_capabilities,
    resolve_seg_profile,
)
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.seg.candidate_pool import (
    DEFAULT_ORIGIN_PRIORITY,
    CandidatePool,
    next_stroke_alt_id,
)
from open_guji_cv.steps import row_segment as rs


def _cell(slot: int, y0: float, y1: float, kind: str = "char", sub: str | None = None) -> CellRec:
    return CellRec(
        slot=slot,
        pos=slot,
        y0=y0,
        y1=y1,
        x0=0.0,
        x1=80.0,
        kind=kind,
        sub=sub,
        order=slot,
        ink_ratio=0.25,
    )


def _col(col: int, shift: float = 0.0, *, origin: str | None = None, flags: list[str] | None = None,
         alt_id: str | None = None) -> ColumnCells:
    cells = [
        _cell(1, 0.0 + shift, 90.0 + shift),
        _cell(2, 90.0 + shift, 180.0 + shift),
        _cell(3, 180.0 + shift, 270.0 + shift),
    ]
    return ColumnCells(
        col=col,
        ok=True,
        n_body_slots=3,
        n_raised=0,
        period=90.0,
        ref_w=80.0,
        content_x=(0.0, 80.0),
        border_top=0.0,
        border_bottom=300.0,
        top_slack=0.0,
        boundaries=[0.0 + shift, 90.0 + shift, 180.0 + shift, 270.0 + shift],
        cells=cells,
        flags=list(flags or ()),
        origin=origin,
        alt_id=alt_id,
    )


# ── 1. Declarative seg_profile & resolve_seg_profile ─────────────────────────


def test_seg_profile_four_archetypes_and_capabilities():
    assert set(SEG_PROFILE_NAMES) == {
        "wenyuange_ms",
        "irregular_keben",
        "regular_keben",
        "no_ref_book",
    }
    assert set(SEG_PROFILES) == set(SEG_PROFILE_NAMES)
    for name in SEG_PROFILE_NAMES:
        prof = SEG_PROFILES[name]
        assert isinstance(prof, SegProfile)
        assert prof.name == name
        assert prof.primary
        assert prof.checkers
        assert prof.providers
        assert prof.max_alts == 3 == DEFAULT_MAX_ALTS

    assert SEG_PROFILES["wenyuange_ms"].pass2_refiner == "stroke_moves"
    assert SEG_PROFILES["irregular_keben"].pass2_refiner == "stroke_moves"
    assert SEG_PROFILES["regular_keben"].pass2_refiner is None
    assert SEG_PROFILES["no_ref_book"].pass2_refiner is None
    assert "dzg_runs" in SEG_PROFILES["wenyuange_ms"].providers
    assert "dzg_runs" in SEG_PROFILES["irregular_keben"].providers
    assert "align_ref" not in SEG_PROFILES["no_ref_book"].checkers

    assert model_capabilities is MODEL_CAPABILITIES
    for key in ("model", "dzg_runs", "noprior", "nojz", "stroke_moves"):
        assert key in MODEL_CAPABILITIES
        assert "priority" in MODEL_CAPABILITIES[key]


def test_resolve_seg_profile_variants():
    # Direct archetype name / instance
    for name in SEG_PROFILE_NAMES:
        assert resolve_seg_profile(name) is SEG_PROFILES[name]
        assert resolve_seg_profile(SEG_PROFILES[name]) is SEG_PROFILES[name]

    # Explicit field on dict / object
    assert resolve_seg_profile({"seg_profile": "irregular_keben"}).name == "irregular_keben"
    with pytest.raises(ValueError):
        resolve_seg_profile({"seg_profile": "unknown_archetype"})

    # no_ref_book
    assert resolve_seg_profile({"reference_profile": "none"}).name == "no_ref_book"
    assert resolve_seg_profile({"reference_profile": {"default": "none"}}).name == "no_ref_book"
    assert resolve_seg_profile(
        SimpleNamespace(reference_profile=SimpleNamespace(declared=True, default="none"))
    ).name == "no_ref_book"
    assert resolve_seg_profile(["no_ref_group"]).name == "no_ref_book"

    # wenyuange_ms
    assert resolve_seg_profile({"seg_impl": "shiji_wyg"}).name == "wenyuange_ms"
    assert resolve_seg_profile(["wenyuange"]).name == "wenyuange_ms"
    assert resolve_seg_profile({"edition": "manuscript"}).name == "wenyuange_ms"

    # irregular_keben
    assert resolve_seg_profile({"layout": "free"}).name == "irregular_keben"
    assert resolve_seg_profile({"layout": "plain"}).name == "irregular_keben"
    assert resolve_seg_profile({"seg_set": "zengguang_youxue"}).name == "irregular_keben"
    assert resolve_seg_profile(["maijing_group"]).name == "irregular_keben"

    # regular_keben default fallback
    assert resolve_seg_profile({"layout": "grid", "seg_set": "siku_zongmu"}).name == "regular_keben"
    assert resolve_seg_profile({}).name == "regular_keben"


def test_no_new_switches_added_to_row_segment_params():
    d = rs.RowSegmentParams().model_dump()
    assert "seg_profile" not in d
    assert "max_alts" not in d
    assert "candidate_pool" not in d
    assert "alt_cells_first" not in d
    assert "use_dzg_runs_spec" not in d
    assert rs.RowSegmentParams().alt_cells_first is True
    assert rs.RowSegmentParams().use_dzg_runs_spec is False
    assert rs.RowSegmentParams().alt_cut is False
    assert rs.RowSegmentParams().alt_nojz is False


# ── 2. Single-candidate backward compatibility ───────────────────────────────


def test_single_candidate_keeps_alt_id_none_and_byte_identical_json():
    main = _col(1, shift=0.0)
    cand_same = _col(1, shift=0.0)
    cand_diff = _col(1, shift=10.0, flags=[rs.ALT_CELLS_FLAG])

    pool = CandidatePool(
        main.cells,
        same_ink=rs._alt_same_ink_cells,
        max_k=3,
        swap_flag=rs.ALT_CELLS_SWAP_FLAG,
    )
    assert pool.add(cand_same, origin="noprior") is False
    assert pool.add(cand_diff, origin="table", is_cells_first=True) is True

    out = pool.finalize()
    assert len(out) == 1
    assert out[0].alt_id is None
    assert out[0].origin is None
    assert rs.ALT_CELLS_SWAP_FLAG not in out[0].flags

    d = out[0].model_dump()
    assert "alt_id" not in d
    assert "origin" not in d
    assert out[0].model_dump_json() == cand_diff.model_dump_json()


# ── 3. Multi-candidate coexistence, dedup, priority, K=3 cap ────────────────


def test_multi_candidate_coexistence_model_noprior_nojz():
    main = _col(3, shift=0.0)
    c_noprior = _col(3, shift=12.0, flags=["alt_cut：…"])
    c_nojz = _col(3, shift=24.0, flags=[rs.ALT_NOJZ_FLAG])
    c_model = _col(3, shift=36.0, origin=rs.ALT_ORIGIN_MODEL, flags=[rs.ALT_CELLS_FLAG])
    c_dup_noprior = _col(3, shift=12.0, flags=["alt_cut：dup"])

    pool = CandidatePool(
        main.cells,
        same_ink=rs._alt_same_ink_cells,
        max_k=3,
        swap_flag=rs.ALT_CELLS_SWAP_FLAG,
    )
    assert pool.add(c_noprior, origin="noprior") is True
    assert pool.add(c_dup_noprior, origin="noprior") is False
    assert pool.add(c_nojz, origin="nojz") is True
    assert pool.add(c_model, origin=rs.ALT_ORIGIN_MODEL, is_cells_first=True) is True

    out = pool.finalize()
    assert len(out) == 3
    assert [c.alt_id for c in out] == ["a1", "a2", "a3"]
    assert out[0].origin == rs.ALT_ORIGIN_MODEL
    assert rs.ALT_CELLS_SWAP_FLAG in out[0].flags
    assert rs.ALT_CELLS_FLAG in out[0].flags
    assert out[1].cells == c_noprior.cells
    assert out[2].cells == c_nojz.cells


def test_multi_candidate_dzg_runs_priority_and_cap_k3():
    main = _col(4, shift=0.0)
    c_noprior = _col(4, shift=10.0)
    c_nojz = _col(4, shift=20.0)
    c_dzg = _col(4, shift=30.0)
    c_model = _col(4, shift=40.0, origin=rs.ALT_ORIGIN_MODEL, flags=[rs.ALT_CELLS_FLAG])

    pool = CandidatePool(
        main.cells,
        same_ink=rs._alt_same_ink_cells,
        max_k=3,
        swap_flag=rs.ALT_CELLS_SWAP_FLAG,
    )
    pool.add(c_noprior, origin="noprior")
    pool.add(c_nojz, origin="nojz")
    pool.add(c_dzg, origin=rs.ALT_ORIGIN_DZG_RUNS, set_origin=True)
    pool.add(c_model, origin=rs.ALT_ORIGIN_MODEL, is_cells_first=True)

    out = pool.finalize()
    assert len(out) == 3
    assert [c.alt_id for c in out] == ["a1", "a2", "a3"]
    assert [c.origin for c in out] == [rs.ALT_ORIGIN_MODEL, rs.ALT_ORIGIN_DZG_RUNS, None]
    assert out[2].cells == c_noprior.cells
    assert rs.ALT_CELLS_SWAP_FLAG in out[0].flags
    assert DEFAULT_ORIGIN_PRIORITY["model"] > DEFAULT_ORIGIN_PRIORITY["dzg_runs"] > DEFAULT_ORIGIN_PRIORITY["noprior"] > DEFAULT_ORIGIN_PRIORITY["nojz"]


def test_same_ink_higher_priority_replaces_and_preserves_swap_flag():
    main = _col(2, shift=0.0)
    c_noprior = _col(2, shift=15.0, flags=["alt_cut：…"])
    c_model_same_ink = _col(2, shift=15.0, origin=rs.ALT_ORIGIN_MODEL, flags=[rs.ALT_CELLS_FLAG])

    pool = CandidatePool(
        main.cells,
        same_ink=rs._alt_same_ink_cells,
        max_k=3,
        swap_flag=rs.ALT_CELLS_SWAP_FLAG,
    )
    assert pool.add(c_noprior, origin="noprior") is True
    assert pool.add(c_model_same_ink, origin=rs.ALT_ORIGIN_MODEL, is_cells_first=True) is True

    out = pool.finalize()
    assert len(out) == 1
    assert out[0].alt_id is None
    assert out[0].origin == rs.ALT_ORIGIN_MODEL
    assert rs.ALT_CELLS_SWAP_FLAG in out[0].flags


# ── 4. _stroke_alts appends cleanly without clobbering a1..aK ───────────────


def test_next_stroke_alt_id_numbering():
    assert next_stroke_alt_id([], 1) is None
    assert next_stroke_alt_id([_col(2, alt_id="a1")], 1) is None
    assert next_stroke_alt_id([_col(1, alt_id=None)], 1) == "a2"
    assert next_stroke_alt_id([_col(1, alt_id="a1"), _col(1, alt_id="a2")], 1) == "a3"
    assert next_stroke_alt_id([_col(1, alt_id="a1"), _col(1, alt_id="a2"), _col(1, alt_id="a3")], 1) == "a4"
    # Non-contiguous indices still avoid collision
    assert next_stroke_alt_id([_col(1, alt_id="a1"), _col(1, alt_id="a3")], 1) == "a4"


def test_stroke_alts_appends_a3_without_dropping_a1_a2():
    main = _col(5, shift=0.0)
    a1 = _col(5, shift=10.0, origin=rs.ALT_ORIGIN_MODEL, flags=[rs.ALT_CELLS_FLAG, rs.ALT_CELLS_SWAP_FLAG], alt_id="a1")
    a2 = _col(5, shift=20.0, flags=["alt_cut：…"], alt_id="a2")
    pc = PageCells(page=1, period=90.0, ref_w=80.0, columns=[main], alt_columns=[a1, a2])

    img = np.full((300, 80), 255, dtype=np.uint8)
    table = {
        (1, 5): {
            "lines_h": 300,
            "lines": [{"slot": 1, "sub": None, "was": 90.0, "y": 98.0}],
        }
    }

    class _FakeCtx:
        def image(self, _kind, _key):
            return img

    class _FakeWins:
        page_size = (800, 1000)

        def column(self, _col):
            return None

    class _FakeOv:
        def column(self, _page, _col):
            return SimpleNamespace(blocks_layout=False)

    p = rs.RowSegmentParams()
    got = rs.RowSegmentStep._stroke_alts(_FakeCtx(), p, 1, pc, table, _FakeWins(), _FakeOv())
    assert [a.alt_id for a in got.alt_columns] == ["a1", "a2", "a3"]
    assert got.alt_columns[0] == a1
    assert got.alt_columns[1] == a2
    assert rs.ALT_STROKE_FLAG in got.alt_columns[2].flags
    assert got.alt_columns[2].origin == rs.ALT_ORIGIN_MODEL


def test_stroke_alts_applies_base_alt_id_and_skips_missing_or_mismatch():
    main = _col(5, shift=0.0)
    a1 = _col(5, shift=10.0, origin=rs.ALT_ORIGIN_MODEL, flags=[rs.ALT_CELLS_FLAG, rs.ALT_CELLS_SWAP_FLAG], alt_id="a1")
    a2 = _col(5, shift=20.0, flags=["alt_cut：…"], alt_id="a2")
    pc = PageCells(page=1, period=90.0, ref_w=80.0, columns=[main], alt_columns=[a1, a2])

    img = np.full((300, 80), 255, dtype=np.uint8)

    class _FakeCtx:
        def image(self, _kind, _key):
            return img

    class _FakeWins:
        page_size = (800, 1000)

        def column(self, _col):
            return None

    class _FakeOv:
        def column(self, _page, _col):
            return SimpleNamespace(blocks_layout=False)

    p = rs.RowSegmentParams()

    # 1. base_alt_id="a2": cell[0].y1 on a2 is 110.0 (90 + 20), NOT 90.0 on main!
    tbl_a2 = {
        (1, 5): {
            "base_alt_id": "a2",
            "lines_h": 300,
            "lines": [{"slot": 1, "sub": None, "was": 110.0, "y": 116.0}],
        }
    }
    got = rs.RowSegmentStep._stroke_alts(_FakeCtx(), p, 1, pc, tbl_a2, _FakeWins(), _FakeOv())
    assert [a.alt_id for a in got.alt_columns] == ["a1", "a2", "a3"]
    assert got.alt_columns[0] == a1
    assert got.alt_columns[1] == a2
    assert got.alt_columns[2].cells[0].y0 == 20.0  # inherited from a2, not main (0.0)
    assert got.alt_columns[2].cells[0].y1 == 116.0
    assert got.alt_columns[2].cells[1].y0 == 116.0
    assert rs.ALT_STROKE_FLAG in got.alt_columns[2].flags

    # 2. Missing base_alt_id ("a9"): safely skipped, must NOT fall back to main
    tbl_missing = {
        (1, 5): {
            "base_alt_id": "a9",
            "lines_h": 300,
            "lines": [{"slot": 1, "sub": None, "was": 90.0, "y": 98.0}],
        }
    }
    got_missing = rs.RowSegmentStep._stroke_alts(_FakeCtx(), p, 1, pc, tbl_missing, _FakeWins(), _FakeOv())
    assert got_missing is pc

    # 3. Line position mismatch against explicit base_alt_id ("a1" has y1=100.0, not 90.0): safely skipped
    tbl_mismatch = {
        (1, 5): {
            "base_alt_id": "a1",
            "lines_h": 300,
            "lines": [{"slot": 1, "sub": None, "was": 90.0, "y": 98.0}],
        }
    }
    got_mismatch = rs.RowSegmentStep._stroke_alts(_FakeCtx(), p, 1, pc, tbl_mismatch, _FakeWins(), _FakeOv())
    assert got_mismatch is pc

    # 4. base_alt_id=None (explicit): keeps main-column behavior 100% identical
    tbl_none = {
        (1, 5): {
            "base_alt_id": None,
            "lines_h": 300,
            "lines": [{"slot": 1, "sub": None, "was": 90.0, "y": 98.0}],
        }
    }
    got_none = rs.RowSegmentStep._stroke_alts(_FakeCtx(), p, 1, pc, tbl_none, _FakeWins(), _FakeOv())
    assert [a.alt_id for a in got_none.alt_columns] == ["a1", "a2", "a3"]
    assert got_none.alt_columns[2].cells[0].y0 == 0.0
    assert got_none.alt_columns[2].cells[0].y1 == 98.0
