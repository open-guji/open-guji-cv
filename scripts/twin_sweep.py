# -*- coding: utf-8 -*-
"""Read-only pre-4a lexical twin disambiguation sweep CLI & reusable API (U10).

Scans `book-text` `.char.json` files (matching `Book/v/k/0/.../default/{NNN}.char.json`
and `{NNN}.json` volume snapshots with the same `pages -> columns -> cells` schema)
against deterministic lexical disambiguation rules with explicit positive contexts,
negative/protected exceptions, and never-touch woodblock variants.

Never modifies input files; emits a review/audit manifest only.

Usage:
    python scripts/twin_sweep.py <path> [<path> ...] [--tier auto_safe|all]
        [--rules <path>] [--context <N>] [--json]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RULES_PATH = _REPO_ROOT / "config" / "dicts" / "twin_rules.json"
VALID_TIERS = ("auto_safe", "suggest_only")


@dataclass(frozen=True)
class CompiledRule:
    id: str
    old_char: str
    new_char: str
    pattern: str
    offset: int
    tier: str
    category: str
    note: str
    regex: re.Pattern[str]
    protect_regexes: tuple[re.Pattern[str], ...]
    protect_patterns: tuple[str, ...]


@dataclass(frozen=True)
class RuleSet:
    version: str
    schema: str
    rules: tuple[CompiledRule, ...]
    protected_variants: frozenset[str]
    volume_majority_warnings: tuple[dict[str, Any], ...]


def load_rules(path: str | Path | None = None) -> RuleSet:
    """Load and compile twin disambiguation rules from JSON."""
    rules_path = Path(path) if path is not None else DEFAULT_RULES_PATH
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "rules" not in data:
        raise ValueError(f"Invalid rules file format: {rules_path}")

    protected_variants = frozenset(str(c) for c in data.get("protected_variants", []))
    compiled: list[CompiledRule] = []
    seen_ids: set[str] = set()
    for raw in data["rules"]:
        rid = str(raw["id"])
        if rid in seen_ids:
            raise ValueError(f"Duplicate rule id: {rid}")
        seen_ids.add(rid)
        tier = str(raw.get("tier", "suggest_only"))
        if tier not in VALID_TIERS:
            raise ValueError(f"Invalid tier {tier!r} in rule {rid}")
        old_char = str(raw["old_char"])
        new_char = str(raw["new_char"])
        offset = int(raw["offset"])
        if offset < 0:
            raise ValueError(f"Negative offset {offset} in rule {rid}")
        pat = str(raw["pattern"])
        prot_pats = tuple(str(p) for p in raw.get("protect_patterns", []))
        compiled.append(
            CompiledRule(
                id=rid,
                old_char=old_char,
                new_char=new_char,
                pattern=pat,
                offset=offset,
                tier=tier,
                category=str(raw.get("category", "")),
                note=str(raw.get("note", "")),
                regex=re.compile(pat),
                protect_regexes=tuple(re.compile(p) for p in prot_pats),
                protect_patterns=prot_pats,
            )
        )

    vol_warnings = tuple(dict(w) for w in data.get("volume_majority_warnings", []))
    return RuleSet(
        version=str(data.get("version", "")),
        schema=str(data.get("schema", "")),
        rules=tuple(compiled),
        protected_variants=protected_variants,
        volume_majority_warnings=vol_warnings,
    )


def is_protected_variant(ch: str, ruleset: RuleSet) -> bool:
    """Return True if character is in the protected woodblock variants list."""
    return ch in ruleset.protected_variants


def _vol_from_doc_and_path(doc: dict[str, Any], path: Path | None) -> str:
    vol = doc.get("volume")
    if isinstance(vol, int):
        return f"{vol:03d}"
    if isinstance(vol, str) and vol.strip():
        s = vol.strip()
        return f"{int(s):03d}" if s.isdigit() else s
    if path is not None:
        name = path.name
        for suffix in (".char.json", ".json"):
            if name.endswith(suffix):
                stem = name[: -len(suffix)]
                return f"{int(stem):03d}" if stem.isdigit() else stem
        return path.stem
    return ""


def _extract_cells(doc: dict[str, Any]) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for page in doc.get("pages", []) or ():
        if not isinstance(page, dict):
            continue
        for col in page.get("columns", []) or ():
            if not isinstance(col, dict):
                continue
            for cell in col.get("cells", []) or ():
                if isinstance(cell, dict):
                    cells.append(cell)
    return cells


def _protected_positions(text: str, protect_regexes: tuple[re.Pattern[str], ...]) -> set[int]:
    if not protect_regexes:
        return set()
    blocked: set[int] = set()
    for rx in protect_regexes:
        for m in rx.finditer(text):
            blocked.update(range(m.start(), m.end()))
    return blocked


def _build_context_window(text: str, start: int, end: int, radius: int) -> str:
    left = text[max(0, start - radius) : start]
    mid = text[start:end]
    right = text[end : end + radius]
    return f"{left}【{mid}】{right}"


def _vol_majority_warnings(
    text: str, vol: str, ruleset: RuleSet
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    for spec in ruleset.volume_majority_warnings:
        chars = [str(c) for c in spec.get("chars", [])]
        counts = {c: text.count(c) for c in chars}
        nonzero = {c: n for c, n in counts.items() if n > 0}
        if len(nonzero) >= 2:
            majority_char, majority_count = max(counts.items(), key=lambda kv: kv[1])
            warnings.append(
                {
                    "id": str(spec.get("id", "vol_majority")),
                    "vol": vol,
                    "counts": counts,
                    "majority": majority_char,
                    "majority_count": majority_count,
                    "minority_total": sum(counts.values()) - majority_count,
                    "note": str(spec.get("note", "")),
                }
            )
    return warnings


def scan_cells(
    cells: list[dict[str, Any]],
    ruleset: RuleSet,
    *,
    vol: str = "",
    tier_filter: str = "all",
    context_radius: int = 6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan an ordered list of `char.json` cell dicts against `ruleset`.

    Returns `(hits, vol_majority_warnings)`. Never mutates `cells`.
    """
    if tier_filter not in ("all", "auto_safe"):
        raise ValueError(f"Unsupported tier_filter: {tier_filter!r}")

    chunks: list[str] = []
    char_to_cell: list[int] = []
    cell_spans: list[tuple[int, int]] = []
    cursor = 0
    for idx, cell in enumerate(cells):
        ch = str(cell.get("c") or "")
        chunks.append(ch)
        length = len(ch)
        cell_spans.append((cursor, cursor + length))
        if length:
            char_to_cell.extend([idx] * length)
        cursor += length
    text = "".join(chunks)

    # Deduplicate overlapping rule matches on the same (vol, cell, new_char):
    # prefer auto_safe over suggest_only, then longer pattern, then earlier rule order.
    best_by_key: dict[tuple[str, str, str], tuple[tuple[int, int, int], dict[str, Any]]] = {}
    prot_cache: dict[tuple[str, ...], set[int]] = {}

    for rule_order, rule in enumerate(ruleset.rules):
        if is_protected_variant(rule.old_char, ruleset):
            continue
        if tier_filter == "auto_safe" and rule.tier != "auto_safe":
            continue
        blocked: set[int] | None = None
        for m in rule.regex.finditer(text):
            pos = m.start() + rule.offset
            if pos < m.start() or pos >= m.end():
                continue
            if text[pos : pos + len(rule.old_char)] != rule.old_char:
                continue
            if blocked is None:
                if rule.protect_patterns in prot_cache:
                    blocked = prot_cache[rule.protect_patterns]
                else:
                    blocked = _protected_positions(text, rule.protect_regexes)
                    prot_cache[rule.protect_patterns] = blocked
            if pos in blocked:
                continue

            cell_idx = char_to_cell[pos]
            cell = cells[cell_idx]
            cell_char = str(cell.get("c") or "")
            if is_protected_variant(cell_char, ruleset) or cell_char != rule.old_char:
                continue

            c_start, c_end = cell_spans[cell_idx]
            hit = {
                "vol": vol,
                "cell": str(cell.get("a", "")),
                "u": cell.get("u"),
                "old_char": rule.old_char,
                "new_char": rule.new_char,
                "rule_id": rule.id,
                "tier": rule.tier,
                "category": rule.category,
                "context_window": _build_context_window(text, c_start, c_end, context_radius),
            }
            rank = (
                0 if rule.tier == "auto_safe" else 1,
                -(m.end() - m.start()),
                rule_order,
            )
            key = (vol, hit["cell"], rule.new_char)
            prev = best_by_key.get(key)
            if prev is None or rank < prev[0]:
                best_by_key[key] = (rank, hit)

    hits = sorted(
        (v[1] for v in best_by_key.values()),
        key=lambda h: (h["vol"], h["u"] if isinstance(h["u"], int) else -1, h["cell"], h["rule_id"]),
    )
    warnings = _vol_majority_warnings(text, vol, ruleset)
    return hits, warnings


def scan_vol_file(
    path: str | Path,
    ruleset: RuleSet,
    *,
    tier_filter: str = "all",
    context_radius: int = 6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read and scan a single `.char.json` (or `{NNN}.json`) volume file."""
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "pages" not in doc:
        return [], []
    vol = _vol_from_doc_and_path(doc, p)
    cells = _extract_cells(doc)
    return scan_cells(
        cells,
        ruleset,
        vol=vol,
        tier_filter=tier_filter,
        context_radius=context_radius,
    )


def _iter_char_files(paths: list[str | Path]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            char_jsons = sorted(p.rglob("*.char.json"))
            if char_jsons:
                found.extend(char_jsons)
            else:
                found.extend(
                    q for q in sorted(p.rglob("*.json"))
                    if q.name not in {"index.json"} and not q.name.endswith((".punct.json", ".entity.json"))
                )
        else:
            raise FileNotFoundError(f"Input path not found: {p}")
    return found


def scan_paths(
    paths: list[str | Path],
    ruleset: RuleSet,
    *,
    tier_filter: str = "all",
    context_radius: int = 6,
) -> dict[str, Any]:
    """Scan one or more files/directories and return structured report dict."""
    files = _iter_char_files(paths)
    all_hits: list[dict[str, Any]] = []
    all_warnings: list[dict[str, Any]] = []
    scanned = 0
    for f in files:
        hits, warnings = scan_vol_file(
            f,
            ruleset,
            tier_filter=tier_filter,
            context_radius=context_radius,
        )
        scanned += 1
        all_hits.extend(hits)
        all_warnings.extend(warnings)

    by_tier = collections.Counter(h["tier"] for h in all_hits)
    by_rule = collections.Counter(h["rule_id"] for h in all_hits)
    by_vol = collections.Counter(h["vol"] for h in all_hits)
    return {
        "rules_version": ruleset.version,
        "rules_schema": ruleset.schema,
        "tier_filter": tier_filter,
        "summary": {
            "files_scanned": scanned,
            "total": len(all_hits),
            "by_tier": dict(sorted(by_tier.items())),
            "by_rule": dict(by_rule.most_common()),
            "by_vol": dict(sorted(by_vol.items())),
            "vol_majority_warnings": len(all_warnings),
        },
        "hits": all_hits,
        "vol_majority_warnings": all_warnings,
    }


def format_report(report: dict[str, Any]) -> str:
    """Format scan report as human-readable text."""
    s = report["summary"]
    lines = [
        f"Twin Sweep (rules {report['rules_version']}, tier={report['tier_filter']})",
        f"Files scanned: {s['files_scanned']} | Total hits: {s['total']} | by_tier: {s['by_tier']} | vol_majority_warnings: {s['vol_majority_warnings']}",
    ]
    if s["by_rule"]:
        lines.append("By rule:")
        for rid, cnt in s["by_rule"].items():
            lines.append(f"  {rid}: {cnt}")
    for h in report["hits"]:
        lines.append(
            f"  [{h['tier']}] {h['vol']}:{h['cell']} (u={h['u']}) "
            f"{h['old_char']}→{h['new_char']} ({h['rule_id']}) {h['context_window']}"
        )
    if report["vol_majority_warnings"]:
        lines.append("Volume majority warnings:")
        for w in report["vol_majority_warnings"]:
            lines.append(
                f"  [warn] vol={w['vol']} {w['id']} counts={w['counts']} "
                f"majority={w['majority']} ({w['minority_total']} minority)"
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only pre-4a lexical twin disambiguation sweep (U10)."
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="book-text .char.json files or directories to scan (read-only).",
    )
    parser.add_argument(
        "--tier",
        choices=("auto_safe", "all"),
        default="all",
        help="Filter hits by tier (default: all).",
    )
    parser.add_argument(
        "--rules",
        default=None,
        help=f"Path to twin rules JSON (default: {DEFAULT_RULES_PATH}).",
    )
    parser.add_argument(
        "--context",
        type=int,
        default=6,
        help="Number of context characters on each side of the target cell (default: 6).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON manifest to stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ruleset = load_rules(args.rules)
    report = scan_paths(
        args.paths,
        ruleset,
        tier_filter=args.tier,
        context_radius=args.context,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
