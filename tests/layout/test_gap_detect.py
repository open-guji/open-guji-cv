"""版式 plain（无框抄本）1b `gap_detect`：合成页上认正文框、页码、列缝（2026-12-15）。"""

import numpy as np
import pytest

from open_guji_cv.core import seg_set as S
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.impl.plain.gap_layout import detect_gaps, layout_to_borders

W, H = 827, 1170
PITCH = 55


def _page(n_cols=10, pageno=True, wobble=0, insert=False, blank=False, seed=0):
    rng = np.random.default_rng(seed)
    g = np.full((H, W), 255, np.uint8)
    right = 740
    if not blank:
        for c in range(n_cols):
            x1 = right - c * PITCH
            for r in range(20):
                y = 120 + r * 42
                dx = int(round(wobble * (y - 600) / 600))
                g[y:y + 34, x1 - 44 + dx + 4:x1 - 4 + dx] = 0 if rng.random() > 0.1 else 255
        if insert:          # 列缝上的旁改小字
            gx = right - 3 * PITCH
            g[400:416, gx - 8:gx + 8] = 0
    if pageno:
        g[1060:1085, 80:100] = 0
    return g


def _xs(lay):
    return [float(np.mean(g)) for g in lay.gaps]


def test_ten_columns_and_page_number():
    lay = detect_gaps(_page())
    assert not lay.blank
    assert lay.col_kinds.count("body") == 10
    assert lay.pageno is not None and lay.pageno[1] > 1000
    xs = _xs(lay)
    assert all(abs((a - b) - PITCH) < 4 for a, b in zip(xs, xs[1:]))


def test_page_number_not_in_body():
    lay = detect_gaps(_page())
    assert lay.body[3] < 1000            # 正文框下沿在页码之上


def test_short_page_trims_empty_slots():
    lay = detect_gaps(_page(n_cols=3))
    assert lay.col_kinds.count("body") == 3


def test_blank_page_only_page_number():
    lay = detect_gaps(_page(blank=True))
    assert lay.blank and lay.pageno is not None
    assert layout_to_borders(lay) is None


def test_slanted_columns_follow_gaps():
    lay = detect_gaps(_page(wobble=6))
    assert lay.col_kinds.count("body") == 10
    res = layout_to_borders(lay)
    assert res.vline_segments == 3 and len(res.verticals) == 11


def test_insert_on_gap_does_not_merge_columns():
    lay = detect_gaps(_page(insert=True))
    assert lay.col_kinds.count("body") == 10


def test_expected_cols_prior():
    lay = detect_gaps(_page(), expected_cols=10)
    assert lay.col_kinds.count("body") == 10


def test_plain_layout_wired():
    assert S.LAYOUT_SEG_SET["plain"] == "chaoben" and S.IMPL_OF["chaoben"] == "plain"
    pl = load_pipeline("guji_default@plain")
    ids = [s.spec.id if hasattr(s, "spec") else s for s in pl.steps]
    assert "gap_detect" in str(ids) and "column_crop" in str(ids) and "border_detect" not in str(ids)


def test_step_chain_to_column_crop(tmp_path):
    """gap_detect → 闸 → column_crop：产物与现代链同格式，2a 直接接上。"""
    from helpers import make_book, make_ctx, run_steps
    ctx = make_ctx(tmp_path, make_book(layout="plain"), raw={1: _page(), 2: _page(blank=True)})
    out = run_steps(ctx, 1, ["gap_detect", "gap_detect_gate", "column_crop"])
    li = out["line_index"]
    assert li.n_body == 10 and len(out["borders"].verticals) == 11
    assert [r.flags for r in li.lines if r.kind == "margin"] == [["page_number"]]
    assert out["border_detect_gate_manifest"].admitted
    out2 = run_steps(ctx, 2, ["gap_detect", "gap_detect_gate"])
    assert out2["line_index"].n_body == 0 and not out2["border_detect_gate_manifest"].admitted
