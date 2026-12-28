# -*- coding: utf-8 -*-
"""3a mixed-group coverage pre-flight check (U4).

Read-only CLI & reusable module that checks whether cells hitting active mixed groups
(from `open_guji_cv.groups.wenyi.active_mixed_groups`) have valid `3a` judgment records,
and flags missing runs (`missed_3a`) and unexplained abstentions (`abstain_unexplained`).

Usage:
    python scripts/check_3a_coverage.py --cells <path> [--traces <path>] [--book <name>]
        [--series <name>] [--vol <vol>] [--wenyi-config <path>] [--include-partial]
        [--core-groups g1,g2] [--include-closed] [--strict] [--json]

Inputs (`--cells` and optional `--traces`) accept JSON or JSONL files, or directories
containing `*.json` / `*.jsonl` files (including `pending/*.items.jsonl` event streams).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _load_active_mixed_groups():
    """Import `active_mixed_groups` from `open_guji_cv.groups.wenyi`.

    Falls back to loading `wenyi.py` directly if importing the `groups` package fails
    on optional heavy deps (e.g. `numpy`) in lightweight offline environments.
    """
    try:
        from open_guji_cv.groups.wenyi import active_mixed_groups
        return active_mixed_groups
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise
        wenyi_path = _REPO_ROOT / "open_guji_cv" / "groups" / "wenyi.py"
        spec = importlib.util.spec_from_file_location("open_guji_cv.groups.wenyi", wenyi_path)
        if spec is None or spec.loader is None:
            raise
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.active_mixed_groups


def _iter_input_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted(
            p for p in path.rglob("*")
            if p.is_file() and p.suffix in {".json", ".jsonl"}
        )
    raise FileNotFoundError(f"Input path not found: {path}")


def _extract_records_from_obj(obj: Any, default_vol: str) -> list[dict[str, Any]]:
    if isinstance(obj, list):
        return [dict(r, _default_vol=r.get("vol", default_vol)) for r in obj if isinstance(r, dict)]
    if not isinstance(obj, dict):
        return []
    # Page product format: {"columns": [{"col": ..., "chars": [...]}]} (optionally wrapped by step name)
    inner = obj
    if "columns" not in inner and len(inner) == 1:
        only = next(iter(inner.values()))
        if isinstance(only, dict) and "columns" in only:
            inner = only
    if "columns" in inner and isinstance(inner["columns"], list):
        out: list[dict[str, Any]] = []
        for col in inner["columns"]:
            for ch in (col or {}).get("chars") or ():
                if isinstance(ch, dict):
                    rec = dict(ch)
                    rec.setdefault("_default_vol", default_vol)
                    out.append(rec)
        return out
    if "cells" in obj and isinstance(obj["cells"], list):
        return [dict(r, _default_vol=r.get("vol", default_vol)) for r in obj["cells"] if isinstance(r, dict)]
    if "records" in obj and isinstance(obj["records"], list):
        return [dict(r, _default_vol=r.get("vol", default_vol)) for r in obj["records"] if isinstance(r, dict)]
    return [dict(obj, _default_vol=obj.get("vol", default_vol))]


def _vol_from_filename(path: Path) -> str:
    name = path.name
    if name.endswith(".items.jsonl"):
        return name.removesuffix(".items.jsonl")
    return path.stem


def _infer_vol(rec: dict[str, Any], cell_id: str | None) -> str:
    if rec.get("vol") is not None and str(rec["vol"]) != "":
        return str(rec["vol"])
    if cell_id and ":" in cell_id:
        parts = cell_id.split(":")
        # `<vol>:<page>:<col>:<slot>` or `<book>:<vol>:<page>:<col>:<slot>`
        if len(parts) >= 4:
            return str(parts[0] if len(parts) == 4 else parts[1])
    dv = rec.get("_default_vol")
    return str(dv) if dv else "unknown"


def _load_cells(path: Path, *, include_closed: bool = False) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for f in _iter_input_files(path):
        default_vol = _vol_from_filename(f)
        if f.name.endswith(".items.jsonl"):
            folded: dict[str, dict[str, Any]] = {}
            for line in f.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                item_id = r.get("id") or r.get("cell")
                if not item_id:
                    continue
                it = folded.setdefault(item_id, {"id": item_id, "cell": r.get("cell") or item_id, "doc": {}, "state": None})
                if r.get("cell"):
                    it["cell"] = r["cell"]
                if r.get("vol") is not None:
                    it["vol"] = r["vol"]
                it["doc"].update(r.get("doc") or {})
                if r.get("state"):
                    it["state"] = r["state"]
            for it in folded.values():
                if not include_closed and it["state"] is not None and it["state"] != "open":
                    continue
                doc = it["doc"]
                merged = dict(doc)
                merged["id"] = it["id"]
                merged["cell"] = it["cell"]
                merged.setdefault("vol", it.get("vol", default_vol))
                cells.append(merged)
        elif f.suffix == ".jsonl":
            for line in f.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj = json.loads(line)
                cells.extend(_extract_records_from_obj(obj, default_vol))
        else:
            obj = json.loads(f.read_text(encoding="utf-8"))
            cells.extend(_extract_records_from_obj(obj, default_vol))
    return cells


def _extract_trace_keys(rec: dict[str, Any]) -> list[str]:
    keys: list[str] = []
    payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
    target = rec.get("target") if isinstance(rec.get("target"), dict) else {}
    for k in (
        rec.get("cell"),
        rec.get("cell_id"),
        rec.get("id"),
        rec.get("key"),
        payload.get("cell"),
        target.get("key"),
    ):
        if k:
            ks = str(k)
            if ks not in keys:
                keys.append(ks)
    return keys


def _load_traces(path: Path | None) -> dict[str, list[dict[str, Any]]]:
    by_key: dict[str, list[dict[str, Any]]] = {}
    if path is None:
        return by_key
    for f in _iter_input_files(path):
        default_vol = _vol_from_filename(f)
        raw_records: list[dict[str, Any]] = []
        if f.suffix == ".jsonl":
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    raw_records.extend(_extract_records_from_obj(json.loads(line), default_vol))
        else:
            raw_records.extend(_extract_records_from_obj(json.loads(f.read_text(encoding="utf-8")), default_vol))
        for rec in raw_records:
            for k in _extract_trace_keys(rec):
                by_key.setdefault(k, []).append(rec)
    return by_key


def _candidate_chars(cands: Any) -> list[str]:
    out: list[str] = []
    if not cands:
        return out
    if isinstance(cands, str):
        return list(cands)
    for item in cands:
        if isinstance(item, str):
            out.extend(list(item))
        elif isinstance(item, (list, tuple)) and item and isinstance(item[0], str):
            out.append(item[0])
        elif isinstance(item, dict):
            ch = item.get("char") or item.get("c")
            if isinstance(ch, str):
                out.append(ch)
    return out


def _cell_chars(rec: dict[str, Any]) -> set[str]:
    chars: set[str] = set()
    for field in ("char", "ref", "align_char", "machine_char"):
        v = rec.get(field)
        if isinstance(v, str) and v:
            chars.add(v)
    txt = rec.get("text")
    if isinstance(txt, str):
        chars.update(txt)
    chars.update(_candidate_chars(rec.get("cands")))
    chars.update(_candidate_chars(rec.get("candidates")))
    return chars


def _matching_groups(rec: dict[str, Any], active_groups: dict[str, frozenset[str]]) -> list[str]:
    matched: set[str] = set()
    explicit = rec.get("group")
    if isinstance(explicit, dict):
        gid = explicit.get("id")
        if gid in active_groups:
            matched.add(gid)
    elif isinstance(explicit, str) and explicit in active_groups:
        matched.add(explicit)
    ev = rec.get("evidence")
    if isinstance(ev, dict) and isinstance(ev.get("group"), dict):
        gid = ev["group"].get("id")
        if gid in active_groups:
            matched.add(gid)
    cset = _cell_chars(rec)
    for gid, gchars in active_groups.items():
        if cset & gchars:
            matched.add(gid)
    return sorted(matched)


def _trace_has_reason(trace: dict[str, Any]) -> bool:
    for field in ("reason", "why", "abstain_reason", "note"):
        v = trace.get(field)
        if isinstance(v, str) and v.strip():
            return True
    for notes_field in ("ai_notes", "notes"):
        notes = trace.get(notes_field)
        if isinstance(notes, str) and notes.strip():
            return True
        if isinstance(notes, dict):
            for sub in ("line", "detail", "reason", "why"):
                v = notes.get(sub)
                if isinstance(v, str) and v.strip():
                    return True
    samples = trace.get("samples")
    if isinstance(samples, list):
        for s in samples:
            if isinstance(s, dict):
                v = s.get("why") or s.get("reason")
                if isinstance(v, str) and v.strip():
                    return True
    return False


def _trace_is_abstain(trace: dict[str, Any]) -> bool:
    for field in ("status", "verdict", "state", "decision", "result"):
        v = trace.get(field)
        if isinstance(v, str) and v.strip().lower() == "abstain":
            return True
    return False


def _evaluate_3a(rec: dict[str, Any], traces: list[dict[str, Any]]) -> tuple[bool, bool]:
    """Return `(ran_3a, abstain_unexplained)` for a single cell record and its traces."""
    # Unwrap wenyi event payloads if present
    effective: list[dict[str, Any]] = []
    for t in traces:
        if isinstance(t.get("payload"), dict):
            effective.append(t["payload"])
        else:
            effective.append(t)

    # Also inspect inline 3a record attached directly to cell dict
    inline = rec.get("3a") or rec.get("trace_3a") or rec.get("judgment_3a")
    if isinstance(inline, dict):
        effective.append(inline)
    elif isinstance(inline, list):
        effective.extend(x for x in inline if isinstance(x, dict))

    # Inline run_count without separate trace object
    inline_run_count = rec.get("run_count")
    if inline_run_count is None:
        inline_run_count = rec.get("3a_run_count")

    if not effective:
        if inline_run_count is not None:
            ran = int(inline_run_count) > 0
            abstain = _trace_is_abstain(rec)
            return ran, (ran and abstain and not _trace_has_reason(rec))
        return False, False

    ran = False
    abstain_unexplained = False
    for t in effective:
        rc = t.get("run_count")
        if rc is None:
            has_judgment = any(
                t.get(k) not in (None, "")
                for k in ("status", "verdict", "state", "decision", "result", "char", "samples", "candidates")
            )
            if has_judgment:
                ran = True
        else:
            if int(rc) > 0:
                ran = True
        if (rc is None or int(rc) > 0) and _trace_is_abstain(t) and not _trace_has_reason(t):
            abstain_unexplained = True

    return ran, abstain_unexplained


def _blank_counts() -> dict[str, int]:
    return {
        "total_hits": 0,
        "ran_3a": 0,
        "missed_3a": 0,
        "abstain_unexplained": 0,
    }


def _bump(bucket: dict[str, int], *, ran: bool, abstain_unexplained: bool) -> None:
    bucket["total_hits"] += 1
    if ran:
        bucket["ran_3a"] += 1
    else:
        bucket["missed_3a"] += 1
    if abstain_unexplained:
        bucket["abstain_unexplained"] += 1


def check_3a_coverage(
    cells: list[dict[str, Any]],
    traces_by_cell: dict[str, list[dict[str, Any]]] | None = None,
    *,
    book: str | None = None,
    series: str | None = None,
    vol: str | None = None,
    wenyi_config: str | Path | None = None,
    include_partial: bool = False,
    active_groups: dict[str, frozenset[str]] | None = None,
    core_groups: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """Compute per-group and per-volume 3a mixed-group coverage metrics."""
    if active_groups is None:
        fn = _load_active_mixed_groups()
        active_groups = fn(book=book, series=series, vol=vol, path=wenyi_config, include_partial=include_partial)
    core = set(core_groups) if core_groups is not None else set(active_groups)
    traces_by_cell = traces_by_cell or {}

    totals = _blank_counts()
    by_group: dict[str, dict[str, int]] = {g: _blank_counts() for g in sorted(active_groups)}
    by_vol: dict[str, dict[str, int]] = {}
    missed_examples: list[dict[str, Any]] = []
    abstain_examples: list[dict[str, Any]] = []

    for rec in cells:
        groups = _matching_groups(rec, active_groups)
        if not groups:
            continue
        cid = str(rec.get("cell") or rec.get("id") or "")
        alt_id = str(rec.get("id") or "")
        rec_traces: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for k in (cid, alt_id):
            if k and k in traces_by_cell:
                for t in traces_by_cell[k]:
                    if id(t) not in seen_ids:
                        seen_ids.add(id(t))
                        rec_traces.append(t)
        ran, abstain_unexplained = _evaluate_3a(rec, rec_traces)
        vkey = _infer_vol(rec, cid or alt_id)

        _bump(totals, ran=ran, abstain_unexplained=abstain_unexplained)
        vbucket = by_vol.setdefault(vkey, _blank_counts())
        _bump(vbucket, ran=ran, abstain_unexplained=abstain_unexplained)
        for g in groups:
            _bump(by_group[g], ran=ran, abstain_unexplained=abstain_unexplained)

        if not ran and len(missed_examples) < 20:
            missed_examples.append({"cell": cid or alt_id, "vol": vkey, "groups": groups})
        if abstain_unexplained and len(abstain_examples) < 20:
            abstain_examples.append({"cell": cid or alt_id, "vol": vkey, "groups": groups})

    strict_failed_groups = sorted(
        g for g in core if g in by_group and by_group[g]["missed_3a"] > 0
    )

    return {
        "book": book,
        "series": series,
        "vol": vol,
        "include_partial": include_partial,
        "active_groups": {g: "".join(sorted(cs)) for g, cs in sorted(active_groups.items())},
        "core_groups": sorted(core),
        **totals,
        "by_group": by_group,
        "by_vol": dict(sorted(by_vol.items())),
        "strict_failed_groups": strict_failed_groups,
        "missed_examples": missed_examples,
        "abstain_examples": abstain_examples,
    }


def _format_text(report: dict[str, Any]) -> str:
    lines = [
        f"3a coverage: total_hits={report['total_hits']} ran_3a={report['ran_3a']} "
        f"missed_3a={report['missed_3a']} abstain_unexplained={report['abstain_unexplained']}"
    ]
    lines.append("By group:")
    for g, c in report["by_group"].items():
        if c["total_hits"] == 0 and g not in report["core_groups"]:
            continue
        lines.append(
            f"  {g}: hits={c['total_hits']} ran={c['ran_3a']} "
            f"missed={c['missed_3a']} abstain_unexplained={c['abstain_unexplained']}"
        )
    lines.append("By volume:")
    for v, c in report["by_vol"].items():
        lines.append(
            f"  vol {v}: hits={c['total_hits']} ran={c['ran_3a']} "
            f"missed={c['missed_3a']} abstain_unexplained={c['abstain_unexplained']}"
        )
    if report["strict_failed_groups"]:
        lines.append(f"Strict gate failed groups: {', '.join(report['strict_failed_groups'])}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read-only 3a mixed-group coverage pre-flight check")
    ap.add_argument("--cells", required=True, help="JSON/JSONL file or directory of cells/pending items")
    ap.add_argument("--traces", help="Optional JSON/JSONL file or directory of 3a judgment traces")
    ap.add_argument("--book", help="Book name for wenyi override resolution")
    ap.add_argument("--series", help="Series name for wenyi override resolution")
    ap.add_argument("--vol", help="Volume id for wenyi override resolution")
    ap.add_argument("--wenyi-config", help="Optional override path to wenyi.json")
    ap.add_argument("--include-partial", action="store_true", help="Include partial groups (e.g. wm)")
    ap.add_argument("--core-groups", help="Comma-separated core group ids enforced by --strict")
    ap.add_argument("--include-closed", action="store_true", help="Include closed items when reading *.items.jsonl")
    ap.add_argument("--strict", action="store_true", help="Exit 1 when missed_3a > 0 for any core group")
    ap.add_argument("--json", action="store_true", help="Emit JSON report")
    a = ap.parse_args(argv)

    cells = _load_cells(Path(a.cells), include_closed=a.include_closed)
    traces = _load_traces(Path(a.traces)) if a.traces else {}
    core = {g.strip() for g in a.core_groups.split(",") if g.strip()} if a.core_groups else None
    report = check_3a_coverage(
        cells,
        traces,
        book=a.book,
        series=a.series,
        vol=a.vol,
        wenyi_config=a.wenyi_config,
        include_partial=a.include_partial,
        core_groups=core,
    )
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_format_text(report))
    if a.strict and report["strict_failed_groups"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
