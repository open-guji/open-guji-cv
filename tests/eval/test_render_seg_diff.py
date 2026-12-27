# -*- coding: utf-8 -*-
"""Unit tests for scripts/render_seg_diff.py (pure synthetic tmp_path fixtures)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import render_seg_diff as rsd  # noqa: E402
from open_guji_cv.core.anchor import bbox_tr_to_tl  # noqa: E402


def test_tr_box_to_tl_asymmetry_and_anchor_parity():
    page_w = 4296
    # Column 1 (rightmost column on a traditional page): small x in top-right space
    c1_tr = (200.0, 300.0, 320.0, 450.0)
    c1_tl = rsd.tr_box_to_tl(c1_tr, page_w)
    assert c1_tl == (page_w - 1 - 320.0, 300.0, page_w - 1 - 200.0, 450.0)
    assert c1_tl == (3975.0, 300.0, 4095.0, 450.0)
    assert c1_tl[0] <= c1_tl[2]
    assert c1_tl == bbox_tr_to_tl(c1_tr, page_w)

    # Column 9 (leftmost column): large x in top-right space -> small x in PIL top-left
    c9_tr = (3700.0, 300.0, 3820.0, 450.0)
    c9_tl = rsd.tr_box_to_tl(c9_tr, page_w)
    assert c9_tl == (page_w - 1 - 3820.0, 300.0, page_w - 1 - 3700.0, 450.0)
    assert c9_tl == (475.0, 300.0, 595.0, 450.0)
    assert c9_tl[0] <= c9_tl[2]
    assert c9_tl == bbox_tr_to_tl(c9_tr, page_w)

    # c1 and c9 must NOT coincide and c1 sits strictly right of c9 in PIL space
    assert c1_tl[0] > c9_tl[2]


@pytest.mark.parametrize(
    "box,page_w",
    [
        ((0.0, 0.0, 4295.0, 100.0), 4296),
        ((123.5, 45.0, 289.25, 300.5), 4296),
        ((3000.0, 10.0, 3000.0, 50.0), 4296),
        ((10.0, 20.0, 30.0, 40.0), 100),
    ],
)
def test_tr_box_to_tl_round_trip_inverse(box, page_w):
    once = rsd.tr_box_to_tl(box, page_w)
    assert once[0] <= once[2]
    twice = rsd.tr_box_to_tl(once, page_w)
    assert twice == pytest.approx(box)


@pytest.mark.parametrize(
    "box,page_w",
    [
        ((-1.0, 10.0, 50.0, 60.0), 4296),  # negative x0
        ((10.0, -2.0, 50.0, 60.0), 4296),  # negative y0
        ((10.0, 10.0, 4296.0, 60.0), 4296),  # x1 >= page_w -> negative x0_tl
        ((200.0, 10.0, 100.0, 60.0), 4296),  # inverted x
        ((100.0, 80.0, 200.0, 60.0), 4296),  # inverted y
        ((math.nan, 10.0, 20.0, 30.0), 4296),  # NaN
        ((10.0, 10.0, math.inf, 30.0), 4296),  # inf
        ((10.0, 10.0, 20.0), 4296),  # wrong length
        ((10.0, 10.0, 20.0, 30.0), 0),  # non-positive page_w
        ((10.0, 10.0, 20.0, 30.0), -100),  # negative page_w
        ((10.0, 10.0, 20.0, 30.0), True),  # bool page_w
    ],
)
def test_tr_box_to_tl_rejects_invalid_inputs(box, page_w):
    with pytest.raises(ValueError):
        rsd.tr_box_to_tl(box, page_w)


def test_render_diff_sheet_smoke_and_right_origin_placement(tmp_path: Path):
    # Synthetic grayscale page (400x300) with a bright white background
    img_path = tmp_path / "page.png"
    gray = Image.new("L", (400, 300), color=245)
    gray.save(img_path)

    # Box near right edge in top-right space: x_tr in [20, 60] => x_tl in [339, 379]
    old_boxes = [[20, 50, 60, 150]]
    new_boxes = [[24, 52, 64, 152], [-5, 10, 20, 40]]  # includes 1 invalid negative box

    sheet = rsd.render_diff_sheet(
        img_path,
        old_boxes,
        new_boxes,
        label="01:0003:c1",
        d_page=4.0,
        d_col=12.0,
        pad_x=20,
        pad_y=20,
        header_h=44,
        subheader_h=26,
        panel_gap=10,
        box_width=3,
        max_panel_height=None,
    )
    assert isinstance(sheet, Image.Image)
    assert sheet.mode == "RGB"
    # Crop spans x_tl=[335-20..379+20]=[315..399] (w=84), y=[50-20..152+20]=[30..172] (h=142)
    assert sheet.width == 84 * 3 + 10 * 2
    assert sheet.height == 44 + 26 + 142

    # In OLD panel, red border must be drawn around x_tl=339..379 (crop offset x=24..64)
    old_px = sheet.getpixel((24, 44 + 26 + 50))
    assert old_px[0] > 180 and old_px[1] < 100 and old_px[2] < 100

    # Verify CLI end-to-end with synthetic cell_shrink JSON files
    old_json = tmp_path / "old.json"
    new_json = tmp_path / "new.json"
    old_json.write_text(
        json.dumps({"char_index": {"page": 3, "columns": [{"col": 1, "chars": [{"bbox_page": [20, 50, 60, 150]}]}]}}),
        encoding="utf-8",
    )
    new_json.write_text(
        json.dumps({"char_index": {"page": 3, "columns": [{"col": 1, "chars": [{"bbox_page": [24, 52, 64, 152]}]}]}}),
        encoding="utf-8",
    )
    out_png = tmp_path / "diff_out.png"
    rc = rsd.main(
        [
            "--old-json",
            str(old_json),
            "--new-json",
            str(new_json),
            "--page-image",
            str(img_path),
            "--vol",
            "01",
            "--page",
            "3",
            "--col",
            "1",
            "--d-page",
            "4.0",
            "--d-col",
            "12.0",
            "--out",
            str(out_png),
        ]
    )
    assert rc == 0
    assert out_png.is_file() and out_png.stat().st_size > 0
    with Image.open(out_png) as saved:
        # Default pad_x=80, pad_y=60 -> crop x=[255..400] (145), y=[0..212] (212), gap=12
        assert saved.size == (145 * 3 + 12 * 2, 44 + 26 + 212)
        assert saved.mode == "RGB"
