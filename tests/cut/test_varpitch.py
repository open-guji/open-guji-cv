"""Unit tests for open_guji_cv.seg.varpitch and row_segment.col_varpitch default-OFF guard."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.seg import varpitch as vp


def _synth_column(
    heights: list[int],
    *,
    width: int = 120,
    top_pad: int = 20,
    bot_pad: int = 20,
    gap: int = 10,
    stroke_w: int = 6,
) -> tuple[np.ndarray, list[float]]:
    """Build a clean synthetic column image with variable character heights.

    Returns (gray_img, true_boundaries) where true_boundaries has len(heights)+1
    and sits in the blank gaps between characters.
    """
    total_h = top_pad + sum(heights) + bot_pad
    img = np.full((total_h, width), 255, dtype=np.uint8)
    y = top_pad
    bounds = [float(y - gap // 2)]
    for i, h in enumerate(heights):
        y_top = y + gap // 2
        y_bot = y + h - gap // 2
        cx0 = int(width * 0.30)
        cx1 = int(width * 0.70)
        # Draw a connected glyph-like block (top bar, bottom bar, vertical spine, cross bar)
        img[y_top:y_top + stroke_w, cx0:cx1] = 20
        img[y_bot - stroke_w:y_bot, cx0:cx1] = 20
        mid_x = width // 2
        img[y_top:y_bot, mid_x - stroke_w // 2:mid_x + stroke_w // 2] = 20
        mid_y = (y_top + y_bot) // 2
        img[mid_y - stroke_w // 2:mid_y + stroke_w // 2, cx0 + 4:cx1 - 4] = 20
        y += h
        bounds.append(float(y - (gap // 2 if i == len(heights) - 1 else 0)))
    bounds[0] = float(top_pad + gap // 2)
    return img, bounds


def _cells_from_bounds(bounds: list[float], *, width: int = 120, kind: str = "char"):
    return [
        SimpleNamespace(
            slot=i + 1,
            kind=kind,
            sub=None,
            raised=False,
            y0=float(bounds[i]),
            y1=float(bounds[i + 1]),
            x0=0.0,
            x1=float(width),
        )
        for i in range(len(bounds) - 1)
    ]


def test_varpitch_recovers_variable_pitch_column():
    # Variable pitch within ±20% around 100px
    heights = [85, 92, 108, 118, 112, 95, 86, 98, 115, 104]
    img, true_bounds = _synth_column(heights, gap=12)
    n = len(heights)
    # Simulate a drifting uniform grid that is ~10% too short and cuts through glyphs
    bad_period = 90.0
    bad_bounds = [true_bounds[0] + i * bad_period for i in range(n + 1)]
    bad_cells = _cells_from_bounds(bad_bounds)

    new_bounds = vp.propose_varpitch_bounds(img, bad_cells, period=100.0)
    assert new_bounds is not None
    assert len(new_bounds) == n + 1
    assert all(b > a for a, b in zip(new_bounds, new_bounds[1:]))

    # Every interior boundary should land in a white gap (zero ink) and stay close to true center
    for k in range(1, n):
        yb = int(round(new_bounds[k]))
        row_ink = (img[yb, 20:100] < 128).mean()
        assert row_ink == 0.0, f"boundary {k} at y={yb} cuts through ink ({row_ink:.2f})"
        assert abs(new_bounds[k] - true_bounds[k]) <= 12.0

    # Adjacent height ratio obeys soft constraint
    new_hs = [b - a for a, b in zip(new_bounds, new_bounds[1:])]
    for h1, h2 in zip(new_hs, new_hs[1:]):
        assert max(h1 / h2, h2 / h1) <= vp.ADJ_MAX_RATIO + 0.05


def test_varpitch_should_replace_guards_clean_columns():
    # Clean column (0 bad, 0 cut_rows): never replace even if uneven improves
    assert vp.should_replace((0, 0, 2, 0), (0, 0, 0, 0)) is False
    assert vp.should_replace((0, 0, 0, 0), (0, 0, 0, 0)) is False

    # Dirty column: replace only if ALL 4 terms <= current and strictly better
    assert vp.should_replace((1, 1, 0, 2), (0, 0, 0, 0)) is True
    assert vp.should_replace((0, 0, 0, 2), (0, 0, 0, 1)) is True

    # Reject if ANY of the 4 terms gets worse (even if total bad drops!)
    assert vp.should_replace((1, 1, 0, 2), (0, 0, 1, 0)) is False  # uneven worse
    assert vp.should_replace((1, 1, 0, 0), (0, 0, 0, 1)) is False  # cut_rows worse
    assert vp.should_replace((0, 0, 0, 2), (1, 1, 0, 0)) is False  # bad worse
    assert vp.should_replace((1, 1, 0, 2), (1, 1, 0, 2)) is False  # tie


def test_varpitch_preserves_clean_uniform_column_via_guard():
    heights = [100] * 10
    img, true_bounds = _synth_column(heights, gap=14)
    clean_cells = _cells_from_bounds(true_bounds)

    from open_guji_cv.steps import row_segment as rs

    occ = {c.slot for c in clean_cells}
    s_clean = (
        rs._split_chars(img, clean_cells, 100.0, rs.INK_THRESHOLD) + rs._mask_misses(clean_cells, occ),
        rs._split_chars(img, clean_cells, 100.0, rs.INK_THRESHOLD),
        rs._uneven(clean_cells, 100.0),
        rs._cut_rows(img, clean_cells, rs.INK_THRESHOLD),
    )
    assert s_clean == (0, 0, 0, 0)
    # Even if a DP proposal existed, guard refuses to touch a clean column
    assert vp.should_replace(s_clean, s_clean) is False


def test_varpitch_skips_ineligible_columns():
    bounds = [i * 100.0 for i in range(11)]
    cells = _cells_from_bounds(bounds)

    # Too short
    assert vp.is_eligible_column(cells[:4]) is False
    # Jiazhu / sub
    jz = list(cells)
    jz[3] = SimpleNamespace(**{**jz[3].__dict__, "kind": "jiazhu_a", "sub": "a"})
    assert vp.is_eligible_column(jz) is False
    # Raised
    rz = list(cells)
    rz[0] = SimpleNamespace(**{**rz[0].__dict__, "raised": True})
    assert vp.is_eligible_column(rz) is False
    # Internal blank
    ib = list(cells)
    ib[4] = SimpleNamespace(**{**ib[4].__dict__, "kind": "blank"})
    assert vp.is_eligible_column(ib) is False
    # Roster / manual flags
    assert vp.is_eligible_column(cells, flags=["roster_dense_guess"]) is False
    assert vp.is_eligible_column(cells, flags=["manual_cells"]) is False
    # Edge blank is allowed (regrids contiguous char block)
    eb = list(cells)
    eb[0] = SimpleNamespace(**{**eb[0].__dict__, "kind": "blank"})
    assert vp.is_eligible_column(eb) is True


def test_varpitch_handles_edge_blank_cells():
    heights = [100] * 8
    img, true_bounds = _synth_column(heights, top_pad=120, gap=14)
    # Prepend one blank slot occupying [20, 127]
    full_true = [20.0] + true_bounds
    # Shift interior char boundaries by +35px so they cut glyphs
    bad_bounds = [20.0, true_bounds[0]] + [b + 35.0 if i < 7 else b for i, b in enumerate(true_bounds[1:])]
    cells = _cells_from_bounds(bad_bounds)
    cells[0] = SimpleNamespace(**{**cells[0].__dict__, "kind": "blank"})

    new_bounds = vp.propose_varpitch_bounds(img, cells, period=100.0)
    assert new_bounds is not None
    assert len(new_bounds) == len(cells) + 1
    assert new_bounds[0] == pytest.approx(20.0)
    for k in range(2, len(new_bounds) - 1):
        yb = int(round(new_bounds[k]))
        assert (img[yb, 20:100] < 128).mean() == 0.0


def test_col_varpitch_default_off_zero_dump_change():
    from open_guji_cv.steps.row_segment import RowSegmentParams

    p_off = RowSegmentParams()
    assert p_off.col_varpitch is False
    d_off = p_off.model_dump()
    assert "col_varpitch" not in d_off
    assert "varpitch_rev" not in d_off

    p_on = RowSegmentParams(col_varpitch=True)
    d_on = p_on.model_dump()
    assert d_on["col_varpitch"] is True
    assert d_on["varpitch_rev"] == vp.VARPITCH_REV


def test_detached_tail_glyph_stops_at_frame_band():
    # Detached glyph below a 10px white gap should be found
    prof = np.zeros(300, dtype=np.float64)
    prof[10:90] = 0.25
    prof[110:190] = 0.25  # height 80 (~0.8 * hm)
    assert vp._find_detached_tail_glyph(prof, 95, 100.0) == 189

    # Solid frame band between gap and ink must block extension
    prof_band = prof.copy()
    prof_band[100:106] = 0.85
    assert vp._find_detached_tail_glyph(prof_band, 95, 100.0) is None

