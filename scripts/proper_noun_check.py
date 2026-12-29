# -*- coding: utf-8 -*-
"""Read-only proper-noun protection guard loader and rewrite checker (U15).

Loads `config/dicts/proper_noun_guards.json` (`proper_noun_guards/v1`) and checks:
- Occurrences of protected proper nouns in plain text or `.char.json` files.
- Whether a proposed rewrite or pending edit card (including `twin_sweep.py --json`
  and `rare_ngram_scan.py --json` records) conflicts with a protected proper noun.

Strictly read-only: never modifies input files.

Usage:
    python scripts/proper_noun_check.py --text "嗣吳王李祇奏" --pos 4 --old 祇 --new 祗
    python scripts/proper_noun_check.py --edits pending_hits.json --book qtw --json --strict
    python scripts/proper_noun_check.py --scan path/to/vol.char.json --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GUARDS_PATH = _REPO_ROOT / "config" / "dicts" / "proper_noun_guards.json"
EXPECTED_SCHEMA = "proper_noun_guards/v1"


@dataclass(frozen=True)
class CompiledGuard:
    id: str
    category: str
    canonical: str
    protected_pos: tuple[int, ...]
    confusable_wrong: frozenset[str]
    context_regex_src: str
    context_regex: re.Pattern[str]
    negative_patterns: tuple[str, ...]
    negative_regexes: tuple[re.Pattern[str], ...]
    book_scope: frozenset[str]
    source_evidence: str
    notes: str

    def applies_to_book(self, book: str | None) -> bool:
        if not book:
            return True
        norm = book.strip().lower()
        if not norm:
            return True
        return "*" in self.book_scope or norm in self.book_scope


@dataclass(frozen=True)
class GuardTable:
    schema: str
    version: str
    description: str
    guards: tuple[CompiledGuard, ...]


def load_guards(path: str | Path | None = None) -> GuardTable:
    """Load and validate `proper_noun_guards/v1` JSON into a `GuardTable`."""
    guards_path = Path(path) if path is not None else DEFAULT_GUARDS_PATH
    data = json.loads(guards_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != EXPECTED_SCHEMA:
        raise ValueError(
            f"Invalid guard schema in {guards_path}: expected {EXPECTED_SCHEMA!r}, "
            f"got {data.get('schema') if isinstance(data, dict) else type(data).__name__!r}"
        )
    raw_guards = data.get("guards")
    if not isinstance(raw_guards, list):
        raise ValueError(f"Invalid guards list in {guards_path}")

    compiled: list[CompiledGuard] = []
    seen_ids: set[str] = set()
    for entry in raw_guards:
        if not isinstance(entry, dict):
            raise ValueError(f"Guard entry must be a dict: {entry!r}")
        gid = str(entry["id"])
        if gid in seen_ids:
            raise ValueError(f"Duplicate guard id: {gid!r}")
        seen_ids.add(gid)

        canonical = str(entry["canonical"])
        if not canonical:
            raise ValueError(f"Guard {gid!r} has empty canonical")
        raw_pos = entry.get("protected_pos", [])
        if not isinstance(raw_pos, list) or not raw_pos:
            raise ValueError(f"Guard {gid!r} must define non-empty protected_pos")
        protected_pos = tuple(int(p) for p in raw_pos)
        for p in protected_pos:
            if p < 0 or p >= len(canonical):
                raise ValueError(
                    f"Guard {gid!r} protected_pos {p} out of range for {canonical!r}"
                )

        confusable_wrong = frozenset(str(c) for c in entry.get("confusable_wrong", []))
        ctx_src = str(entry.get("context_regex") or re.escape(canonical))
        ctx_rx = re.compile(ctx_src)

        neg_src = tuple(str(p) for p in entry.get("negative_patterns", []))
        neg_rx = tuple(re.compile(p) for p in neg_src)

        raw_scope = entry.get("book_scope", ["*"])
        if isinstance(raw_scope, str):
            raw_scope = [raw_scope]
        book_scope = frozenset(str(s).strip().lower() for s in raw_scope if str(s).strip())
        if not book_scope:
            book_scope = frozenset({"*"})

        compiled.append(
            CompiledGuard(
                id=gid,
                category=str(entry.get("category", "proper_noun")),
                canonical=canonical,
                protected_pos=protected_pos,
                confusable_wrong=confusable_wrong,
                context_regex_src=ctx_src,
                context_regex=ctx_rx,
                negative_patterns=neg_src,
                negative_regexes=neg_rx,
                book_scope=book_scope,
                source_evidence=str(entry.get("source_evidence", "")),
                notes=str(entry.get("notes", "")),
            )
        )

    return GuardTable(
        schema=str(data["schema"]),
        version=str(data.get("version", "")),
        description=str(data.get("description", "")),
        guards=tuple(compiled),
    )


def _negative_positions(text: str, regexes: tuple[re.Pattern[str], ...]) -> set[int]:
    if not regexes:
        return set()
    blocked: set[int] = set()
    for rx in regexes:
        for m in rx.finditer(text):
            blocked.update(range(m.start(), m.end()))
    return blocked


def _build_context_window(text: str, start: int, end: int, radius: int) -> str:
    left = text[max(0, start - radius) : start]
    mid = text[start:end]
    right = text[end : end + radius]
    return f"{left}【{mid}】{right}"


def find_guard_hits(
    text: str,
    guards: GuardTable | None = None,
    *,
    book: str | None = None,
    context_radius: int = 6,
) -> list[dict[str, Any]]:
    """Find all non-excluded protected proper-noun occurrences in `text`."""
    table = guards if guards is not None else load_guards()
    hits: list[dict[str, Any]] = []
    if not text:
        return hits

    for g in table.guards:
        if not g.applies_to_book(book):
            continue
        neg_pos: set[int] | None = None
        for m in g.context_regex.finditer(text):
            if "target" in m.groupdict():
                t_start, t_end = m.span("target")
                matched_text = m.group("target")
            else:
                t_start, t_end = m.span(0)
                matched_text = m.group(0)

            if neg_pos is None:
                neg_pos = _negative_positions(text, g.negative_regexes)

            protected_spans: list[dict[str, Any]] = []
            for rel_pos in g.protected_pos:
                abs_pos = t_start + rel_pos
                if abs_pos >= t_end or abs_pos in neg_pos:
                    continue
                protected_spans.append(
                    {
                        "pos": abs_pos,
                        "rel_pos": rel_pos,
                        "char": text[abs_pos],
                        "confusable_wrong": sorted(g.confusable_wrong),
                    }
                )

            if not protected_spans:
                continue

            hits.append(
                {
                    "guard_id": g.id,
                    "canonical": g.canonical,
                    "category": g.category,
                    "matched_text": matched_text,
                    "start": t_start,
                    "end": t_end,
                    "protected_spans": protected_spans,
                    "book_scope": sorted(g.book_scope),
                    "context_window": _build_context_window(text, t_start, t_end, context_radius),
                    "source_evidence": g.source_evidence,
                    "notes": g.notes,
                }
            )

    hits.sort(key=lambda h: (h["start"], -len(h["matched_text"]), h["guard_id"]))
    return hits


def check_rewrite_conflict(
    text: str,
    pos: int,
    old_char: str,
    new_char: str,
    guards: GuardTable | None = None,
    *,
    book: str | None = None,
    context_radius: int = 6,
) -> list[dict[str, Any]]:
    """Check whether rewriting `text[pos:pos+len(old_char)]` from `old_char` to `new_char`
    conflicts with any protected proper-noun guard.

    Returns a list of conflict dicts (empty list means safe / no conflict).
    """
    if not old_char or old_char == new_char:
        return []
    if pos < 0 or pos >= len(text):
        return []

    table = guards if guards is not None else load_guards()
    edit_start = pos
    edit_end = pos + len(old_char)
    if text[edit_start:edit_end] != old_char:
        return []

    conflicts: list[dict[str, Any]] = []
    hits = find_guard_hits(text, table, book=book, context_radius=context_radius)

    for hit in hits:
        for span in hit["protected_spans"]:
            p_abs = span["pos"]
            if not (edit_start <= p_abs < edit_end):
                continue
            rel_in_edit = p_abs - edit_start
            proposed_char = new_char[rel_in_edit] if rel_in_edit < len(new_char) else ""
            if proposed_char == span["char"]:
                continue

            is_confusable = proposed_char in span["confusable_wrong"]
            conflicts.append(
                {
                    "guard_id": hit["guard_id"],
                    "canonical": hit["canonical"],
                    "category": hit["category"],
                    "pos": p_abs,
                    "old_char": old_char,
                    "new_char": new_char,
                    "protected_char": span["char"],
                    "proposed_char": proposed_char,
                    "conflict_kind": (
                        "confusable_wrong" if is_confusable else "protected_char_change"
                    ),
                    "severity": "block" if is_confusable else "warn",
                    "book_scope": hit["book_scope"],
                    "context_window": hit["context_window"],
                    "source_evidence": hit["source_evidence"],
                    "notes": hit["notes"],
                }
            )

    conflicts.sort(key=lambda c: (0 if c["severity"] == "block" else 1, c["pos"], c["guard_id"]))
    return conflicts


def _parse_marked_window(window: str) -> tuple[str, int, str] | None:
    """Parse a `prefix【mid】suffix` window into `(plain_text, pos, mid)`."""
    l_idx = window.find("【")
    r_idx = window.find("】", l_idx + 1) if l_idx >= 0 else -1
    if l_idx < 0 or r_idx < 0:
        return None
    left = window[:l_idx]
    mid = window[l_idx + 1 : r_idx]
    right = window[r_idx + 1 :]
    return left + mid + right, len(left), mid


def _extract_edit_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("edits", "cards", "hits", "suggestions"):
            val = payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    raise ValueError("Unsupported edits JSON format: expected list or dict with edits/cards/hits/suggestions")


def check_cards(
    cards: list[dict[str, Any]],
    guards: GuardTable | None = None,
    *,
    book: str | None = None,
    context_radius: int = 6,
) -> list[dict[str, Any]]:
    """Audit proposed edit cards / `twin_sweep` hits / `rare_ngram_scan` suggestions.

    Supports both explicit `{text, pos, old_char, new_char}` records and marked-window
    records `{context_window|old_ctx, old_char|old_text, new_char|new_text}`.
    """
    table = guards if guards is not None else load_guards()
    all_conflicts: list[dict[str, Any]] = []

    for idx, card in enumerate(cards):
        card_book = str(card.get("book") or book or "") or None
        old_val = str(card.get("old_char") or card.get("old_text") or "")
        new_val = str(card.get("new_char") or card.get("new_text") or "")

        text: str | None = None
        pos: int | None = None
        if isinstance(card.get("text"), str) and card.get("pos") is not None:
            text = card["text"]
            pos = int(card["pos"])
        else:
            raw_win = card.get("context_window") or card.get("old_ctx") or ""
            if isinstance(raw_win, str) and raw_win:
                parsed = _parse_marked_window(raw_win)
                if parsed is not None:
                    text, pos, mid = parsed
                    if not old_val:
                        old_val = mid

        if text is None or pos is None or not old_val or not new_val:
            continue

        conflicts = check_rewrite_conflict(
            text,
            pos,
            old_val,
            new_val,
            table,
            book=card_book,
            context_radius=context_radius,
        )
        for c in conflicts:
            item = dict(c)
            item["card_index"] = idx
            if "cell" in card:
                item["cell"] = card["cell"]
            if "vol" in card:
                item["vol"] = card["vol"]
            if "rule_id" in card:
                item["rule_id"] = card["rule_id"]
            all_conflicts.append(item)

    return all_conflicts


def _iter_input_files(paths: list[str | Path]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and (
                    child.name.endswith(".char.json")
                    or child.suffix in (".json", ".txt")
                ):
                    found.append(child)
    return found


def _extract_segments(path: Path) -> list[tuple[str, str]]:
    """Return list of `(location_label, text)` segments from `.char.json` or `.txt`."""
    if path.suffix == ".txt":
        raw = path.read_text(encoding="utf-8")
        return [(f"{path.name}:L{i + 1}", line) for i, line in enumerate(raw.splitlines()) if line.strip()]
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "pages" not in doc:
        return []
    segments: list[tuple[str, str]] = []
    for page in doc.get("pages", []) or ():
        if not isinstance(page, dict):
            continue
        pno = page.get("page", "")
        for col in page.get("columns", []) or ():
            if not isinstance(col, dict):
                continue
            cno = col.get("col", "")
            chars = [str(cell.get("c") or "") for cell in (col.get("cells") or ()) if isinstance(cell, dict)]
            text = "".join(chars)
            if text:
                segments.append((f"{path.name}:{pno}:{cno}", text))
    return segments


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only proper-noun guard checker for open-guji-cv (U15)."
    )
    parser.add_argument(
        "--guards",
        default=str(DEFAULT_GUARDS_PATH),
        help="Path to proper_noun_guards.json (default: config/dicts/proper_noun_guards.json).",
    )
    parser.add_argument("--book", default=None, help="Optional book id for book_scope filtering.")
    parser.add_argument("--text", default=None, help="Inline text to inspect or check rewrite against.")
    parser.add_argument("--pos", type=int, default=None, help="0-based char offset in --text for rewrite check.")
    parser.add_argument("--old", dest="old_char", default=None, help="Proposed old char(s) for rewrite check.")
    parser.add_argument("--new", dest="new_char", default=None, help="Proposed new char(s) for rewrite check.")
    parser.add_argument(
        "--edits",
        default=None,
        help="JSON file containing edit cards / twin_sweep hits / rare_ngram_scan suggestions.",
    )
    parser.add_argument(
        "--scan",
        nargs="*",
        default=None,
        help="One or more .char.json / .txt files or dirs to scan for protected proper nouns.",
    )
    parser.add_argument("--radius", type=int, default=6, help="Context window radius (default: 6).")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if any rewrite conflict is detected.",
    )
    args = parser.parse_args(argv)

    table = load_guards(args.guards)
    mode_count = sum(bool(x) for x in (args.text is not None, args.edits, args.scan))
    if mode_count == 0:
        parser.error("Provide one of --text, --edits, or --scan.")

    report: dict[str, Any] = {
        "schema": EXPECTED_SCHEMA,
        "version": table.version,
        "read_only": True,
        "book": args.book,
        "guard_count": len(table.guards),
    }
    conflicts: list[dict[str, Any]] = []
    hits: list[dict[str, Any]] = []

    if args.text is not None:
        if args.pos is not None or args.old_char is not None or args.new_char is not None:
            if args.pos is None or args.old_char is None or args.new_char is None:
                parser.error("--pos, --old, and --new must all be provided together.")
            conflicts = check_rewrite_conflict(
                args.text,
                args.pos,
                args.old_char,
                args.new_char,
                table,
                book=args.book,
                context_radius=args.radius,
            )
            report["mode"] = "check_rewrite"
            report["conflicts"] = conflicts
        else:
            hits = find_guard_hits(
                args.text,
                table,
                book=args.book,
                context_radius=args.radius,
            )
            report["mode"] = "find_hits"
            report["hits"] = hits
    elif args.edits:
        payload = json.loads(Path(args.edits).read_text(encoding="utf-8"))
        cards = _extract_edit_items(payload)
        conflicts = check_cards(cards, table, book=args.book, context_radius=args.radius)
        report["mode"] = "check_edits"
        report["cards_checked"] = len(cards)
        report["conflicts"] = conflicts
    elif args.scan:
        files = _iter_input_files(args.scan)
        for fp in files:
            for loc, seg in _extract_segments(fp):
                for h in find_guard_hits(seg, table, book=args.book, context_radius=args.radius):
                    item = dict(h)
                    item["location"] = loc
                    hits.append(item)
        report["mode"] = "scan"
        report["files_scanned"] = len(files)
        report["hits"] = hits

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if "conflicts" in report:
            print(f"Conflicts found: {len(conflicts)} (guards v{table.version}, read-only)")
            for c in conflicts:
                print(
                    f"  [{c['severity']}] {c['guard_id']} ({c['canonical']}): "
                    f"{c['old_char']}->{c['new_char']} at {c['pos']} in {c['context_window']}"
                )
        else:
            print(f"Protected hits found: {len(hits)} (guards v{table.version}, read-only)")
            for h in hits:
                loc_prefix = f"{h['location']} " if "location" in h else ""
                print(f"  {loc_prefix}{h['guard_id']} ({h['canonical']}): {h['context_window']}")

    if args.strict and conflicts:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
