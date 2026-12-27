#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Right-origin-safe OLD vs NEW vs OVERLAY diff renderer for PageCells columns.

Canonical ``bbox_page`` / ``quad_page`` coordinates in open-guji-cv use
``raw_page_px@top-right`` (see ``open_guji_cv/core/anchor.py``): origin at the
top-right corner, x increasing leftward, y increasing downward. PIL / OpenCV
images use top-left origin, so every ``bbox_page`` MUST be mirrored via::

    x0_tl = (page_w - 1) - x1_tr
    x1_tl = (page_w - 1) - x0_tr

Drawing ``bbox_page`` directly on a PIL image silently mirrors the crop/boxes
across the page centerline (the Round 2-A 全唐文 & Round 2-B 史記 false alarms).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Sequence

from PIL import Image, ImageDraw, ImageFont

OLD_COLOR = (220, 40, 40)
NEW_COLOR = (30, 175, 65)
HEADER_BG = (24, 28, 36)
HEADER_FG = (240, 244, 248)
SUBHEADER_BG = (42, 48, 60)
SUBHEADER_FG = (225, 232, 240)
PANEL_GAP_BG = (210, 214, 220)


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def tr_box_to_tl(
    bbox_tr: Sequence[float],
    page_w: int,
) -> tuple[float, float, float, float]:
    """Convert canonical ``raw_page_px@top-right`` bbox to PIL ``top-left`` bbox.

    Implements the exact pixel-center involution from
    ``open_guji_cv/core/anchor.py``:
      ``x0_tl = page_w - 1 - x1_tr``
      ``x1_tl = page_w - 1 - x0_tr``

    Raises ``ValueError`` for non-positive ``page_w``, malformed/non-finite
    coordinates, negative coordinates, inverted boxes, or ``x1_tr > page_w - 1``
    (which would produce negative ``x0_tl``).
    """
    if isinstance(page_w, bool) or not isinstance(page_w, int) or page_w <= 0:
        raise ValueError(f"page_w must be a positive int, got {page_w!r}")
    if not isinstance(bbox_tr, (list, tuple)) or len(bbox_tr) != 4:
        raise ValueError(f"bbox_tr must have 4 coordinates, got {bbox_tr!r}")
    try:
        x0_tr, y0_tr, x1_tr, y1_tr = (float(v) for v in bbox_tr)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"bbox_tr coordinates must be numeric, got {bbox_tr!r}") from exc

    if not all(math.isfinite(v) for v in (x0_tr, y0_tr, x1_tr, y1_tr)):
        raise ValueError(f"bbox_tr coordinates must be finite, got {bbox_tr!r}")
    if x0_tr < 0.0 or y0_tr < 0.0 or x1_tr < 0.0 or y1_tr < 0.0:
        raise ValueError(f"bbox_tr coordinates must be non-negative, got {bbox_tr!r}")
    if x0_tr > x1_tr or y0_tr > y1_tr:
        raise ValueError(f"bbox_tr is inverted (expected x0<=x1, y0<=y1): {bbox_tr!r}")
    max_x = float(page_w - 1)
    if x1_tr > max_x:
        raise ValueError(
            f"bbox_tr x1={x1_tr} exceeds page_w-1={max_x} (would yield negative x0_tl)"
        )

    x0_tl = max_x - x1_tr
    x1_tl = max_x - x0_tr
    assert x0_tl <= x1_tl, f"Expected x0_tl <= x1_tl, got {x0_tl} > {x1_tl}"
    return (x0_tl, y0_tr, x1_tl, y1_tr)


def _quad_to_bbox(quad: Any) -> list[float] | None:
    if not isinstance(quad, (list, tuple)) or not quad:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for pt in quad:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            try:
                x, y = float(pt[0]), float(pt[1])
            except (TypeError, ValueError):
                return None
            if not (math.isfinite(x) and math.isfinite(y)):
                return None
            xs.append(x)
            ys.append(y)
    if not xs or not ys:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def _convert_boxes_tr_to_tl(
    boxes_tr: Sequence[Sequence[float]],
    page_w: int,
    page_h: int,
) -> tuple[list[tuple[float, float, float, float]], int]:
    """Convert and bound-clip boxes; invalid/negative/off-page boxes are skipped."""
    converted: list[tuple[float, float, float, float]] = []
    skipped = 0
    max_y = float(page_h - 1)
    for box in boxes_tr:
        try:
            x0, y0, x1, y1 = tr_box_to_tl(box, page_w)
        except ValueError:
            skipped += 1
            continue
        if y0 > max_y:
            skipped += 1
            continue
        y1_c = min(y1, max_y)
        if x1 <= x0 or y1_c <= y0:
            skipped += 1
            continue
        converted.append((x0, y0, x1, y1_c))
    return converted, skipped


def _format_metric(val: float | None) -> str:
    if val is None or not math.isfinite(float(val)):
        return "na"
    return f"{float(val):.2f}"


def _draw_boxes(
    base_rgb: Image.Image,
    boxes: Sequence[tuple[float, float, float, float]],
    crop_x0: int,
    crop_y0: int,
    color: tuple[int, int, int],
    *,
    width: int,
    fill_alpha: int = 0,
) -> Image.Image:
    if fill_alpha > 0:
        overlay = Image.new("RGBA", base_rgb.size, (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        fill_rgba = (color[0], color[1], color[2], fill_alpha)
        outline_rgba = (color[0], color[1], color[2], 235)
        for x0, y0, x1, y1 in boxes:
            odraw.rectangle(
                [x0 - crop_x0, y0 - crop_y0, x1 - crop_x0, y1 - crop_y0],
                outline=outline_rgba,
                fill=fill_rgba,
                width=width,
            )
        return Image.alpha_composite(base_rgb.convert("RGBA"), overlay).convert("RGB")

    out = base_rgb.copy()
    draw = ImageDraw.Draw(out)
    for x0, y0, x1, y1 in boxes:
        draw.rectangle(
            [x0 - crop_x0, y0 - crop_y0, x1 - crop_x0, y1 - crop_y0],
            outline=color,
            width=width,
        )
    return out


def render_diff_sheet(
    page_image: Image.Image | str | Path,
    old_boxes_tr: Sequence[Sequence[float]],
    new_boxes_tr: Sequence[Sequence[float]],
    *,
    label: str,
    d_page: float | None = None,
    d_col: float | None = None,
    pad_x: int = 80,
    pad_y: int = 60,
    header_h: int = 44,
    subheader_h: int = 26,
    panel_gap: int = 12,
    box_width: int = 3,
    max_panel_height: int | None = 1400,
) -> Image.Image:
    """Render a 3-panel OLD (red) | NEW (green) | OVERLAY diff sheet.

    All input boxes MUST be in canonical ``raw_page_px@top-right`` space; they
    are converted to PIL ``top-left`` via ``tr_box_to_tl(box, page_w)``.
    Invalid or negative boxes are skipped safely and reflected in the header.
    """
    if isinstance(page_image, (str, Path)):
        with Image.open(page_image) as im:
            rgb = im.convert("RGB")
    elif isinstance(page_image, Image.Image):
        rgb = page_image.convert("RGB")
    else:
        raise TypeError(f"Unsupported page_image type: {type(page_image)!r}")

    page_w, page_h = rgb.size
    if page_w <= 0 or page_h <= 0:
        raise ValueError(f"Invalid page image dimensions: {page_w}x{page_h}")

    old_tl, old_skip = _convert_boxes_tr_to_tl(old_boxes_tr, page_w, page_h)
    new_tl, new_skip = _convert_boxes_tr_to_tl(new_boxes_tr, page_w, page_h)
    n_skipped = old_skip + new_skip

    all_tl = old_tl + new_tl
    if all_tl:
        crop_x0 = max(0, int(math.floor(min(b[0] for b in all_tl))) - max(0, pad_x))
        crop_y0 = max(0, int(math.floor(min(b[1] for b in all_tl))) - max(0, pad_y))
        crop_x1 = min(page_w, int(math.ceil(max(b[2] for b in all_tl))) + max(0, pad_x))
        crop_y1 = min(page_h, int(math.ceil(max(b[3] for b in all_tl))) + max(0, pad_y))
    else:
        crop_x0, crop_y0, crop_x1, crop_y1 = 0, 0, page_w, page_h

    if crop_x1 <= crop_x0 or crop_y1 <= crop_y0:
        crop_x0, crop_y0, crop_x1, crop_y1 = 0, 0, page_w, page_h

    crop = rgb.crop((crop_x0, crop_y0, crop_x1, crop_y1))
    lw = max(1, int(box_width))

    panel_old = _draw_boxes(crop, old_tl, crop_x0, crop_y0, OLD_COLOR, width=lw, fill_alpha=24)
    panel_new = _draw_boxes(crop, new_tl, crop_x0, crop_y0, NEW_COLOR, width=lw, fill_alpha=24)
    panel_ovl = _draw_boxes(crop, old_tl, crop_x0, crop_y0, OLD_COLOR, width=lw, fill_alpha=22)
    panel_ovl = _draw_boxes(panel_ovl, new_tl, crop_x0, crop_y0, NEW_COLOR, width=max(1, lw - 1), fill_alpha=22)

    panels = [
        ("OLD (red)", panel_old),
        ("NEW (green)", panel_new),
        ("OVERLAY (red=old green=new)", panel_ovl),
    ]

    if max_panel_height is not None and max_panel_height > 0 and crop.height > max_panel_height:
        scale = max_panel_height / float(crop.height)
        new_w = max(1, int(round(crop.width * scale)))
        new_h = max(1, int(round(crop.height * scale)))
        panels = [(title, p.resize((new_w, new_h), Image.Resampling.LANCZOS)) for title, p in panels]

    pw, ph = panels[0][1].size
    total_w = pw * 3 + panel_gap * 2
    total_h = header_h + subheader_h + ph

    canvas = Image.new("RGB", (total_w, total_h), PANEL_GAP_BG)
    draw = ImageDraw.Draw(canvas)

    # Top header banner
    draw.rectangle([0, 0, total_w, header_h], fill=HEADER_BG)
    header_parts = [
        label,
        f"n={len(old_boxes_tr)}->{len(new_boxes_tr)}",
        f"dP={_format_metric(d_page)}/dC={_format_metric(d_col)}",
        "origin=top-right->top-left",
    ]
    if n_skipped > 0:
        header_parts.append(f"skip={n_skipped}")
    header_text = "  |  ".join(header_parts)
    header_font = _load_font(16)
    draw.text((10, max(4, (header_h - 18) // 2)), header_text, fill=HEADER_FG, font=header_font)

    sub_font = _load_font(13)
    for idx, (title, panel) in enumerate(panels):
        px = idx * (pw + panel_gap)
        draw.rectangle([px, header_h, px + pw, header_h + subheader_h], fill=SUBHEADER_BG)
        draw.text((px + 8, header_h + max(2, (subheader_h - 14) // 2)), title, fill=SUBHEADER_FG, font=sub_font)
        canvas.paste(panel, (px, header_h + subheader_h))

    return canvas


def extract_column_page_boxes_tr(
    page_json_path: str | Path,
    col: int,
    step: str = "auto",
) -> list[list[float]]:
    """Extract canonical ``bbox_page`` (or ``quad_page`` bbox) list for a column."""
    data = json.loads(Path(page_json_path).read_text(encoding="utf-8"))
    if step == "cell_shrink" or ("char_index" in data and step == "auto"):
        inner = data.get("char_index") or {}
        items_key = "chars"
    elif step == "row_segment" or ("cells" in data and step == "auto"):
        inner = data.get("cells") or {}
        items_key = "cells"
    elif "columns" in data:
        inner = data
        cols_sample = inner.get("columns") or []
        items_key = "chars" if (cols_sample and "chars" in cols_sample[0]) else "cells"
    else:
        raise ValueError(f"Unrecognized PageCells schema in {Path(page_json_path).name}")

    boxes: list[list[float]] = []
    for col_obj in inner.get("columns") or []:
        if int(col_obj["col"]) != int(col):
            continue
        for item in col_obj.get(items_key) or []:
            bp = item.get("bbox_page")
            if isinstance(bp, (list, tuple)) and len(bp) >= 4:
                try:
                    boxes.append([float(bp[0]), float(bp[1]), float(bp[2]), float(bp[3])])
                except (TypeError, ValueError):
                    continue
            else:
                qb = _quad_to_bbox(item.get("quad_page"))
                if qb is not None:
                    boxes.append(qb)
        break
    return boxes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="render_seg_diff.py",
        description="Render a right-origin-safe OLD vs NEW vs OVERLAY diff sheet for one column.",
    )
    parser.add_argument("--old-json", required=True, help="Baseline PageCells JSON path.")
    parser.add_argument("--new-json", required=True, help="New CV PageCells JSON path.")
    parser.add_argument("--page-image", required=True, help="Original page grayscale/RGB image path.")
    parser.add_argument("--col", type=int, required=True, help="Column index (1-based from right).")
    parser.add_argument("--out", required=True, help="Output PNG/JPEG path.")
    parser.add_argument("--vol", default="?", help="Volume id for header label.")
    parser.add_argument("--page", default="?", help="Page number/id for header label.")
    parser.add_argument("--step", default="auto", choices=("auto", "cell_shrink", "row_segment"))
    parser.add_argument("--d-page", type=float, default=None, help="Optional max_edge_page metric.")
    parser.add_argument("--d-col", type=float, default=None, help="Optional max_edge_col metric.")
    parser.add_argument("--max-panel-height", type=int, default=1400, help="Optional max height per panel.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    old_boxes = extract_column_page_boxes_tr(args.old_json, args.col, step=args.step)
    new_boxes = extract_column_page_boxes_tr(args.new_json, args.col, step=args.step)
    label = f"{args.vol}:{args.page}:c{args.col}"
    sheet = render_diff_sheet(
        args.page_image,
        old_boxes,
        new_boxes,
        label=label,
        d_page=args.d_page,
        d_col=args.d_col,
        max_panel_height=args.max_panel_height,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"Wrote diff sheet {sheet.width}x{sheet.height} -> {out_path.name} ({label})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
