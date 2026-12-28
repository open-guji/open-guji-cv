#!/usr/bin/env python3
"""Read-only audit CLI for CV3 `read_properties` migration, redundant defaults & retired keys.

Examples:
    # Audit a directory of book/group YAMLs (auto-suggest read_properties per file)
    python scripts/audit_read_properties.py --books-yaml /path/to/books

    # Audit a directory of workspace configs (e.g. config/book_defaults.yaml)
    python scripts/audit_read_properties.py /path/to/ws_root --json-out /tmp/read_audit.json

    # Audit a JSON config snapshot
    python scripts/audit_read_properties.py --config-json /path/to/configs.json

Strictly read-only: never modifies workspace files or central DB state.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from open_guji_cv.core import read_properties as rp
from open_guji_cv.core import retired_params as ret

#: Step 3 steps audited for `read_properties` migration and redundant defaults.
CV3_STEPS: tuple[str, ...] = (
    "glyph_match",
    "glyph_near",
    "glyph_candidate",
    "glyph_candidate_late",
    "glyph_final",
    "glyph_analyzer",
    "cell_traits",
    "glyph_vis",
    "glyph_ocr",
    "rare_candidates",
)
_CV3_SET = frozenset(CV3_STEPS)

#: Known Step 3 defaults explicitly written in historical D1 configs (35 files as of 2026-12-27).
KNOWN_STEP3_DEFAULTS: dict[str, dict[str, Any]] = {
    "glyph_match": {
        "knn_k": 15,
        "knn_per_char": 3,
        "knn_per_char_top": 10,
        "consensus_cov": 0.95,
        "consensus_margin": 0.05,
        "consensus_min_confirmed": 1,
        "consensus_count": "human",
        "consensus_family_guard": "",
        "near_shape": True,
    },
    "glyph_near": {
        "universal": True,
    },
    "glyph_candidate": {
        "enabled": True,
        "topk": 50,
        "fam_top": 5,
        "fam_after": 10,
        "ocr_fuse": 0.0,
        "font_rerank": "",
    },
    "glyph_analyzer": {
        "enabled": True,
    },
    "glyph_ocr": {
        "enabled": False,
    },
    "glyph_vis": {
        "enabled": False,
    },
}


def suggest_read_properties(cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Auto-suggest `read_properties` from existing book/group YAML fields."""
    props: dict[str, Any] = {}
    groups = cfg.get("groups") if isinstance(cfg.get("groups"), Mapping) else {}
    g_cfg = str(groups.get("config") or "")
    params = cfg.get("params") if isinstance(cfg.get("params"), Mapping) else {}
    gm = params.get("glyph_match") if isinstance(params.get("glyph_match"), Mapping) else {}
    go = params.get("glyph_ocr") if isinstance(params.get("glyph_ocr"), Mapping) else {}
    gc = params.get("glyph_candidate") if isinstance(params.get("glyph_candidate"), Mapping) else {}

    title = str(cfg.get("book_title") or cfg.get("title") or "")
    if g_cfg.startswith("wenyuange") or "文淵閣" in title or gm.get("guard_pairs") == ["司可", "奔弃", "市帀", "睢雎"]:
        props["carrier"] = "manuscript"

    os_val = gm.get("open_set")
    if isinstance(os_val, Mapping) and os_val.get("enforce") is True:
        props["taboo_strokes"] = True

    if go.get("enabled") is True or (isinstance(gc.get("ocr_fuse"), (int, float)) and gc["ocr_fuse"] > 0):
        props["is_dictionary"] = True

    return props


def _step3_params(cfg: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    raw = cfg.get("params") if isinstance(cfg.get("params"), Mapping) else {}
    return {
        sid: dict(kv)
        for sid, kv in raw.items()
        if sid in _CV3_SET and isinstance(kv, Mapping)
    }


def _find_retired(params: Mapping[str, Mapping[str, Any]]) -> tuple[list[str], list[str]]:
    dropped: list[str] = []
    conflicts: list[str] = []
    for sid, kv in sorted(params.items()):
        for pk, pv in sorted(kv.items()):
            key = f"{sid}.{pk}"
            r = ret.RETIRED.get(key)
            if r is None:
                continue
            if pv is None or (type(pv) is type(r.value) and pv == r.value):
                dropped.append(key)
            else:
                conflicts.append(f"{key}={pv!r} (retired value={r.value!r})")
    return dropped, conflicts


def _find_default_redundant(params: Mapping[str, Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    for sid, kv in sorted(params.items()):
        dflts = KNOWN_STEP3_DEFAULTS.get(sid) or {}
        for pk, pv in sorted(kv.items()):
            if pk in dflts and type(pv) is type(dflts[pk]) and pv == dflts[pk]:
                out.append(f"{sid}.{pk}={pv!r}")
    return out


def audit_config(name: str, cfg: Mapping[str, Any], explicit_props: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Audit a single config mapping for `read_properties`, redundant defaults & retired keys."""
    params = _step3_params(cfg)
    props = rp.load_read_properties(explicit_props) if explicit_props is not None else suggest_read_properties(cfg)
    diff = rp.diff_explicit_vs_properties(params, props)
    retired_dropped, retired_conflicts = _find_retired(params)
    default_redundant = _find_default_redundant(params)

    # Also compute keys that remain after dropping property-redundant, retired-matching, and default-redundant keys
    prop_red_set = {f"{s}.{k}" for s, k, _ in diff["redundant"]}
    ret_drop_set = set(retired_dropped)
    def_red_set = {x.split("=", 1)[0] for x in default_redundant}
    total_keys = sum(len(kv) for kv in params.values())
    removable = prop_red_set | ret_drop_set | def_red_set
    kept_keys = [
        f"{sid}.{pk}"
        for sid, kv in sorted(params.items())
        for pk in sorted(kv)
        if f"{sid}.{pk}" not in removable
    ]

    return {
        "name": name,
        "suggested_properties": props,
        "step3_keys_total": total_keys,
        "step3_keys_removable": len(removable),
        "step3_keys_kept": kept_keys,
        "property_redundant": [f"{s}.{k}" for s, k, _ in diff["redundant"]],
        "property_overridden": [f"{s}.{k}={v!r}" for s, k, v in diff["overridden"]],
        "property_only": [f"{s}.{k}={v!r}" for s, k, v in diff["property_only"]],
        "default_redundant": default_redundant,
        "retired_dropped": retired_dropped,
        "retired_conflicts": retired_conflicts,
    }


def _collect_yaml_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(root.rglob("*.yaml")):
        if any(part.startswith(".") for part in p.relative_to(root).parts):
            continue
        files.append(p)
    return files


def audit_configs(items: list[tuple[str, Mapping[str, Any]]], explicit_props: Mapping[str, Any] | None = None) -> dict[str, Any]:
    reports = [audit_config(name, cfg, explicit_props) for name, cfg in items]
    prop_counts: Counter[str] = Counter()
    def_counts: Counter[str] = Counter()
    ret_counts: Counter[str] = Counter()
    for r in reports:
        for k, v in r["suggested_properties"].items():
            prop_counts[f"{k}={v}"] += 1
        for x in r["default_redundant"]:
            def_counts[x] += 1
        for x in r["retired_dropped"] + r["retired_conflicts"]:
            ret_counts[x] += 1
    tot = sum(r["step3_keys_total"] for r in reports)
    rem = sum(r["step3_keys_removable"] for r in reports)
    return {
        "configs_audited": len(reports),
        "total_step3_keys": tot,
        "removable_step3_keys": rem,
        "reduction_pct": round(100.0 * rem / tot, 1) if tot else 0.0,
        "property_distribution": dict(sorted(prop_counts.items())),
        "default_redundant_counts": dict(def_counts.most_common()),
        "retired_counts": dict(ret_counts.most_common()),
        "conflicts": [
            {"name": r["name"], "conflicts": r["retired_conflicts"]}
            for r in reports
            if r["retired_conflicts"]
        ],
        "reports": reports,
    }


def _load_yaml_safe(path: Path) -> dict[str, Any] | None:
    try:
        obj = yaml.safe_load(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only CV3 read_properties & redundant defaults audit")
    ap.add_argument("ws_root", nargs="?", type=Path, help="Workspace root containing book/group YAMLs")
    ap.add_argument("--books-yaml", type=Path, help="Directory of book YAML files")
    ap.add_argument("--config-json", type=Path, help="JSON file mapping name -> config dict")
    ap.add_argument("--properties", default="auto", help="Explicit read_properties JSON or 'auto'")
    ap.add_argument("--json-out", type=Path, help="Optional output path for structured JSON report")
    args = ap.parse_args(argv)

    explicit_props = None if args.properties == "auto" else json.loads(args.properties)
    items: list[tuple[str, Mapping[str, Any]]] = []
    if args.config_json:
        obj = json.loads(args.config_json.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            items.extend((k, v) for k, v in sorted(obj.items()) if isinstance(v, Mapping))
    elif args.books_yaml or args.ws_root:
        root = args.books_yaml or args.ws_root
        assert root is not None
        for p in _collect_yaml_files(root):
            d = _load_yaml_safe(p)
            if d is not None:
                items.append((p.relative_to(root).as_posix(), d))
    else:
        ap.error("provide ws_root, --books-yaml, or --config-json")

    summary = audit_configs(items, explicit_props=explicit_props)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"Audited {summary['configs_audited']} configs: "
        f"{summary['total_step3_keys']} Step 3 keys, "
        f"{summary['removable_step3_keys']} removable ({summary['reduction_pct']}%)"
    )
    if summary["property_distribution"]:
        print("Properties:", summary["property_distribution"])
    if summary["default_redundant_counts"]:
        print("Top redundant defaults:")
        for k, v in list(summary["default_redundant_counts"].items())[:12]:
            print(f"  {k}: {v}")
    if summary["retired_counts"]:
        print("Retired keys found:")
        for k, v in list(summary["retired_counts"].items())[:12]:
            print(f"  {k}: {v}")
    if summary["conflicts"]:
        print(f"Retired conflicts: {len(summary['conflicts'])} configs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
