#!/usr/bin/env python3
"""Read-only audit CLI for `seg_properties` migration & `params_hash` parity.

Examples:
    # Audit a workspace directory with explicit properties JSON
    python scripts/audit_seg_properties.py /path/to/ws \
        --data-home /path/to/datahome \
        --properties '{"edition":"manuscript","edition_tier":"strict"}'

    # Auto-suggest properties per book and emit structured JSON (no absolute user paths)
    python scripts/audit_seg_properties.py /path/to/ws \
        --data-home /path/to/datahome \
        --json-out /tmp/seg_audit.json

    # Audit a directory of book YAMLs or JSON config snapshots
    python scripts/audit_seg_properties.py --books-yaml /path/to/books --properties auto
    python scripts/audit_seg_properties.py --config-json /path/to/configs --properties '{"ink_source":"halftone"}'

This script is strictly read-only: it never modifies workspace files or central DB state.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

# Allow running directly as `python scripts/audit_seg_properties.py`
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from open_guji_cv.core import book_config as bc
from open_guji_cv.core import retired_params as rp
from open_guji_cv.core import seg_properties as sp
from open_guji_cv.core.engine import params_hash
from open_guji_cv.core.page_kinds import fold_layer as fold_page_kinds
from open_guji_cv.core.pipeline import rehome_params

#: The 7 CV2 segmentation steps audited for `seg_properties` migration.
CV2_STEPS: tuple[str, ...] = (
    "row_segment",
    "cell_shrink",
    "cut_gate",
    "column_geometry",
    "column_band",
    "column_warp",
    "column_end",
)
_CV2_STEP_SET = frozenset(CV2_STEPS)

_STEPS_LOADED = False


def _ensure_steps_loaded() -> dict[str, Any]:
    global _STEPS_LOADED
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS

    _STEPS_LOADED = True
    return STEPS


def _count_params_keys(params: Mapping[str, Mapping[str, Any]]) -> int:
    return sum(len(kv) for kv in params.values() if isinstance(kv, Mapping))


def _count_yaml_lines(params: Mapping[str, Mapping[str, Any]]) -> int:
    if not params:
        return 0
    cleaned = {sid: dict(kv) for sid, kv in params.items() if isinstance(kv, Mapping) and kv}
    if not cleaned:
        return 0
    text = yaml.safe_dump(cleaned, allow_unicode=True, sort_keys=True)
    return len([ln for ln in text.splitlines() if ln.strip()])


def _filter_cv2_params(params: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(params, Mapping):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for sid, kv in params.items():
        if sid in _CV2_STEP_SET and isinstance(kv, Mapping):
            kept = {k: copy.deepcopy(v) for k, v in kv.items()}
            if kept:
                out[sid] = kept
    return out


def _strip_retired_tracking(
    params: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str], dict[str, dict[str, Any]]]:
    """Strip retired keys matching `rp.RETIRED`; record conflicts without aborting audit."""
    active: dict[str, dict[str, Any]] = {}
    dropped: list[str] = []
    conflicts: dict[str, dict[str, Any]] = {}
    for sid, kv in params.items():
        if not isinstance(kv, Mapping):
            continue
        dst: dict[str, Any] = {}
        for k, v in kv.items():
            full = f"{sid}.{k}"
            r = rp.RETIRED.get(full)
            if r is not None:
                if v is None or sp._same_param_value(v, r.value):
                    dropped.append(full)
                else:
                    conflicts[full] = {"retired": copy.deepcopy(r.value), "explicit": copy.deepcopy(v)}
                continue
            if v is not None:
                dst[k] = copy.deepcopy(v)
        if dst:
            active[sid] = dst
    return active, sorted(dropped), dict(sorted(conflicts.items()))


def _load_impl_defaults(merged_cfg: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Load `impl/<layout>/defaults.yaml` CV2 params when `layout` is explicitly set (e.g. `free`)."""
    layout = merged_cfg.get("layout")
    if not layout or not isinstance(layout, str):
        return {}
    p = _REPO_ROOT / "open_guji_cv" / "impl" / layout / "defaults.yaml"
    if not p.is_file():
        return {}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(data, Mapping):
        return {}
    rehomed = rehome_params(data.get("params") or {})
    return _filter_cv2_params(rehomed)


def _merge_param_layers(*layers: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for layer in layers:
        for sid, kv in layer.items():
            if not isinstance(kv, Mapping):
                continue
            dst = out.setdefault(sid, {})
            for k, v in kv.items():
                if v is None:
                    dst.pop(k, None)
                else:
                    dst[k] = copy.deepcopy(v)
            if not dst:
                out.pop(sid, None)
    return out


def _remove_redundant_keys(
    explicit_params: Mapping[str, Mapping[str, Any]],
    redundant: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    redundant_set = set(redundant)
    out: dict[str, dict[str, Any]] = {}
    for sid, kv in explicit_params.items():
        if not isinstance(kv, Mapping):
            continue
        kept = {k: copy.deepcopy(v) for k, v in kv.items() if f"{sid}.{k}" not in redundant_set}
        if kept:
            out[sid] = kept
    return out


def auto_suggest_properties(
    merged_cfg: Mapping[str, Any],
    explicit_cv2: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Conservatively suggest `seg_properties` from a merged book config and CV2 params."""
    props: dict[str, Any] = {}
    rs = explicit_cv2.get("row_segment") or {}
    cs = explicit_cv2.get("cell_shrink") or {}
    cg = explicit_cv2.get("cut_gate") or {}
    geo = explicit_cv2.get("column_geometry") or {}
    cb = explicit_cv2.get("column_band") or {}

    groups = merged_cfg.get("groups")
    group_cfg = groups.get("config") if isinstance(groups, Mapping) else None
    seg_impl = merged_cfg.get("seg_impl")
    if seg_impl == "wenben" or (isinstance(group_cfg, str) and group_cfg.startswith("wenyuange")):
        props["edition"] = "manuscript"
        if cg.get("seal_no_hold") is True and rs.get("cover_tpl_dp") is True:
            props["edition_tier"] = "strict"

    layout = merged_cfg.get("layout")
    seg_set = merged_cfg.get("seg_set")
    if layout == "free" or seg_set == "zengguang_youxue":
        props["rhythm"] = "free"
    elif rs.get("alt_nojz") is True:
        props["rhythm"] = "irregular"

    fl = merged_cfg.get("frame_layers")
    if (isinstance(fl, int) and not isinstance(fl, bool) and fl >= 2) or (
        isinstance(fl, Mapping) and any(isinstance(v, int) and not isinstance(v, bool) and v >= 2 for v in fl.values())
    ):
        props["frame_layers"] = 2

    ink = merged_cfg.get("ink")
    if cs.get("ink_trim") is False or (isinstance(ink, Mapping) and bool(ink.get("halftone"))):
        props["ink_source"] = "halftone"

    mrh = geo.get("max_raised_hint")
    if isinstance(mrh, int) and not isinstance(mrh, bool) and mrh == 0:
        props["has_raised_head"] = False

    if rs.get("big_head") is True and cb.get("first_valley") is True:
        props["headed_frame"] = True

    cw = explicit_cv2.get("column_warp") or {}

    # frame_style
    if cs.get("inner_frame_only") is True and cs.get("inner_frame_cross_stop") is True:
        props["frame_style"] = "inner_cross_stop"
    elif cs.get("inner_frame_only") is True:
        props["frame_style"] = "inner_only"
    elif cs.get("inner_frame_local") is True:
        props["frame_style"] = "inner_local"
    elif (
        cs.get("inner_frame_fit2") is False
        and cs.get("inner_frame_snap") is False
        and rs.get("cut_judge") == "unet"
    ):
        props["frame_style"] = "dianben_legacy"

    # warp_style
    if cw.get("top_layers") == 1 and not isinstance(cw.get("top_layers"), bool):
        props["warp_style"] = "wyg_top1"
    elif cw.get("edge_expand") == 0.03 and cw.get("edge_expand_min") == 0.012:
        props["warp_style"] = "maijing_expand"
    elif cw.get("rebinarize") is True:
        props["warp_style"] = "kangxi_rebin"
    elif cw.get("det_warp") is False:
        props["warp_style"] = "dianben_nodet"

    # band_guard
    if cb.get("stroke_guard_rows") == 0.5:
        props["band_guard"] = "dianben_solid"
    elif cb.get("stroke_guard_inner_ink") == 0.1:
        props["band_guard"] = "quanshanggu_inner"

    # jiazhu_style
    if (
        rs.get("jiazhu_single_head") is True
        and rs.get("jiazhu_span_t") == 0.82
        and rs.get("jiazhu_dense_rows") is True
        and rs.get("nested_pair_gate") == 0.5
        and rs.get("nested_note_split") is True
    ):
        props["jiazhu_style"] = "maijing_dense"
    elif (
        rs.get("jiazhu_single_head") is True
        and rs.get("jiazhu_half_a") is True
        and rs.get("jiazhu_edge_trim") == 0.15
    ):
        props["jiazhu_style"] = "qtw_halftone"
    elif rs.get("jiazhu_single_head") is True and rs.get("jiazhu_half_a") is True:
        props["jiazhu_style"] = "qtw"
    elif rs.get("jiazhu_pair_check") is False:
        props["jiazhu_style"] = "no_pair_check"

    # layout_prior_mode
    if (
        rs.get("layout_tail_empty") is False
        and rs.get("page_map_expect") is False
        and rs.get("layout_off_always") is True
        and rs.get("layout_off_tol") == 1
        and rs.get("body_slots_tol") == 1.0
        and rs.get("frame_edge_near") == 0.3
    ):
        props["layout_prior_mode"] = "qtw_lenient"
    elif (
        rs.get("frame_edge_near") == 0.35
        and rs.get("body_slots_tol") == -100
        and rs.get("head_frag_fold") == 0.3
    ):
        props["layout_prior_mode"] = "quanshanggu_loose"
    elif rs.get("page_map") == "pins" and rs.get("page_map_pins") == "page_pins.jsonl":
        props["layout_prior_mode"] = "pins"
    elif rs.get("page_map") == "strict":
        props["layout_prior_mode"] = "strict"
    elif rs.get("use_dzg_runs_spec") is True:
        props["layout_prior_mode"] = "wyg_runs_spec"
    elif "cut_blob_settle" in rs and rs.get("cut_blob_settle") == 0 and not isinstance(rs.get("cut_blob_settle"), bool):
        props["layout_prior_mode"] = "dianben_body"

    # gate_profile
    qhc = cg.get("quality_hold_cell")
    if (
        qhc == 0.8
        and cg.get("seam_mask", True) is True
        and cg.get("cell_quality") == "cellq_v2"
    ):
        props["gate_profile"] = "hold_08"
    elif (
        qhc == 0
        and not isinstance(qhc, bool)
        and cg.get("seam_mask", True) is True
        and cg.get("cell_quality") == "cellq_v2"
    ):
        props["gate_profile"] = "score_only"
    elif (
        cg.get("cut_inward_gap_exempt") is False
        and cg.get("cut_inward_gap_blob") is False
    ):
        props["gate_profile"] = "dianben"
    elif (
        cg.get("tall_cell_ratio") == 1.25
        and cg.get("split_pair_ratio") == 0.6
        and cg.get("side_clip_min") == 0.3
    ):
        props["gate_profile"] = "qtw_batch"

    # has_patch_line
    if "patch_line_erase" in cs and sp._same_param_value(cs.get("patch_line_erase"), {}):
        props["has_patch_line"] = True

    # roster_profile
    if (
        rs.get("roster_seal_despeckle") == 6
        and rs.get("roster_seal_trim_extra") == 4
        and rs.get("roster_top_dash") is True
    ):
        props["roster_profile"] = "shiji"
    elif rs.get("roster_glyph_refine") is True:
        props["roster_profile"] = "maijing_refine"
    elif rs.get("roster_em") == 135:
        props["roster_profile"] = "hanshu_em"
    elif rs.get("roster_em") == 118:
        props["roster_profile"] = "sanguozhi_em"

    # boundary_net_profile
    if (
        rs.get("boundary_net") == "boundary_net_shiji_v1"
        and rs.get("boundary_net_p") == 0.05
        and rs.get("boundary_net_swap") == 2
    ):
        props["boundary_net_profile"] = "shiji_v1"
    elif rs.get("boundary_net") == "boundary_net_shiji_v1":
        props["boundary_net_profile"] = "maijing_v1"

    # alt_cells_mode
    if (
        rs.get("cut_judge_scale") == 0.7
        and rs.get("adopt_rel") == 0.15
        and rs.get("alt_cells_first") is True
    ):
        props["alt_cells_mode"] = "maijing"

    # period_policy
    if sp._same_param_value(geo.get("period_prior_tol_kinds"), ["body"]):
        props["period_policy"] = "body_only"

    return sp.load_seg_properties(props)


def _compute_step_hashes(
    effective_cv2: Mapping[str, Mapping[str, Any]],
    steps_reg: Mapping[str, Any],
) -> tuple[dict[str, str], dict[str, str]]:
    """Compute real `engine.params_hash` for each CV2 step via its Pydantic Params model."""
    hashes: dict[str, str] = {}
    errors: dict[str, str] = {}
    for sid in CV2_STEPS:
        step = steps_reg.get(sid)
        if step is None:
            errors[sid] = f"missing step {sid}"
            continue
        kv = dict(effective_cv2.get(sid) or {})
        try:
            model = step.spec.params(**kv)
            hashes[sid] = params_hash(model, step.spec.soft_params, step.spec.path_params)
        except Exception as e:  # pragma: no cover - surfaced explicitly in report
            errors[sid] = f"{type(e).__name__}: {str(e)[:160]}"
    return hashes, errors


def _build_merged_layer_from_yaml(book_yaml: Path) -> tuple[dict[str, Any], list[str], dict[str, dict[str, Any]]]:
    """Merge `group < book_defaults < book.yaml` without failing on stale retired values."""
    warnings: list[str] = []
    try:
        raw_layers = bc.layers(book_yaml, apply_override=False)
    except bc.BookConfigError as e:
        warnings.append(str(e))
        data = yaml.safe_load(book_yaml.read_text(encoding="utf-8")) or {}
        raw_layers = [(book_yaml.name, data if isinstance(data, dict) else {})]

    merged: dict[str, Any] = {}
    merged_params: dict[str, dict[str, Any]] = {}
    merged_sp: dict[str, Any] = {}
    all_dropped: list[str] = []
    all_conflicts: dict[str, dict[str, Any]] = {}

    for name, layer in raw_layers:
        if not isinstance(layer, Mapping):
            continue
        folded_layer = fold_page_kinds(name, dict(layer))
        if folded_layer.get("seg_properties"):
            merged_sp = bc.merge(merged_sp, dict(folded_layer["seg_properties"]))
        raw_ps = folded_layer.get("params") or {}
        if isinstance(raw_ps, Mapping):
            rehomed = rehome_params({k: dict(v) for k, v in raw_ps.items() if isinstance(v, Mapping)})
            cv2_only = _filter_cv2_params(rehomed)
            active, dropped, conflicts = _strip_retired_tracking(cv2_only)
            all_dropped.extend(dropped)
            for ck, cv in conflicts.items():
                all_conflicts[ck] = cv
            for sid, kv in cv2_only.items():
                # Preserve explicit null overrides across layers when stripping matching retired keys
                if sid in active:
                    dst = merged_params.setdefault(sid, {})
                    for k, v in active[sid].items():
                        dst[k] = copy.deepcopy(v)
                for k, v in kv.items():
                    if v is None and f"{sid}.{k}" not in rp.RETIRED:
                        if sid in merged_params:
                            merged_params[sid].pop(k, None)
                            if not merged_params[sid]:
                                merged_params.pop(sid, None)
        merged = bc.merge(merged, {k: v for k, v in folded_layer.items() if k != "params"})

    if merged_sp:
        merged["seg_properties"] = sp.load_seg_properties(merged_sp)
    book_id = str(merged.get("id") or book_yaml.stem)
    merged["params"] = merged_params
    merged = bc.expand_book_placeholders(merged, book_id)
    if warnings:
        merged["_audit_warnings"] = warnings
    return merged, sorted(set(all_dropped)), dict(sorted(all_conflicts.items()))


def _build_merged_layer_from_dict(
    book_id: str,
    raw: Mapping[str, Any],
) -> tuple[dict[str, Any], list[str], dict[str, dict[str, Any]]]:
    """Normalize a book config dict (from `--config-json` or programmatic tests)."""
    folded = fold_page_kinds(book_id, dict(raw))
    raw_ps = folded.get("params") or {}
    rehomed = rehome_params(
        {k: dict(v) for k, v in raw_ps.items() if isinstance(v, Mapping)}
    ) if isinstance(raw_ps, Mapping) else {}
    cv2_only = _filter_cv2_params(rehomed)
    active, dropped, conflicts = _strip_retired_tracking(cv2_only)
    merged = {k: copy.deepcopy(v) for k, v in folded.items() if k != "params"}
    merged["params"] = active
    merged = bc.expand_book_placeholders(merged, str(merged.get("id") or book_id))
    return merged, dropped, conflicts


def audit_book_config(
    book_id: str,
    merged_cfg: Mapping[str, Any],
    *,
    props_override: Mapping[str, Any] | None = None,
    retired_dropped: list[str] | None = None,
    retired_conflicts: dict[str, dict[str, Any]] | None = None,
    steps_reg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit a single normalized book config against `seg_properties`."""
    if steps_reg is None:
        steps_reg = _ensure_steps_loaded()

    explicit_cv2 = _filter_cv2_params(merged_cfg.get("params"))
    impl_defaults = _load_impl_defaults(merged_cfg)

    book_title = str(merged_cfg.get("title") or merged_cfg.get("book_title") or "")
    rs = explicit_cv2.get("row_segment") or {}
    has_roster = bool(rs.get("roster_pages") or rs.get("roster_cols"))

    if props_override is not None:
        props = sp.load_seg_properties(props_override)
        props_source = "cli"
    else:
        props = auto_suggest_properties(merged_cfg, explicit_cv2)
        props_source = "auto"

    # Compare explicit CV2 keys (and impl defaults if `rhythm=free`? No: measure explicit YAML keys honestly)
    diff = sp.diff_explicit_vs_properties(
        props,
        explicit_cv2,
        book_title=book_title,
        has_roster=has_roster,
        filter_retired=True,
    )

    residual_cv2 = _remove_redundant_keys(explicit_cv2, diff["redundant"])
    # Original effective CV2 params vs migrated effective CV2 params
    orig_effective = _merge_param_layers(impl_defaults, explicit_cv2)
    migrated_raw = sp.merge_into_params(
        residual_cv2,
        props,
        book_title=book_title,
        has_roster=has_roster,
        filter_retired=True,
    )
    migrated_effective = _merge_param_layers(impl_defaults, migrated_raw)

    orig_hashes, orig_errors = _compute_step_hashes(orig_effective, steps_reg)
    mig_hashes, mig_errors = _compute_step_hashes(migrated_effective, steps_reg)

    hash_diffs: dict[str, dict[str, str]] = {}
    for sid in CV2_STEPS:
        if sid in orig_hashes and sid in mig_hashes and orig_hashes[sid] != mig_hashes[sid]:
            hash_diffs[sid] = {"before": orig_hashes[sid], "after": mig_hashes[sid]}

    # Track whether property_only keys exist in step defaults with equal value vs actually change effective hash
    before_keys = _count_params_keys(explicit_cv2)
    after_keys = _count_params_keys(residual_cv2)
    before_lines = _count_yaml_lines(explicit_cv2)
    after_lines = _count_yaml_lines(residual_cv2)

    # Also detect if any property_only key actually came from `impl_defaults` (e.g. `free` defaults.yaml)
    impl_default_matches: list[str] = []
    for full, pv in diff["property_only"].items():
        sid, _, k = full.partition(".")
        if k in (impl_defaults.get(sid) or {}) and sp._same_param_value(impl_defaults[sid][k], pv):
            impl_default_matches.append(full)

    rec: dict[str, Any] = {
        "book_id": book_id,
        "props_source": props_source,
        "seg_properties": props,
        "has_roster": has_roster,
        "before_keys": before_keys,
        "after_keys": after_keys,
        "before_lines": before_lines,
        "after_lines": after_lines,
        "redundant": diff["redundant"],
        "overridden": diff["overridden"],
        "property_only": diff["property_only"],
        "property_only_in_impl_defaults": sorted(impl_default_matches),
        "hash_diffs": hash_diffs,
        "step_errors": {
            "before": orig_errors,
            "after": mig_errors,
        },
        "retired_dropped": list(retired_dropped or []),
        "retired_conflicts": dict(retired_conflicts or {}),
    }
    if merged_cfg.get("_audit_warnings"):
        rec["warnings"] = list(merged_cfg["_audit_warnings"])
    return rec


def _parse_properties_arg(raw: str | None) -> dict[str, Any] | None:
    if raw is None or raw.strip() == "" or raw.strip().lower() == "auto":
        return None
    candidate = Path(raw)
    text = candidate.read_text(encoding="utf-8") if candidate.is_file() else raw
    parsed = yaml.safe_load(text)
    if parsed is None:
        return {}
    if not isinstance(parsed, Mapping):
        raise ValueError(f"--properties must decode to a mapping (JSON/YAML object), got {type(parsed).__name__}")
    return sp.load_seg_properties(parsed)


def _discover_inputs(
    workspace: Path | None,
    books_yaml: Path | None,
    config_json: Path | None,
) -> tuple[str, list[tuple[str, str, Path]]]:
    """Return `(label, [(book_id, kind, path), ...])` using relative labels only."""
    items: list[tuple[str, str, Path]] = []
    if workspace is not None:
        books_dir = workspace / "books"
        if not books_dir.is_dir():
            raise FileNotFoundError(f"Workspace missing books/ directory: {workspace.name}")
        for p in sorted(books_dir.glob("*.yaml")) + sorted(books_dir.glob("*.yml")):
            items.append((p.stem, "yaml", p))
        return workspace.name, items
    if books_yaml is not None:
        if books_yaml.is_file():
            return books_yaml.name, [(books_yaml.stem, "yaml", books_yaml)]
        if books_yaml.is_dir():
            for p in sorted(books_yaml.glob("*.yaml")) + sorted(books_yaml.glob("*.yml")):
                items.append((p.stem, "yaml", p))
            return books_yaml.name, items
        raise FileNotFoundError(f"--books-yaml path not found: {books_yaml.name}")
    if config_json is not None:
        if config_json.is_file():
            return config_json.name, [(config_json.stem, "json", config_json)]
        if config_json.is_dir():
            for p in sorted(config_json.glob("*.json")):
                items.append((p.stem, "json", p))
            return config_json.name, items
        raise FileNotFoundError(f"--config-json path not found: {config_json.name}")
    raise ValueError("Provide a workspace directory, --books-yaml, or --config-json")


def audit_target(
    *,
    workspace: Path | None = None,
    books_yaml: Path | None = None,
    config_json: Path | None = None,
    props_override: Mapping[str, Any] | None = None,
    data_home: Path | None = None,
) -> dict[str, Any]:
    """Audit all books in a workspace / books-yaml / config-json target."""
    old_dh = os.environ.get("GUJI_DATA_HOME")
    if data_home is not None:
        os.environ["GUJI_DATA_HOME"] = str(data_home)
    try:
        label, items = _discover_inputs(workspace, books_yaml, config_json)
        steps_reg = _ensure_steps_loaded()
        books: list[dict[str, Any]] = []
        for book_id, kind, path in items:
            if kind == "yaml":
                merged, dropped, conflicts = _build_merged_layer_from_yaml(path)
            else:
                raw = json.loads(path.read_text(encoding="utf-8"))
                merged, dropped, conflicts = _build_merged_layer_from_dict(book_id, raw)
            books.append(
                audit_book_config(
                    book_id,
                    merged,
                    props_override=props_override,
                    retired_dropped=dropped,
                    retired_conflicts=conflicts,
                    steps_reg=steps_reg,
                )
            )
    finally:
        if data_home is not None:
            if old_dh is None:
                os.environ.pop("GUJI_DATA_HOME", None)
            else:
                os.environ["GUJI_DATA_HOME"] = old_dh

    before_keys = sum(b["before_keys"] for b in books)
    after_keys = sum(b["after_keys"] for b in books)
    before_lines = sum(b["before_lines"] for b in books)
    after_lines = sum(b["after_lines"] for b in books)
    redundant_total = sum(len(b["redundant"]) for b in books)
    overridden_total = sum(len(b["overridden"]) for b in books)
    property_only_total = sum(len(b["property_only"]) for b in books)
    property_only_impl_total = sum(len(b["property_only_in_impl_defaults"]) for b in books)
    hash_diff_steps = sum(len(b["hash_diffs"]) for b in books)
    hash_diff_books = sum(1 for b in books if b["hash_diffs"])
    step_error_books = sum(1 for b in books if b["step_errors"]["before"] or b["step_errors"]["after"])
    retired_dropped_total = sum(len(b["retired_dropped"]) for b in books)
    retired_conflict_total = sum(len(b["retired_conflicts"]) for b in books)

    red_counter: Counter[str] = Counter()
    ovr_counter: Counter[str] = Counter()
    po_counter: Counter[str] = Counter()
    hdiff_counter: Counter[str] = Counter()
    prop_profiles: Counter[str] = Counter()
    for b in books:
        red_counter.update(b["redundant"].keys())
        ovr_counter.update(b["overridden"].keys())
        po_counter.update(b["property_only"].keys())
        hdiff_counter.update(b["hash_diffs"].keys())
        prop_profiles[json.dumps(b["seg_properties"], sort_keys=True, ensure_ascii=False)] += 1

    key_red_pct = round(100.0 * (before_keys - after_keys) / before_keys, 2) if before_keys else 0.0
    line_red_pct = round(100.0 * (before_lines - after_lines) / before_lines, 2) if before_lines else 0.0

    fg_counts = {name: len(pairs) for name, pairs in sp.FIELD_GROUPS.items()}
    fg_total = sum(fg_counts.values())
    fg_props = fg_counts.get("properties", 0)
    fg_pct = round(100.0 * fg_props / fg_total, 2) if fg_total else 0.0

    return {
        "target": label,
        "properties_mode": "cli" if props_override is not None else "auto",
        "properties_override": dict(props_override) if props_override is not None else None,
        "field_groups": {
            "total_live_fields": fg_total,
            "property_coverage_pct": fg_pct,
            "counts": fg_counts,
        },
        "summary": {
            "books": len(books),
            "before_keys": before_keys,
            "after_keys": after_keys,
            "key_reduction_pct": key_red_pct,
            "before_lines": before_lines,
            "after_lines": after_lines,
            "line_reduction_pct": line_red_pct,
            "redundant": redundant_total,
            "overridden": overridden_total,
            "property_only": property_only_total,
            "property_only_in_impl_defaults": property_only_impl_total,
            "hash_diff_books": hash_diff_books,
            "hash_diff_steps": hash_diff_steps,
            "step_error_books": step_error_books,
            "retired_dropped": retired_dropped_total,
            "retired_conflicts": retired_conflict_total,
        },
        "property_profiles": dict(prop_profiles.most_common()),
        "top_redundant": dict(red_counter.most_common(30)),
        "top_overridden": dict(ovr_counter.most_common(30)),
        "top_property_only": dict(po_counter.most_common(30)),
        "hash_diff_by_step": dict(hdiff_counter.most_common()),
        "books": books,
    }


def _format_text_report(report: Mapping[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"Target: {report['target']} ({s['books']} books, properties={report['properties_mode']})",
        f"  CV2 keys:  {s['before_keys']} -> {s['after_keys']} ({s['key_reduction_pct']:.2f}% reduction)",
        f"  YAML lines:{s['before_lines']} -> {s['after_lines']} ({s['line_reduction_pct']:.2f}% reduction)",
        f"  redundant: {s['redundant']} | overridden: {s['overridden']} | property_only: {s['property_only']}"
        + (
            f" (of which {s['property_only_in_impl_defaults']} match impl defaults)"
            if s["property_only_in_impl_defaults"]
            else ""
        ),
        f"  hash_diffs: {s['hash_diff_books']} books / {s['hash_diff_steps']} step-instances"
        + (f" | step_errors: {s['step_error_books']} books" if s["step_error_books"] else ""),
        f"  retired_dropped: {s['retired_dropped']} | retired_conflicts: {s['retired_conflicts']}",
    ]
    fg = report.get("field_groups")
    if fg:
        c = fg["counts"]
        lines.append(
            f"  Field groups ({fg['total_live_fields']} live CV2 fields, "
            f"properties={c['properties']}/{fg['total_live_fields']} [{fg['property_coverage_pct']:.1f}%]): "
            + ", ".join(f"{k}={v}" for k, v in c.items())
        )
    if report["property_profiles"]:
        lines.append("  Property profiles:")
        for prof, cnt in list(report["property_profiles"].items())[:5]:
            lines.append(f"    {cnt:>4}x {prof}")
    if report["hash_diff_by_step"]:
        lines.append("  Hash diffs by step: " + ", ".join(f"{k}={v}" for k, v in report["hash_diff_by_step"].items()))
    if report["top_overridden"]:
        lines.append("  Top overridden: " + ", ".join(f"{k}={v}" for k, v in list(report["top_overridden"].items())[:8]))
    if report["top_property_only"]:
        lines.append(
            "  Top property_only: " + ", ".join(f"{k}={v}" for k, v in list(report["top_property_only"].items())[:8])
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only audit CLI comparing explicit CV2 params vs seg_properties with exact params_hash parity."
    )
    ap.add_argument("workspace", nargs="?", type=Path, help="Workspace directory containing books/*.yaml")
    ap.add_argument("--books-yaml", type=Path, help="Single book YAML file or directory of book YAMLs")
    ap.add_argument("--config-json", type=Path, help="Single JSON config snapshot or directory of JSON configs")
    ap.add_argument("--data-home", type=Path, help="GUJI_DATA_HOME path for .borrowed/group-* layers")
    ap.add_argument(
        "--properties",
        help="JSON/YAML mapping (or path to file), or 'auto' (default) to auto-suggest per book",
    )
    ap.add_argument("--json-out", type=Path, help="Write full structured JSON audit report to this path")
    ap.add_argument("--quiet", action="store_true", help="Suppress human-readable stdout summary")
    args = ap.parse_args(argv)

    modes = sum(x is not None for x in (args.workspace, args.books_yaml, args.config_json))
    if modes != 1:
        ap.error("Specify exactly one of: workspace, --books-yaml, or --config-json")

    props = _parse_properties_arg(args.properties)
    report = audit_target(
        workspace=args.workspace,
        books_yaml=args.books_yaml,
        config_json=args.config_json,
        props_override=props,
        data_home=args.data_home,
    )

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.quiet:
        print(_format_text_report(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
