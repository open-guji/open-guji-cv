#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tri-book large-scale stratified segmentation gold corpus builder & slicer.

Pure-stdlib CLI with three subcommands:
  - compare: diff baseline vs new CV PageCells trees into a compact JSONL
             gold manifest with deterministic tiering and multi-label strata.
  - sample:  deterministically slice one or more manifests by book, tier, and
             strata with balanced round-robin sampling (--seed).
  - stats:   print exact denominators per book, volume, tier, stratum, and
             top review buckets.

Output JSONL records never embed local filesystem paths or credentials.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Sequence

TIER_GOLD_VERIFIED = "gold_verified"
TIER_AUTO_CONSENSUS = "auto_consensus"
TIER_NEEDS_REVIEW = "needs_review"

ALL_TIERS = (TIER_GOLD_VERIFIED, TIER_AUTO_CONSENSUS, TIER_NEEDS_REVIEW)

REVIEW_FLAG_NAMES = frozenset(
    {
        "dzg_mismatch",
        "model_disagree",
        "edge_frame_only",
        "tail_junk_suspect",
    }
)

# Priority order used when balancing round-robin sampling across strata.
STRATUM_PRIORITY = (
    "missing_col",
    "extra_col",
    "struct_diff",
    "pseudo_jiazhu_suspect",
    "roster",
    "jiazhu",
    "seal_region",
    "large_shift",
    "mod_shift",
    "small_shift",
    "short_col",
    "tall_col",
    "edge_col",
    "tiny_jitter",
    "body",
)

PAGE_FILE_RE = re.compile(r"^p(\d+)\.json$")
ABS_PATH_RE = re.compile(r"(?:^|[\s'\"])(?:/[A-Za-z0-9._-]+){2,}|[A-Za-z]:\\")

DEFAULT_TINY_PX = 2.0
DEFAULT_SMALL_PX = 5.0
DEFAULT_MOD_PX = 10.0
DEFAULT_SHORT_MAX = 10
DEFAULT_TALL_MIN = 25
DEFAULT_PSEUDO_JIAZHU_ASPECT = 1.6


# ---------------------------------------------------------------------------
# Helpers: geometry, records, keys, sanitization
# ---------------------------------------------------------------------------

def _make_key(book_id: str, vol: str, page: int, col: int) -> str:
    return f"{book_id}:{vol}:{page}:{col}"


def _norm_vol(vol: str) -> str:
    v = str(vol).strip()
    return v


def _quad_to_bbox(quad: Any) -> list[float] | None:
    if not isinstance(quad, (list, tuple)) or not quad:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for pt in quad:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            xs.append(float(pt[0]))
            ys.append(float(pt[1]))
    if not xs or not ys:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def _valid_bbox(box: Any) -> list[float] | None:
    if not isinstance(box, (list, tuple)) or len(box) < 4:
        return None
    try:
        vals = [float(box[0]), float(box[1]), float(box[2]), float(box[3])]
    except (TypeError, ValueError):
        return None
    return vals


def _bbox_iou(a: Sequence[float], b: Sequence[float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    iw = max(0.0, ix1 - ix0)
    ih = max(0.0, iy1 - iy0)
    inter = iw * ih
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    if union <= 0.0:
        return 1.0 if inter == 0.0 and tuple(a) == tuple(b) else 0.0
    return inter / union


def _boxes_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _round_or_none(val: float | None, digits: int = 3) -> float | None:
    if val is None:
        return None
    return round(float(val), digits)


def _cell_kind_sub(cell: dict[str, Any]) -> tuple[str, str | None]:
    kind = cell.get("step3_kind") or cell.get("kind") or cell.get("cell_type") or "unknown"
    sub = cell.get("sub")
    sub_norm = None if sub in (None, "") else str(sub)
    return str(kind), sub_norm


def _extract_cell(raw: dict[str, Any], schema: str) -> dict[str, Any]:
    kind, sub = _cell_kind_sub(raw)
    flags = [str(f) for f in (raw.get("flags") or []) if f]

    if schema == "char_index":
        bbox_col = _valid_bbox(raw.get("bbox_col"))
        bbox_page = _valid_bbox(raw.get("bbox_page"))
    else:
        bbox_col = _valid_bbox(raw.get("bbox_col"))
        if bbox_col is None and all(k in raw for k in ("x0", "y0", "x1", "y1")):
            bbox_col = _valid_bbox([raw["x0"], raw["y0"], raw["x1"], raw["y1"]])
        bbox_page = _valid_bbox(raw.get("bbox_page"))
        if bbox_page is None:
            bbox_page = _quad_to_bbox(raw.get("quad_page"))

    cell_type = raw.get("cell_type")
    if cell_type is None:
        cell_type = kind

    return {
        "kind": kind,
        "sub": sub,
        "cell_type": str(cell_type),
        "bbox_col": bbox_col,
        "bbox_page": bbox_page,
        "flags": flags,
        "suspect_jiazhu_body": bool(raw.get("suspect_jiazhu_body", False)),
    }


def _load_page_columns(path: Path, step: str) -> tuple[dict[int, list[dict[str, Any]]], str]:
    """Load per-column normalized cell lists from a cell_shrink or row_segment JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if step == "cell_shrink" or ("char_index" in data and step == "auto"):
        inner = data.get("char_index") or {}
        schema = "char_index"
        items_key = "chars"
    elif step == "row_segment" or ("cells" in data and step == "auto"):
        inner = data.get("cells") or {}
        schema = "cells"
        items_key = "cells"
    elif "columns" in data:
        inner = data
        cols_sample = inner.get("columns") or []
        if cols_sample and "chars" in cols_sample[0]:
            schema = "char_index"
            items_key = "chars"
        else:
            schema = "cells"
            items_key = "cells"
    else:
        raise ValueError(f"Unrecognized PageCells schema in {path.name}: keys={sorted(data.keys())}")

    cols: dict[int, list[dict[str, Any]]] = {}
    for col_obj in inner.get("columns") or []:
        col_id = int(col_obj["col"])
        raw_items = col_obj.get(items_key) or []
        cols[col_id] = [_extract_cell(item, schema) for item in raw_items]
    return cols, schema


def _read_manifest_versions(step_dir: Path) -> dict[str, str]:
    """Read latest cv_version per page key from append-only _manifest.jsonl."""
    mf = step_dir / "_manifest.jsonl"
    if not mf.is_file():
        return {}
    latest: dict[str, str] = {}
    with mf.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = rec.get("key")
            ver = rec.get("cv_version")
            if key and ver:
                latest[str(key)] = str(ver)
    return latest


def _dominant_version(versions_by_key: dict[str, str], page_keys: Iterable[str]) -> str:
    counts: Counter[str] = Counter()
    for pk in page_keys:
        ver = versions_by_key.get(pk)
        if ver:
            counts[ver] += 1
    if not counts:
        counts.update(versions_by_key.values())
    if not counts:
        return "unknown"
    return counts.most_common(1)[0][0]


def _discover_volume_dirs(
    root: Path,
    step: str,
    default_vol: str | None = None,
) -> dict[str, tuple[Path, str]]:
    """Map vol -> (step_dir, resolved_step_name) under root.

    Supports three layouts:
      1. <root>/<vol>/<step>/pXXXX.json
      2. <root>/<step>/pXXXX.json
      3. <root>/pXXXX.json
    """
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")

    step_candidates = ("cell_shrink", "row_segment") if step == "auto" else (step,)

    # Layout 3: direct page JSONs inside root
    if any(PAGE_FILE_RE.match(p.name) for p in root.iterdir() if p.is_file()):
        resolved = step if step != "auto" else root.name if root.name in ("cell_shrink", "row_segment") else "auto"
        vol = _norm_vol(default_vol or root.parent.name or "01")
        return {vol: (root, resolved)}

    # Layout 2: <root>/<step>/pXXXX.json
    for cand in step_candidates:
        cand_dir = root / cand
        if cand_dir.is_dir() and any(PAGE_FILE_RE.match(p.name) for p in cand_dir.iterdir() if p.is_file()):
            vol = _norm_vol(default_vol or root.name or "01")
            return {vol: (cand_dir, cand)}

    # Layout 1: <root>/<vol>/<step>/pXXXX.json
    found: dict[str, tuple[Path, str]] = {}
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        for cand in step_candidates:
            cand_dir = child / cand
            if cand_dir.is_dir() and any(PAGE_FILE_RE.match(p.name) for p in cand_dir.iterdir() if p.is_file()):
                found[_norm_vol(child.name)] = (cand_dir, cand)
                break
    return found


def _page_map(step_dir: Path) -> dict[int, Path]:
    pages: dict[int, Path] = {}
    for p in step_dir.iterdir():
        if not p.is_file():
            continue
        m = PAGE_FILE_RE.match(p.name)
        if m:
            pages[int(m.group(1))] = p
    return pages


def _load_seals_for_page(seal_dir: Path | None, page: int) -> list[list[float]]:
    if seal_dir is None or not seal_dir.is_dir():
        return []
    fp = seal_dir / f"p{page:04d}.json"
    if not fp.is_file():
        return []
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    seals_obj = data.get("seals")
    items = seals_obj.get("seals") if isinstance(seals_obj, dict) else seals_obj
    boxes: list[list[float]] = []
    if isinstance(items, list):
        for s in items:
            if not isinstance(s, dict):
                continue
            if s.get("kind") == "stain":
                continue
            box = _valid_bbox(s.get("bbox"))
            if box is not None:
                boxes.append(box)
    return boxes


# ---------------------------------------------------------------------------
# External signals: page kinds, roster pages, dzg audit, model check, pins
# ---------------------------------------------------------------------------

def _parse_int_ranges(spec: str) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_s, b_s = part.split("-", 1)
            a, b = int(a_s.strip()), int(b_s.strip())
            out.update(range(min(a, b), max(a, b) + 1))
        else:
            out.add(int(part))
    return out


def _load_roster_pages(spec: str | None) -> set[tuple[str | None, int]]:
    """Parse roster page spec like '01:1-10,01:12' or '1,2,3' or a JSON file."""
    result: set[tuple[str | None, int]] = set()
    if not spec:
        return result
    p = Path(spec)
    if p.is_file():
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, int):
                    result.add((None, item))
                elif isinstance(item, str) and ":" in item:
                    v, pg = item.split(":", 1)
                    result.add((_norm_vol(v), int(pg)))
                elif isinstance(item, str) and item.isdigit():
                    result.add((None, int(item)))
        elif isinstance(raw, dict):
            for v, pgs in raw.items():
                if isinstance(pgs, list):
                    for pg in pgs:
                        result.add((_norm_vol(v), int(pg)))
        return result

    for token in spec.split(","):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            v, rng = token.split(":", 1)
            for pg in _parse_int_ranges(rng):
                result.add((_norm_vol(v), pg))
        else:
            for pg in _parse_int_ranges(token):
                result.add((None, pg))
    return result


def _load_page_kinds(path: Path | None) -> dict[tuple[str | None, int], str]:
    kinds: dict[tuple[str | None, int], str] = {}
    if path is None:
        return kinds
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return kinds
    if path.suffix.lower() == ".jsonl":
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            kind = obj.get("kind") or obj.get("page_kind")
            if not kind or "page" not in obj:
                continue
            vol = _norm_vol(obj["vol"]) if obj.get("vol") is not None else None
            kinds[(vol, int(obj["page"]))] = str(kind)
    else:
        raw = json.loads(text)
        if isinstance(raw, dict):
            if "roster_pages" in raw and isinstance(raw["roster_pages"], list):
                for item in raw["roster_pages"]:
                    if isinstance(item, str) and ":" in item:
                        v, pg = item.split(":", 1)
                        kinds[(_norm_vol(v), int(pg))] = "roster"
                    else:
                        kinds[(None, int(item))] = "roster"
            for k, v in raw.items():
                if k == "roster_pages" or not isinstance(v, str):
                    continue
                parts = k.split(":")
                if len(parts) == 1 and parts[0].isdigit():
                    kinds[(None, int(parts[0]))] = v
                elif len(parts) == 2 and parts[1].isdigit():
                    kinds[(_norm_vol(parts[0]), int(parts[1]))] = v
                elif len(parts) == 3 and parts[2].isdigit():
                    kinds[(_norm_vol(parts[1]), int(parts[2]))] = v
    return kinds


def _load_external_flags(
    path: Path | None,
    default_flag: str,
    book_id: str,
) -> dict[tuple[str, str, int, int | None], set[str]]:
    """Load JSONL audit signals keyed by (book_id, vol, page, col_or_none)."""
    flags_map: dict[tuple[str, str, int, int | None], set[str]] = defaultdict(set)
    if path is None:
        return flags_map
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("book_id") and str(obj["book_id"]) != book_id:
                continue
            if obj.get("vol") is None or obj.get("page") is None:
                continue
            vol = _norm_vol(obj["vol"])
            page = int(obj["page"])
            col = int(obj["col"]) if obj.get("col") is not None else None

            row_flags: set[str] = set()
            explicit = obj.get("flags")
            if isinstance(explicit, list):
                row_flags.update(str(f) for f in explicit if f)
            single = obj.get("flag")
            if single:
                row_flags.add(str(single))

            # Truthy shorthand booleans / statuses
            if obj.get("mismatch") is True or obj.get("status") == "mismatch":
                row_flags.add("dzg_mismatch")
            if obj.get("disagree") is True or obj.get("status") == "disagree":
                row_flags.add("model_disagree")
            if obj.get("edge_frame_only") is True:
                row_flags.add("edge_frame_only")
            if obj.get("tail_junk_suspect") is True:
                row_flags.add("tail_junk_suspect")

            if not row_flags and obj.get("status") not in ("ok", "pass", "agree", "match", None):
                row_flags.add(default_flag)

            if row_flags:
                flags_map[(book_id, vol, page, col)].update(row_flags)
    return flags_map


def _load_jsonl(paths: Sequence[Path]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                records.append(json.loads(line))
    return records


def _sanitize_record(rec: dict[str, Any]) -> dict[str, Any]:
    """Ensure no absolute local paths slip into serialized manifest records."""
    cleaned: dict[str, Any] = {}
    for k, v in rec.items():
        if k in ("old_dir", "new_dir", "abs_path", "local_path", "source_path", "path"):
            continue
        if isinstance(v, str) and ABS_PATH_RE.search(v):
            continue
        if isinstance(v, dict):
            cleaned[k] = _sanitize_record(v)
        elif isinstance(v, list):
            new_list: list[Any] = []
            for item in v:
                if isinstance(item, str) and ABS_PATH_RE.search(item):
                    continue
                new_list.append(item)
            cleaned[k] = new_list
        else:
            cleaned[k] = v
    return cleaned


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(_sanitize_record(rec), ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    return count


# ---------------------------------------------------------------------------
# Core comparison, strata tagging, and tier assignment
# ---------------------------------------------------------------------------

def _is_jiazhu_cell(cell: dict[str, Any]) -> bool:
    if cell["kind"] == "jiazhu" or cell["sub"] is not None:
        return True
    return "jiazhu" in cell["flags"]


def _is_tall_narrow_jiazhu(cell: dict[str, Any]) -> bool:
    if not _is_jiazhu_cell(cell):
        return False
    box = cell["bbox_col"]
    if box is None:
        return False
    w = box[2] - box[0]
    h = box[3] - box[1]
    if w <= 0.0:
        return False
    return h > DEFAULT_PSEUDO_JIAZHU_ASPECT * w


def _compute_diff_summary(
    old_cells: list[dict[str, Any]] | None,
    new_cells: list[dict[str, Any]] | None,
    tiny_px: float = DEFAULT_TINY_PX,
) -> tuple[dict[str, Any], bool, bool]:
    """Return (diff_summary, is_struct_diff, kind_sub_flipped)."""
    if old_cells is None:
        return (
            {
                "max_dx_col": None,
                "max_dy_col": None,
                "max_dx_page": None,
                "max_dy_page": None,
                "max_edge_col": None,
                "max_edge_page": None,
                "max_edge_page_real": None,
                "origin_shift_only": False,
                "empty_only_shift": False,
                "n_old": 0,
                "n_new": len(new_cells or []),
                "min_iou": None,
            },
            True,
            False,
        )
    if new_cells is None:
        return (
            {
                "max_dx_col": None,
                "max_dy_col": None,
                "max_dx_page": None,
                "max_dy_page": None,
                "max_edge_col": None,
                "max_edge_page": None,
                "max_edge_page_real": None,
                "origin_shift_only": False,
                "empty_only_shift": False,
                "n_old": len(old_cells),
                "n_new": 0,
                "min_iou": None,
            },
            True,
            False,
        )

    n_old = len(old_cells)
    n_new = len(new_cells)
    old_seq = [(c["kind"], c["sub"]) for c in old_cells]
    new_seq = [(c["kind"], c["sub"]) for c in new_cells]
    kind_sub_diff = old_seq != new_seq
    is_struct_diff = (n_old != n_new) or kind_sub_diff

    jiazhu_flip = False
    if n_old == n_new:
        for oc, nc in zip(old_cells, new_cells):
            if (oc["kind"], oc["sub"]) != (nc["kind"], nc["sub"]):
                if _is_jiazhu_cell(oc) or _is_jiazhu_cell(nc):
                    jiazhu_flip = True
                    break
    else:
        old_has_jz = any(_is_jiazhu_cell(c) for c in old_cells)
        new_has_jz = any(_is_jiazhu_cell(c) for c in new_cells)
        if old_has_jz != new_has_jz:
            jiazhu_flip = True

    if is_struct_diff:
        return (
            {
                "max_dx_col": None,
                "max_dy_col": None,
                "max_dx_page": None,
                "max_dy_page": None,
                "max_edge_col": None,
                "max_edge_page": None,
                "max_edge_page_real": None,
                "origin_shift_only": False,
                "empty_only_shift": False,
                "n_old": n_old,
                "n_new": n_new,
                "min_iou": None,
            },
            True,
            jiazhu_flip,
        )

    max_dx_col = 0.0
    max_dy_col = 0.0
    max_dx_page = 0.0
    max_dy_page = 0.0
    max_dx_page_real = 0.0
    max_dy_page_real = 0.0
    has_col_pair = False
    has_page_pair = False
    has_real_page_pair = False
    min_iou: float | None = None

    for oc, nc in zip(old_cells, new_cells):
        obc, nbc = oc["bbox_col"], nc["bbox_col"]
        if obc is not None and nbc is not None:
            has_col_pair = True
            max_dx_col = max(max_dx_col, abs(nbc[0] - obc[0]), abs(nbc[2] - obc[2]))
            max_dy_col = max(max_dy_col, abs(nbc[1] - obc[1]), abs(nbc[3] - obc[3]))
            iou = _bbox_iou(obc, nbc)
            min_iou = iou if min_iou is None else min(min_iou, iou)
        obp, nbp = oc["bbox_page"], nc["bbox_page"]
        if obp is not None and nbp is not None:
            has_page_pair = True
            dx_p = max(abs(nbp[0] - obp[0]), abs(nbp[2] - obp[2]))
            dy_p = max(abs(nbp[1] - obp[1]), abs(nbp[3] - obp[3]))
            max_dx_page = max(max_dx_page, dx_p)
            max_dy_page = max(max_dy_page, dy_p)
            if not (oc["cell_type"] == "empty" and nc["cell_type"] == "empty"):
                has_real_page_pair = True
                max_dx_page_real = max(max_dx_page_real, dx_p)
                max_dy_page_real = max(max_dy_page_real, dy_p)

    max_edge_col_r = _round_or_none(max(max_dx_col, max_dy_col), 2) if has_col_pair else None
    max_edge_page_r = _round_or_none(max(max_dx_page, max_dy_page), 2) if has_page_pair else None
    max_edge_page_real_r = (
        _round_or_none(max(max_dx_page_real, max_dy_page_real), 2) if has_real_page_pair else None
    )
    origin_shift_only = bool(
        max_edge_col_r is not None
        and max_edge_page_r is not None
        and max_edge_col_r > tiny_px
        and max_edge_page_r <= tiny_px
    )
    empty_only_shift = bool(
        max_edge_page_r is not None
        and max_edge_page_r > tiny_px
        and (max_edge_page_real_r is None or max_edge_page_real_r <= tiny_px)
    )

    return (
        {
            "max_dx_col": _round_or_none(max_dx_col, 2) if has_col_pair else None,
            "max_dy_col": _round_or_none(max_dy_col, 2) if has_col_pair else None,
            "max_dx_page": _round_or_none(max_dx_page, 2) if has_page_pair else None,
            "max_dy_page": _round_or_none(max_dy_page, 2) if has_page_pair else None,
            "max_edge_col": max_edge_col_r,
            "max_edge_page": max_edge_page_r,
            "max_edge_page_real": max_edge_page_real_r,
            "origin_shift_only": origin_shift_only,
            "empty_only_shift": empty_only_shift,
            "n_old": n_old,
            "n_new": n_new,
            "min_iou": _round_or_none(min_iou, 4),
        },
        False,
        jiazhu_flip,
    )


def _shift_edge_for_space(diff_summary: dict[str, Any], shift_space: str) -> float | None:
    """Return the shift metric for --shift-space, falling back to col if page bbox is absent."""
    if shift_space == "page":
        edge_page = diff_summary.get("max_edge_page")
        if edge_page is not None:
            return edge_page
        return diff_summary.get("max_edge_col")
    if shift_space == "col":
        return diff_summary.get("max_edge_col")
    raise ValueError(f"Unsupported shift_space: {shift_space!r}")


def _column_page_bbox(cells: list[dict[str, Any]] | None) -> list[float] | None:
    if not cells:
        return None
    xs0: list[float] = []
    ys0: list[float] = []
    xs1: list[float] = []
    ys1: list[float] = []
    for c in cells:
        bp = c["bbox_page"]
        if bp is not None:
            xs0.append(bp[0])
            ys0.append(bp[1])
            xs1.append(bp[2])
            ys1.append(bp[3])
    if not xs0:
        return None
    return [min(xs0), min(ys0), max(xs1), max(ys1)]


def _assign_strata(
    *,
    old_cells: list[dict[str, Any]] | None,
    new_cells: list[dict[str, Any]] | None,
    diff_summary: dict[str, Any],
    is_struct_diff: bool,
    jiazhu_flip: bool,
    is_edge_col: bool,
    is_roster: bool,
    has_seal_overlap: bool,
    tiny_px: float,
    small_px: float,
    mod_px: float,
    short_max: int,
    tall_min: int,
    shift_space: str = "page",
) -> list[str]:
    strata: set[str] = set()
    ref_cells = new_cells if new_cells is not None else (old_cells or [])
    all_cells = (old_cells or []) + (new_cells or [])

    if old_cells is not None and new_cells is None:
        strata.add("missing_col")
    elif old_cells is None and new_cells is not None:
        strata.add("extra_col")
    elif is_struct_diff:
        strata.add("struct_diff")

    has_body = any(not _is_jiazhu_cell(c) and c["cell_type"] != "empty" for c in ref_cells)
    has_jiazhu = any(_is_jiazhu_cell(c) for c in all_cells)
    if has_body:
        strata.add("body")
    if has_jiazhu:
        strata.add("jiazhu")

    suspect_jz = (
        jiazhu_flip
        or any(c["suspect_jiazhu_body"] for c in all_cells)
        or any(_is_tall_narrow_jiazhu(c) for c in all_cells)
    )
    if suspect_jz:
        strata.add("pseudo_jiazhu_suspect")

    if is_roster:
        strata.add("roster")
    if is_edge_col:
        strata.add("edge_col")

    n_ref = len(ref_cells)
    if 0 < n_ref <= short_max:
        strata.add("short_col")
    if n_ref >= tall_min:
        strata.add("tall_col")

    if has_seal_overlap or any("seal_region" in c["flags"] for c in all_cells):
        strata.add("seal_region")

    if old_cells is not None and new_cells is not None and not is_struct_diff:
        edge = _shift_edge_for_space(diff_summary, shift_space)
        if edge is not None:
            if edge <= tiny_px:
                strata.add("tiny_jitter")
            elif edge <= small_px:
                strata.add("small_shift")
            elif edge <= mod_px:
                strata.add("mod_shift")
            else:
                strata.add("large_shift")

    return sorted(strata)


def _derive_review_flags(
    old_cells: list[dict[str, Any]] | None,
    new_cells: list[dict[str, Any]] | None,
    external_flags: set[str],
) -> list[str]:
    flags = set(external_flags)
    all_cells = (old_cells or []) + (new_cells or [])
    if any("tail_junk" in c["flags"] or "tail_junk_suspect" in c["flags"] for c in all_cells):
        flags.add("tail_junk_suspect")
    if any("edge_frame_only" in c["flags"] for c in all_cells):
        flags.add("edge_frame_only")
    return sorted(flags)


def _assign_tier(
    *,
    old_cells: list[dict[str, Any]] | None,
    new_cells: list[dict[str, Any]] | None,
    diff_summary: dict[str, Any],
    is_struct_diff: bool,
    review_flags: list[str],
    tiny_px: float,
    shift_space: str = "page",
) -> str:
    if old_cells is None or new_cells is None or is_struct_diff:
        return TIER_NEEDS_REVIEW
    if review_flags:
        return TIER_NEEDS_REVIEW
    edge = _shift_edge_for_space(diff_summary, shift_space)
    if edge is None or edge > tiny_px:
        return TIER_NEEDS_REVIEW
    return TIER_AUTO_CONSENSUS


def cmd_compare(args: argparse.Namespace) -> int:
    old_dir = Path(args.old_dir)
    new_dir = Path(args.new_dir)
    book_id = str(args.book_id)
    vols_filter = (
        {_norm_vol(v) for v in args.vols.split(",") if v.strip()}
        if args.vols
        else None
    )

    old_vols = _discover_volume_dirs(old_dir, args.step, default_vol=args.vol)
    new_vols = _discover_volume_dirs(new_dir, args.step, default_vol=args.vol)
    all_vols = sorted(set(old_vols) | set(new_vols))
    if vols_filter is not None:
        all_vols = [v for v in all_vols if v in vols_filter]

    if not all_vols:
        print("No matching volumes found.", file=sys.stderr)
        return 1

    # Load existing / pinned manifests for gold_verified preservation.
    existing_paths = [Path(p) for p in (args.existing or [])]
    if args.pin_file:
        existing_paths.extend(Path(p) for p in args.pin_file)
    preserved_gold: dict[str, dict[str, Any]] = {}
    for rec in _load_jsonl(existing_paths):
        if rec.get("tier") == TIER_GOLD_VERIFIED or rec.get("verified") is True:
            key = rec.get("key") or _make_key(
                str(rec["book_id"]), _norm_vol(rec["vol"]), int(rec["page"]), int(rec["col"])
            )
            rec_copy = dict(rec)
            rec_copy["key"] = key
            rec_copy["tier"] = TIER_GOLD_VERIFIED
            rec_copy["verified"] = True
            preserved_gold[key] = _sanitize_record(rec_copy)

    page_kinds = _load_page_kinds(Path(args.page_kinds) if args.page_kinds else None)
    roster_pages = _load_roster_pages(args.roster_pages)
    dzg_flags = _load_external_flags(
        Path(args.dzg_audit) if args.dzg_audit else None,
        "dzg_mismatch",
        book_id,
    )
    model_flags = _load_external_flags(
        Path(args.model_check) if args.model_check else None,
        "model_disagree",
        book_id,
    )

    records_by_key: dict[str, dict[str, Any]] = {}
    n_preserved = 0
    pages_compared = 0

    for vol in all_vols:
        old_entry = old_vols.get(vol)
        new_entry = new_vols.get(vol)
        old_step_dir, old_step = old_entry if old_entry else (None, args.step)
        new_step_dir, new_step = new_entry if new_entry else (None, args.step)

        old_pages = _page_map(old_step_dir) if old_step_dir else {}
        new_pages = _page_map(new_step_dir) if new_step_dir else {}
        if args.all_pages:
            target_pages = sorted(set(old_pages) | set(new_pages))
        else:
            target_pages = sorted(set(old_pages) & set(new_pages))

        target_keys = [f"p{p:04d}" for p in target_pages]
        old_ver = args.old_cv_version or (
            _dominant_version(_read_manifest_versions(old_step_dir), target_keys)
            if old_step_dir
            else "unknown"
        )
        new_ver = args.new_cv_version or (
            _dominant_version(_read_manifest_versions(new_step_dir), target_keys)
            if new_step_dir
            else "unknown"
        )

        seal_dir: Path | None = None
        if args.seal_dir:
            cand = Path(args.seal_dir) / vol / "seal_detect"
            seal_dir = cand if cand.is_dir() else Path(args.seal_dir)
        elif new_step_dir is not None and (new_step_dir.parent / "seal_detect").is_dir():
            seal_dir = new_step_dir.parent / "seal_detect"
        elif old_step_dir is not None and (old_step_dir.parent / "seal_detect").is_dir():
            seal_dir = old_step_dir.parent / "seal_detect"

        for page in target_pages:
            pages_compared += 1
            old_cols, old_schema = (
                _load_page_columns(old_pages[page], old_step)
                if page in old_pages
                else ({}, "unknown")
            )
            new_cols, new_schema = (
                _load_page_columns(new_pages[page], new_step)
                if page in new_pages
                else ({}, "unknown")
            )
            source_step = (
                new_step if new_step != "auto"
                else old_step if old_step != "auto"
                else (new_schema if new_schema != "unknown" else old_schema)
            )
            col_ids = sorted(set(old_cols) | set(new_cols))
            if not col_ids:
                continue
            min_col, max_col = col_ids[0], col_ids[-1]
            is_roster = (
                page_kinds.get((vol, page)) == "roster"
                or page_kinds.get((None, page)) == "roster"
                or (vol, page) in roster_pages
                or (None, page) in roster_pages
            )
            seal_boxes = _load_seals_for_page(seal_dir, page)

            for col in col_ids:
                key = _make_key(book_id, vol, page, col)
                if key in preserved_gold:
                    records_by_key[key] = preserved_gold[key]
                    n_preserved += 1
                    continue

                o_cells = old_cols.get(col)
                n_cells = new_cols.get(col)
                diff_summary, is_struct_diff, jiazhu_flip = _compute_diff_summary(
                    o_cells,
                    n_cells,
                    tiny_px=args.tiny_px,
                )

                ext_flags: set[str] = set()
                for src_map in (dzg_flags, model_flags):
                    ext_flags.update(src_map.get((book_id, vol, page, col), set()))
                    ext_flags.update(src_map.get((book_id, vol, page, None), set()))
                review_flags = _derive_review_flags(o_cells, n_cells, ext_flags)

                has_seal_overlap = False
                if seal_boxes:
                    col_box = _column_page_bbox(n_cells) or _column_page_bbox(o_cells)
                    if col_box is not None:
                        has_seal_overlap = any(_boxes_overlap(col_box, sb) for sb in seal_boxes)

                strata = _assign_strata(
                    old_cells=o_cells,
                    new_cells=n_cells,
                    diff_summary=diff_summary,
                    is_struct_diff=is_struct_diff,
                    jiazhu_flip=jiazhu_flip,
                    is_edge_col=(col == min_col or col == max_col),
                    is_roster=is_roster,
                    has_seal_overlap=has_seal_overlap,
                    tiny_px=args.tiny_px,
                    small_px=args.small_px,
                    mod_px=args.mod_px,
                    short_max=args.short_max,
                    tall_min=args.tall_min,
                    shift_space=args.shift_space,
                )

                tier = _assign_tier(
                    old_cells=o_cells,
                    new_cells=n_cells,
                    diff_summary=diff_summary,
                    is_struct_diff=is_struct_diff,
                    review_flags=review_flags,
                    tiny_px=args.tiny_px,
                    shift_space=args.shift_space,
                )

                records_by_key[key] = _sanitize_record(
                    {
                        "key": key,
                        "book_id": book_id,
                        "vol": vol,
                        "page": page,
                        "col": col,
                        "tier": tier,
                        "strata": strata,
                        "review_flags": review_flags,
                        "diff_summary": diff_summary,
                        "shift_space": args.shift_space,
                        "old_cv_version": old_ver,
                        "new_cv_version": new_ver,
                        "source_step": source_step,
                        "verified": False,
                    }
                )

    # Retain any gold_verified rows from --existing / --pin-file not visited in this run.
    for key, rec in preserved_gold.items():
        if key not in records_by_key:
            records_by_key[key] = rec
            n_preserved += 1

    ordered = [records_by_key[k] for k in sorted(records_by_key)]
    out_path = Path(args.out)
    written = _write_jsonl(out_path, ordered)

    tiers = Counter(r["tier"] for r in ordered)
    n_origin_only = sum(
        1 for r in ordered if (r.get("diff_summary") or {}).get("origin_shift_only") is True
    )
    n_empty_only = sum(
        1 for r in ordered if (r.get("diff_summary") or {}).get("empty_only_shift") is True
    )
    print(
        f"Wrote {written} records ({pages_compared} pages compared, shift_space={args.shift_space}) -> {out_path.name} "
        f"| gold_verified={tiers[TIER_GOLD_VERIFIED]} (preserved={n_preserved}) "
        f"auto_consensus={tiers[TIER_AUTO_CONSENSUS]} "
        f"needs_review={tiers[TIER_NEEDS_REVIEW]} "
        f"origin_shift_only={n_origin_only} "
        f"empty_only_shift={n_empty_only}"
    )
    return 0


# ---------------------------------------------------------------------------
# sample subcommand
# ---------------------------------------------------------------------------

def _pick_primary_stratum(rec: dict[str, Any], requested_strata: set[str] | None) -> str:
    rec_strata = set(rec.get("strata") or [])
    candidates = [s for s in STRATUM_PRIORITY if s in rec_strata]
    if requested_strata:
        matched = [s for s in candidates if s in requested_strata]
        if matched:
            return matched[0]
        extra = sorted(rec_strata & requested_strata)
        if extra:
            return extra[0]
    if candidates:
        return candidates[0]
    return "untagged"


def cmd_sample(args: argparse.Namespace) -> int:
    records = _load_jsonl([Path(p) for p in args.inputs])
    req_strata = (
        {s.strip() for s in args.strata.split(",") if s.strip()}
        if args.strata
        else None
    )
    req_tiers = (
        {t.strip() for t in args.tier.split(",") if t.strip()}
        if args.tier
        else None
    )
    req_books = (
        {b.strip() for b in args.books.split(",") if b.strip()}
        if args.books
        else None
    )
    req_vols = (
        {_norm_vol(v) for v in args.vols.split(",") if v.strip()}
        if args.vols
        else None
    )

    filtered: list[dict[str, Any]] = []
    for rec in records:
        if req_books and str(rec.get("book_id")) not in req_books:
            continue
        if req_vols and _norm_vol(rec.get("vol", "")) not in req_vols:
            continue
        if req_tiers and str(rec.get("tier")) not in req_tiers:
            continue
        if req_strata:
            rec_strata = set(rec.get("strata") or [])
            if args.require_all:
                if not req_strata.issubset(rec_strata):
                    continue
            else:
                if not (req_strata & rec_strata):
                    continue
        filtered.append(rec)

    if args.limit is not None and args.limit >= 0 and len(filtered) > args.limit:
        rng = random.Random(args.seed)
        buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for rec in filtered:
            bkey = (str(rec.get("book_id", "")), _pick_primary_stratum(rec, req_strata))
            buckets[bkey].append(rec)
        # Sort before shuffling so output is independent of input line ordering.
        bucket_keys = sorted(buckets)
        for bk in bucket_keys:
            buckets[bk].sort(key=lambda r: str(r.get("key", "")))
            rng.shuffle(buckets[bk])
        rng.shuffle(bucket_keys)

        selected: list[dict[str, Any]] = []
        idx = 0
        while len(selected) < args.limit:
            added_any = False
            for bk in bucket_keys:
                items = buckets[bk]
                if idx < len(items):
                    selected.append(items[idx])
                    added_any = True
                    if len(selected) >= args.limit:
                        break
            if not added_any:
                break
            idx += 1
        selected.sort(key=lambda r: str(r.get("key", "")))
    else:
        selected = sorted(filtered, key=lambda r: str(r.get("key", "")))

    if args.out:
        out_path = Path(args.out)
        written = _write_jsonl(out_path, selected)
        print(
            f"Sampled {written}/{len(filtered)} matching (from {len(records)} total, seed={args.seed}) "
            f"-> {out_path.name}"
        )
    else:
        print(f"Matched {len(filtered)}/{len(records)} records; selected {len(selected)} (seed={args.seed})")
        by_book = Counter(str(r.get("book_id", "")) for r in selected)
        by_tier = Counter(str(r.get("tier", "")) for r in selected)
        by_stratum = Counter(s for r in selected for s in (r.get("strata") or []))
        print("  by_book:   " + ", ".join(f"{k}={v}" for k, v in sorted(by_book.items())))
        print("  by_tier:   " + ", ".join(f"{k}={v}" for k, v in sorted(by_tier.items())))
        print("  by_strata: " + ", ".join(f"{k}={v}" for k, v in sorted(by_stratum.items())))
        for rec in selected[:10]:
            print(f"  - {rec.get('key')} [{rec.get('tier')}] {','.join(rec.get('strata') or [])}")
        if len(selected) > 10:
            print(f"  ... ({len(selected) - 10} more)")
    return 0


# ---------------------------------------------------------------------------
# stats subcommand
# ---------------------------------------------------------------------------

def _pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 2) if den > 0 else 0.0


def _tier_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    counts = Counter(str(r.get("tier", "")) for r in rows)
    return {
        "total": total,
        TIER_GOLD_VERIFIED: counts[TIER_GOLD_VERIFIED],
        f"{TIER_GOLD_VERIFIED}_pct": _pct(counts[TIER_GOLD_VERIFIED], total),
        TIER_AUTO_CONSENSUS: counts[TIER_AUTO_CONSENSUS],
        f"{TIER_AUTO_CONSENSUS}_pct": _pct(counts[TIER_AUTO_CONSENSUS], total),
        TIER_NEEDS_REVIEW: counts[TIER_NEEDS_REVIEW],
        f"{TIER_NEEDS_REVIEW}_pct": _pct(counts[TIER_NEEDS_REVIEW], total),
    }


def _compute_stats(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    by_book: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_vol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    review_buckets: Counter[str] = Counter()
    origin_shift_only = 0
    empty_only_shift = 0

    for rec in records:
        bid = str(rec.get("book_id", "unknown"))
        vol = _norm_vol(rec.get("vol", "unknown"))
        by_book[bid].append(rec)
        by_vol[f"{bid}:{vol}"].append(rec)
        ds = rec.get("diff_summary") or {}
        if ds.get("origin_shift_only") is True:
            origin_shift_only += 1
        if ds.get("empty_only_shift") is True:
            empty_only_shift += 1
        strata = rec.get("strata") or []
        for s in strata:
            by_stratum[str(s)].append(rec)
        if rec.get("tier") == TIER_NEEDS_REVIEW:
            rflags = rec.get("review_flags") or []
            if rflags:
                for rf in rflags:
                    review_buckets[f"flag:{rf}"] += 1
            for s in strata:
                if s in ("missing_col", "extra_col", "struct_diff", "large_shift", "mod_shift", "small_shift"):
                    review_buckets[s] += 1

    overall = _tier_summary(records)
    overall["origin_shift_only"] = origin_shift_only
    overall["origin_shift_only_pct"] = _pct(origin_shift_only, len(records))
    overall["empty_only_shift"] = empty_only_shift
    overall["empty_only_shift_pct"] = _pct(empty_only_shift, len(records))

    return {
        "overall": overall,
        "by_book": {k: _tier_summary(by_book[k]) for k in sorted(by_book)},
        "by_vol": {k: _tier_summary(by_vol[k]) for k in sorted(by_vol)},
        "by_strata": {
            k: {**_tier_summary(by_stratum[k]), "share_pct": _pct(len(by_stratum[k]), len(records))}
            for k in sorted(by_stratum)
        },
        "top_review_buckets": [
            {"bucket": k, "count": v}
            for k, v in review_buckets.most_common(12)
        ],
    }


def cmd_stats(args: argparse.Namespace) -> int:
    records = _load_jsonl([Path(p) for p in args.inputs])
    report = _compute_stats(records)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    ov = report["overall"]
    print(
        f"Overall: total={ov['total']} | "
        f"gold_verified={ov[TIER_GOLD_VERIFIED]} ({ov['gold_verified_pct']:.2f}%) | "
        f"auto_consensus={ov[TIER_AUTO_CONSENSUS]} ({ov['auto_consensus_pct']:.2f}%) | "
        f"needs_review={ov[TIER_NEEDS_REVIEW]} ({ov['needs_review_pct']:.2f}%) | "
        f"origin_shift_only={ov['origin_shift_only']} ({ov['origin_shift_only_pct']:.2f}%) | "
        f"empty_only_shift={ov['empty_only_shift']} ({ov['empty_only_shift_pct']:.2f}%)"
    )

    print("\nBy book:")
    for bid, st in report["by_book"].items():
        print(
            f"  {bid}: n={st['total']} | "
            f"gold={st[TIER_GOLD_VERIFIED]} ({st['gold_verified_pct']:.2f}%) | "
            f"auto={st[TIER_AUTO_CONSENSUS]} ({st['auto_consensus_pct']:.2f}%) | "
            f"review={st[TIER_NEEDS_REVIEW]} ({st['needs_review_pct']:.2f}%)"
        )

    print("\nBy volume:")
    for vk, st in report["by_vol"].items():
        print(
            f"  {vk}: n={st['total']} | "
            f"gold={st[TIER_GOLD_VERIFIED]} ({st['gold_verified_pct']:.2f}%) | "
            f"auto={st[TIER_AUTO_CONSENSUS]} ({st['auto_consensus_pct']:.2f}%) | "
            f"review={st[TIER_NEEDS_REVIEW]} ({st['needs_review_pct']:.2f}%)"
        )

    print("\nBy strata:")
    for sk, st in report["by_strata"].items():
        print(
            f"  {sk:22s}: n={st['total']:5d} ({st['share_pct']:5.2f}%) | "
            f"gold={st[TIER_GOLD_VERIFIED]:4d} auto={st[TIER_AUTO_CONSENSUS]:4d} review={st[TIER_NEEDS_REVIEW]:4d}"
        )

    if report["top_review_buckets"]:
        print("\nTop review buckets:")
        for item in report["top_review_buckets"]:
            print(f"  {item['bucket']:26s}: {item['count']}")
    return 0


# ---------------------------------------------------------------------------
# CLI wiring
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_seg_gold.py",
        description="Build, slice, and summarize tri-book stratified segmentation gold manifests.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_cmp = sub.add_parser("compare", help="Compare baseline vs new CV PageCells trees into a JSONL manifest.")
    p_cmp.add_argument("--book-id", required=True, help="Book identifier (e.g. 96mid1ogzk).")
    p_cmp.add_argument("--old-dir", required=True, help="Baseline PageCells directory tree.")
    p_cmp.add_argument("--new-dir", required=True, help="New CV PageCells directory tree.")
    p_cmp.add_argument("--out", required=True, help="Output JSONL manifest path.")
    p_cmp.add_argument("--step", default="auto", choices=("auto", "cell_shrink", "row_segment"))
    p_cmp.add_argument("--vol", default=None, help="Volume id when input dirs contain a single volume.")
    p_cmp.add_argument("--vols", default=None, help="Comma-separated volume filter.")
    p_cmp.add_argument("--all-pages", action="store_true", help="Include pages present on only one side.")
    p_cmp.add_argument(
        "--shift-space",
        default="page",
        choices=("col", "page"),
        help="Coordinate space used for shift bucketing and auto_consensus tiering (default: page).",
    )
    p_cmp.add_argument("--tiny-px", type=float, default=DEFAULT_TINY_PX, help="Max edge delta (in --shift-space) for auto_consensus.")
    p_cmp.add_argument("--small-px", type=float, default=DEFAULT_SMALL_PX, help="Upper bound for small_shift bucket.")
    p_cmp.add_argument("--mod-px", type=float, default=DEFAULT_MOD_PX, help="Upper bound for mod_shift bucket.")
    p_cmp.add_argument("--short-max", type=int, default=DEFAULT_SHORT_MAX, help="Max cells for short_col tag.")
    p_cmp.add_argument("--tall-min", type=int, default=DEFAULT_TALL_MIN, help="Min cells for tall_col tag.")
    p_cmp.add_argument("--page-kinds", default=None, help="Optional JSON/JSONL mapping page -> kind (e.g. roster).")
    p_cmp.add_argument("--roster-pages", default=None, help="Optional roster pages spec (e.g. 01:1-10 or JSON file).")
    p_cmp.add_argument("--dzg-audit", default=None, help="Optional Daizhige audit JSONL flags.")
    p_cmp.add_argument("--model-check", default=None, help="Optional model agreement/disagreement JSONL flags.")
    p_cmp.add_argument("--seal-dir", default=None, help="Optional seal_detect directory override.")
    p_cmp.add_argument("--existing", action="append", default=[], help="Existing manifest(s) to preserve gold_verified.")
    p_cmp.add_argument("--pin-file", action="append", default=[], help="Human pin JSONL file(s) to preserve gold_verified.")
    p_cmp.add_argument("--old-cv-version", default=None, help="Override old CV version string.")
    p_cmp.add_argument("--new-cv-version", default=None, help="Override new CV version string.")
    p_cmp.set_defaults(func=cmd_compare)

    p_smp = sub.add_parser("sample", help="Deterministically slice gold JSONL manifest(s).")
    p_smp.add_argument("inputs", nargs="+", help="Input JSONL manifest path(s).")
    p_smp.add_argument("--strata", default=None, help="Comma-separated strata tags (any match unless --require-all).")
    p_smp.add_argument("--require-all", action="store_true", help="Require every listed stratum to match.")
    p_smp.add_argument("--tier", default=None, help="Comma-separated tiers.")
    p_smp.add_argument("--books", default=None, help="Comma-separated book_id filter.")
    p_smp.add_argument("--vols", default=None, help="Comma-separated vol filter.")
    p_smp.add_argument("--limit", type=int, default=None, help="Max records to select (balanced round-robin).")
    p_smp.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    p_smp.add_argument("--out", default=None, help="Optional output JSONL path (else print summary table).")
    p_smp.set_defaults(func=cmd_sample)

    p_st = sub.add_parser("stats", help="Summarize denominators by book, volume, tier, and strata.")
    p_st.add_argument("inputs", nargs="+", help="Input JSONL manifest path(s).")
    p_st.add_argument("--json", action="store_true", help="Emit JSON instead of text table.")
    p_st.set_defaults(func=cmd_stats)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
