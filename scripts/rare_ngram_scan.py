# -*- coding: utf-8 -*-
"""Strictly read-only offline bigram/trigram LM rare-word recall scanner (U14).

Builds empirical unigram/bigram/trigram language-model counts with Laplace (add-k)
smoothing from supplied classical-Chinese reference corpora (`.char.json` / `.json`
book-text snapshots or plain `.txt` / `.md` files/dirs), then scans target pages
and cells (especially `ref_gap`, `ref_lacuna`, and unaligned pages) against shape-pair
and optional candidate substitutions to recall low-probability n-gram windows where
a 1-char or adjacent 2-char substitution dramatically raises log-likelihood.

Strictly read-only: never modifies `book-text` or any input file.

Usage:
    python scripts/rare_ngram_scan.py --corpus ref_dir/ --target vol098.char.json \\
        --cands extra_cands.json --top-k 3 --min-gain 2.0 --json
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SHAPE_PAIRS_PATH = _REPO_ROOT / "config" / "near_groups" / "shape_pairs.json"
EXPECTED_SCHEMA = "rare_ngram_scan/v1"
DEFAULT_FLAGGED_REASONS = frozenset(
    {"ref_gap", "ref_lacuna", "unaligned", "seg_unaligned", "ref_none_solo"}
)
_BOS = "<BOS>"
_EOS = "<EOS>"
_GAP_CHARS = frozenset({"□", "\u25a1", "\u3000", " ", "\t", "\r", "\n"})
_DEFAULT_WEIGHTS = (0.15, 0.50, 0.35)  # unigram, bigram, trigram


@dataclass
class NgramLM:
    """Empirical unigram/bigram/trigram counts with add-k (Laplace) smoothing."""

    alpha: float = 0.05
    weights: tuple[float, float, float] = _DEFAULT_WEIGHTS
    unigrams: collections.Counter[str] = field(default_factory=collections.Counter)
    bigrams: collections.Counter[tuple[str, str]] = field(default_factory=collections.Counter)
    trigrams: collections.Counter[tuple[str, str, str]] = field(default_factory=collections.Counter)
    total_tokens: int = 0
    corpus_files: int = 0
    _seq_count: int = 0
    _vocab_eff: int = 2

    def finalize(self) -> None:
        vocab_size = len(self.unigrams)
        # Reserve one extra bucket for unseen out-of-vocabulary characters.
        self._vocab_eff = max(vocab_size, 1) + 1

    @property
    def vocab_size(self) -> int:
        return len(self.unigrams)

    def add_sequence(self, chars: str | Iterable[str]) -> None:
        """Accumulate unigram/bigram/trigram counts for one column or text line."""
        chunk: list[str] = []

        def _flush(buf: list[str]) -> None:
            if not buf:
                return
            for ch in buf:
                self.unigrams[ch] += 1
            self.total_tokens += len(buf)
            self._seq_count += 1
            padded = [_BOS, _BOS, *buf, _EOS, _EOS]
            for i in range(2, len(padded) - 1):
                c0, c1, c2 = padded[i - 2], padded[i - 1], padded[i]
                self.bigrams[(c1, c2)] += 1
                self.trigrams[(c0, c1, c2)] += 1
            buf.clear()

        for ch in chars:
            if not ch or ch in _GAP_CHARS:
                _flush(chunk)
            else:
                chunk.append(ch)
        _flush(chunk)

    def _bigram_context_count(self, prev: str) -> int:
        if prev == _BOS:
            return self._seq_count
        return self.unigrams.get(prev, 0)

    def _trigram_context_count(self, prev2: str, prev1: str) -> int:
        if prev2 == _BOS and prev1 == _BOS:
            return self._seq_count
        return self.bigrams.get((prev2, prev1), 0)

    def log_p1(self, ch: str) -> float:
        a = self.alpha
        return math.log((self.unigrams.get(ch, 0) + a) / (self.total_tokens + a * self._vocab_eff))

    def log_p2(self, prev: str, ch: str) -> float:
        a = self.alpha
        denom = self._bigram_context_count(prev) + a * self._vocab_eff
        return math.log((self.bigrams.get((prev, ch), 0) + a) / denom)

    def log_p3(self, prev2: str, prev1: str, ch: str) -> float:
        a = self.alpha
        denom = self._trigram_context_count(prev2, prev1) + a * self._vocab_eff
        return math.log((self.trigrams.get((prev2, prev1, ch), 0) + a) / denom)

    def score_span(self, chars: list[str], start: int, end: int) -> tuple[float, int]:
        """Compute local weighted log-likelihood over n-grams touching `chars[start:end]`.

        Because any n-gram completely outside `[start, end)` cancels out in
        `score_span(new) - score_span(old)`, this difference equals the exact
        sentence-level weighted log-likelihood delta.

        Returns `(weighted_log_score, min_affected_bigram_count)`.
        """
        w1, w2, w3 = self.weights
        padded = [_BOS, _BOS, *chars, _EOS, _EOS]
        p_start = start + 2
        p_end = end + 2

        s1 = 0.0
        for k in range(p_start, p_end):
            tok = padded[k]
            if tok != _BOS and tok != _EOS:
                s1 += self.log_p1(tok)

        s2 = 0.0
        min_bi = -1
        for k in range(p_start, min(p_end + 1, len(padded) - 1)):
            c1, c2 = padded[k - 1], padded[k]
            s2 += self.log_p2(c1, c2)
            cnt = self.bigrams.get((c1, c2), 0)
            if min_bi < 0 or cnt < min_bi:
                min_bi = cnt

        s3 = 0.0
        for k in range(p_start, min(p_end + 2, len(padded))):
            c0, c1, c2 = padded[k - 2], padded[k - 1], padded[k]
            s3 += self.log_p3(c0, c1, c2)

        return (w1 * s1 + w2 * s2 + w3 * s3), (0 if min_bi < 0 else min_bi)


def _iter_files(paths: Iterable[str | Path]) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and (
                    child.name.endswith(".char.json")
                    or child.suffix in (".json", ".txt", ".md")
                ):
                    out.append(child)
    return out


def _vol_from_path(path: Path) -> str:
    name = path.name
    for suffix in (".char.json", ".json", ".txt", ".md"):
        if name.endswith(suffix):
            stem = name[: -len(suffix)]
            return f"{int(stem):03d}" if stem.isdigit() else stem
    return path.stem


def _cell_reasons(cell: dict[str, Any], page_reasons: tuple[str, ...]) -> list[str]:
    reasons: list[str] = []
    for key in ("reason", "decide_reason", "status"):
        val = cell.get(key)
        if isinstance(val, str) and val.strip():
            reasons.append(val.strip())
    raw_list = cell.get("reasons")
    if isinstance(raw_list, list):
        for val in raw_list:
            if isinstance(val, str) and val.strip():
                reasons.append(val.strip())
    for r in page_reasons:
        if r not in reasons:
            reasons.append(r)
    return reasons


def _cell_inline_cands(cell: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key in ("cands", "candidates"):
        raw = cell.get(key)
        if not isinstance(raw, list):
            continue
        for item in raw:
            if isinstance(item, str) and item:
                out.append(item)
            elif isinstance(item, dict):
                ch = item.get("c") or item.get("char") or item.get("text")
                if isinstance(ch, str) and ch:
                    out.append(ch)
    return out


def _extract_target_segments(path: Path) -> list[dict[str, Any]]:
    """Extract ordered character segments from a `.char.json`, `.json`, or plain text file."""
    vol = _vol_from_path(path)
    if path.suffix in (".txt", ".md"):
        raw = path.read_text(encoding="utf-8")
        segs: list[dict[str, Any]] = []
        for lineno, line in enumerate(raw.splitlines(), start=1):
            chars = [ch for ch in line if ch and ch not in _GAP_CHARS]
            if not chars:
                continue
            cells = [
                {
                    "a": f"{lineno}:1:{i + 1}",
                    "c": ch,
                    "u": None,
                    "reasons": [],
                    "inline_cands": [],
                }
                for i, ch in enumerate(chars)
            ]
            segs.append({"vol": vol, "page": lineno, "col": 1, "cells": cells, "path": str(path)})
        return segs

    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "pages" not in doc:
        return []
    if doc.get("volume") is not None and str(doc["volume"]).isdigit():
        vol = f"{int(doc['volume']):03d}"

    segs = []
    for page in doc.get("pages", []) or ():
        if not isinstance(page, dict):
            continue
        pno = page.get("page", "")
        page_reasons_list: list[str] = []
        for pkey in ("ref_status", "flag", "status"):
            pval = page.get(pkey)
            if isinstance(pval, str) and pval.strip():
                page_reasons_list.append(pval.strip())
        if page.get("unaligned"):
            page_reasons_list.append("unaligned")
        page_reasons = tuple(page_reasons_list)

        for col in page.get("columns", []) or ():
            if not isinstance(col, dict):
                continue
            cno = col.get("col", "")
            cells: list[dict[str, Any]] = []
            for raw_cell in col.get("cells", []) or ():
                if not isinstance(raw_cell, dict):
                    continue
                ch = str(raw_cell.get("c") or "")
                if len(ch) != 1 or ch in _GAP_CHARS:
                    if cells:
                        segs.append(
                            {
                                "vol": vol,
                                "page": pno,
                                "col": cno,
                                "cells": cells,
                                "path": str(path),
                            }
                        )
                        cells = []
                    continue
                cells.append(
                    {
                        "a": str(raw_cell.get("a", "")),
                        "c": ch,
                        "u": raw_cell.get("u"),
                        "reasons": _cell_reasons(raw_cell, page_reasons),
                        "inline_cands": _cell_inline_cands(raw_cell),
                    }
                )
            if cells:
                segs.append(
                    {
                        "vol": vol,
                        "page": pno,
                        "col": cno,
                        "cells": cells,
                        "path": str(path),
                    }
                )
    return segs


def _extract_corpus_sequences(path: Path) -> list[str]:
    if path.suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8").splitlines()
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "pages" not in doc:
        return []
    seqs: list[str] = []
    for page in doc.get("pages", []) or ():
        if not isinstance(page, dict):
            continue
        for col in page.get("columns", []) or ():
            if not isinstance(col, dict):
                continue
            text = "".join(
                str(cell.get("c") or "")
                for cell in (col.get("cells") or ())
                if isinstance(cell, dict)
            )
            if text:
                seqs.append(text)
    return seqs


def build_ngram_lm(
    corpus_sources: Iterable[str | Path],
    *,
    alpha: float = 0.05,
    weights: tuple[float, float, float] = _DEFAULT_WEIGHTS,
) -> NgramLM:
    """Build an add-k smoothed `NgramLM` from files, directories, or raw strings."""
    lm = NgramLM(alpha=alpha, weights=weights)
    if isinstance(corpus_sources, (str, Path)):
        corpus_sources = [corpus_sources]
    for src in corpus_sources:
        p = Path(src) if isinstance(src, (str, Path)) else None
        if p is not None and p.exists():
            for fp in _iter_files([p]):
                seqs = _extract_corpus_sequences(fp)
                if seqs:
                    lm.corpus_files += 1
                    for seq in seqs:
                        lm.add_sequence(seq)
        elif isinstance(src, str):
            lm.add_sequence(src)
    lm.finalize()
    return lm


def load_shape_pairs(path: str | Path | None = None) -> dict[str, set[str]]:
    """Load bidirectional substitution candidates from `shape_pairs.json`."""
    sp_path = Path(path) if path is not None else DEFAULT_SHAPE_PAIRS_PATH
    if not sp_path.exists():
        return {}
    data = json.loads(sp_path.read_text(encoding="utf-8"))
    mapping: dict[str, set[str]] = collections.defaultdict(set)
    pairs = data.get("pairs", []) if isinstance(data, dict) else []
    for entry in pairs:
        if not isinstance(entry, dict):
            continue
        a = str(entry.get("a") or "")
        b = str(entry.get("b") or "")
        if not a or not b or a == b:
            continue
        if len(a) <= 2 and len(b) <= 2 and len(a) == len(b):
            mapping[a].add(b)
            mapping[b].add(a)
    return dict(mapping)


def load_cands_map(path: str | Path | None) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Load optional candidate substitutions JSON.

    Returns `(by_text_map, by_cell_map)`. Supports:
    - `{old_text: [new1, new2, ...]}`
    - `[{"old": ..., "new": ...}]` (directed)
    - `[{"a": ..., "b": ...}]` (bidirectional)
    - `{"pairs": [...], "by_cell": {"page:col:row": [...]}}`
    """
    if path is None:
        return {}, {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    by_text: dict[str, set[str]] = collections.defaultdict(set)
    by_cell: dict[str, set[str]] = collections.defaultdict(set)

    def _add_pair_item(item: dict[str, Any]) -> None:
        if "old" in item and "new" in item:
            old_s, new_s = str(item["old"] or ""), str(item["new"] or "")
            if old_s and new_s and old_s != new_s and len(old_s) == len(new_s) <= 2:
                by_text[old_s].add(new_s)
        elif "a" in item and "b" in item:
            a, b = str(item["a"] or ""), str(item["b"] or "")
            if a and b and a != b and len(a) == len(b) <= 2:
                by_text[a].add(b)
                by_text[b].add(a)

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                _add_pair_item(item)
    elif isinstance(data, dict):
        if "pairs" in data and isinstance(data["pairs"], list):
            for item in data["pairs"]:
                if isinstance(item, dict):
                    _add_pair_item(item)
        if "by_cell" in data and isinstance(data["by_cell"], dict):
            for addr, vals in data["by_cell"].items():
                if isinstance(vals, list):
                    for v in vals:
                        if isinstance(v, str) and v:
                            by_cell[str(addr)].add(v)
        # Also allow direct `{old: [new1, ...]}` mapping at top level.
        for k, v in data.items():
            if k in ("pairs", "by_cell", "schema", "version", "description", "_doc"):
                continue
            if isinstance(v, list) and len(k) <= 2:
                for cand in v:
                    if isinstance(cand, str) and cand and cand != k and len(cand) == len(k):
                        by_text[k].add(cand)

    return dict(by_text), dict(by_cell)


def _format_ctx(chars: list[str], start: int, end: int, replacement: str | None, radius: int) -> str:
    left = "".join(chars[max(0, start - radius) : start])
    mid = replacement if replacement is not None else "".join(chars[start:end])
    right = "".join(chars[end : end + radius])
    return f"{left}【{mid}】{right}"


def _gather_single_cands(
    ch: str,
    cell: dict[str, Any],
    shape_map: dict[str, set[str]],
    cands_map: dict[str, set[str]],
    cell_cands_map: dict[str, set[str]],
) -> dict[str, set[str]]:
    sources: dict[str, set[str]] = collections.defaultdict(set)
    for alt in shape_map.get(ch, ()):
        if len(alt) == 1 and alt != ch:
            sources[alt].add("shape_pair")
    for alt in cands_map.get(ch, ()):
        if len(alt) == 1 and alt != ch:
            sources[alt].add("cands")
    for alt in cell_cands_map.get(cell["a"], ()):
        if len(alt) == 1 and alt != ch:
            sources[alt].add("cell_cands")
    for alt in cell.get("inline_cands", ()):
        if len(alt) == 1 and alt != ch:
            sources[alt].add("cell_cands")
    return sources


def scan_segment(
    segment: dict[str, Any],
    lm: NgramLM,
    *,
    shape_map: dict[str, set[str]] | None = None,
    cands_map: dict[str, set[str]] | None = None,
    cell_cands_map: dict[str, set[str]] | None = None,
    top_k: int = 3,
    min_gain: float = 2.0,
    radius: int = 4,
    only_flagged: bool = False,
    reasons_filter: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """Scan one ordered segment (column/line) and return Top-K ranked suggestions per span."""
    s_map = shape_map or {}
    c_map = cands_map or {}
    cc_map = cell_cands_map or {}
    cells = segment["cells"]
    chars = [c["c"] for c in cells]
    n = len(chars)
    if n == 0:
        return []

    active_reasons = reasons_filter if reasons_filter is not None else (
        DEFAULT_FLAGGED_REASONS if only_flagged else None
    )

    def _is_active_span(start: int, end: int) -> bool:
        if active_reasons is None:
            return True
        for i in range(start, end):
            if any(r in active_reasons for r in cells[i].get("reasons", ())):
                return True
        return False

    single_cands_cache: list[dict[str, set[str]]] = [
        _gather_single_cands(chars[i], cells[i], s_map, c_map, cc_map)
        for i in range(n)
    ]

    groups: list[dict[str, Any]] = []

    def _evaluate_span(start: int, end: int, cand_sources: dict[str, set[str]]) -> None:
        if not cand_sources or not _is_active_span(start, end):
            return
        old_text = "".join(chars[start:end])
        old_score, old_bi_min = lm.score_span(chars, start, end)
        scored: list[dict[str, Any]] = []

        span_cells = cells[start:end]
        merged_reasons: list[str] = []
        for sc in span_cells:
            for r in sc.get("reasons", ()):
                if r not in merged_reasons:
                    merged_reasons.append(r)

        for new_text, src_set in cand_sources.items():
            if new_text == old_text or len(new_text) != (end - start):
                continue
            trial = chars[:start] + list(new_text) + chars[end:]
            new_score, new_bi_min = lm.score_span(trial, start, end)
            gain = new_score - old_score
            if gain < min_gain:
                continue
            scored.append(
                {
                    "vol": segment["vol"],
                    "page": segment["page"],
                    "col": segment["col"],
                    "cell": span_cells[0]["a"],
                    "cells": [sc["a"] for sc in span_cells],
                    "u": span_cells[0]["u"],
                    "pos": start,
                    "span_len": end - start,
                    "old_text": old_text,
                    "new_text": new_text,
                    "old_ctx": _format_ctx(chars, start, end, None, radius),
                    "new_ctx": _format_ctx(chars, start, end, new_text, radius),
                    "old_score": round(old_score, 4),
                    "new_score": round(new_score, 4),
                    "score_gain": round(gain, 4),
                    "old_bigram_min": old_bi_min,
                    "new_bigram_min": new_bi_min,
                    "source": "+".join(sorted(src_set)),
                    "reasons": merged_reasons,
                }
            )

        if not scored:
            return
        scored.sort(key=lambda item: (-item["score_gain"], -item["new_bigram_min"], item["new_text"]))
        top_items = scored[: max(1, top_k)]
        for rank_idx, item in enumerate(top_items, start=1):
            item["rank"] = rank_idx

        groups.append(
            {
                "vol": segment["vol"],
                "page": segment["page"],
                "col": segment["col"],
                "cell": span_cells[0]["a"],
                "cells": [sc["a"] for sc in span_cells],
                "pos": start,
                "span_len": end - start,
                "old_text": old_text,
                "old_ctx": _format_ctx(chars, start, end, None, radius),
                "reasons": merged_reasons,
                "best_gain": top_items[0]["score_gain"],
                "candidates": top_items,
            }
        )

    # 1-char substitutions
    for i in range(n):
        _evaluate_span(i, i + 1, single_cands_cache[i])

    # Adjacent 2-char substitutions (direct pairs + attested-bigram Cartesian combos)
    for i in range(n - 1):
        old2 = chars[i] + chars[i + 1]
        cand2: dict[str, set[str]] = collections.defaultdict(set)
        for alt2 in s_map.get(old2, ()):
            if len(alt2) == 2 and alt2 != old2:
                cand2[alt2].add("shape_pair")
        for alt2 in c_map.get(old2, ()):
            if len(alt2) == 2 and alt2 != old2:
                cand2[alt2].add("cands")

        c_left = single_cands_cache[i]
        c_right = single_cands_cache[i + 1]
        if c_left and c_right:
            for a1, s1 in c_left.items():
                for a2, s2 in c_right.items():
                    if (a1, a2) in lm.bigrams:
                        new2 = a1 + a2
                        if new2 != old2:
                            cand2[new2].update(s1)
                            cand2[new2].update(s2)

        if cand2:
            _evaluate_span(i, i + 2, cand2)

    groups.sort(key=lambda g: (-g["best_gain"], g["pos"], -g["span_len"]))
    return groups


def scan_targets(
    target_paths: Iterable[str | Path],
    lm: NgramLM,
    *,
    shape_map: dict[str, set[str]] | None = None,
    cands_map: dict[str, set[str]] | None = None,
    cell_cands_map: dict[str, set[str]] | None = None,
    top_k: int = 3,
    min_gain: float = 2.0,
    radius: int = 4,
    only_flagged: bool = False,
    reasons_filter: frozenset[str] | None = None,
) -> dict[str, Any]:
    """Scan target files/dirs and return a structured read-only recall report."""
    files = _iter_files(target_paths)
    all_groups: list[dict[str, Any]] = []
    for fp in files:
        for seg in _extract_target_segments(fp):
            all_groups.extend(
                scan_segment(
                    seg,
                    lm,
                    shape_map=shape_map,
                    cands_map=cands_map,
                    cell_cands_map=cell_cands_map,
                    top_k=top_k,
                    min_gain=min_gain,
                    radius=radius,
                    only_flagged=only_flagged,
                    reasons_filter=reasons_filter,
                )
            )

    all_groups.sort(key=lambda g: (-g["best_gain"], g["vol"], str(g["cell"]), -g["span_len"]))
    flat_suggestions = [cand for grp in all_groups for cand in grp["candidates"]]
    return {
        "schema": EXPECTED_SCHEMA,
        "read_only": True,
        "lm_stats": {
            "total_tokens": lm.total_tokens,
            "vocab_size": lm.vocab_size,
            "unigrams": len(lm.unigrams),
            "bigrams": len(lm.bigrams),
            "trigrams": len(lm.trigrams),
            "alpha": lm.alpha,
            "corpus_files": lm.corpus_files,
        },
        "params": {
            "top_k": top_k,
            "min_gain": min_gain,
            "radius": radius,
            "only_flagged": only_flagged,
            "reasons": sorted(reasons_filter) if reasons_filter is not None else None,
        },
        "targets_scanned": len(files),
        "positions_flagged": len(all_groups),
        "groups": all_groups,
        "suggestions": flat_suggestions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only offline n-gram LM rare-word recall scanner (U14)."
    )
    parser.add_argument(
        "--corpus",
        nargs="+",
        required=True,
        help="One or more reference corpus files or dirs (.char.json / .json / .txt / .md).",
    )
    parser.add_argument(
        "--target",
        nargs="+",
        required=True,
        help="One or more target files or dirs to scan (read-only).",
    )
    parser.add_argument(
        "--shape-pairs",
        default=str(DEFAULT_SHAPE_PAIRS_PATH),
        help="Path to shape_pairs.json (default: config/near_groups/shape_pairs.json).",
    )
    parser.add_argument(
        "--no-shape-pairs",
        action="store_true",
        help="Disable loading default shape_pairs.json.",
    )
    parser.add_argument(
        "--cands",
        default=None,
        help="Optional JSON file of extra substitution candidates.",
    )
    parser.add_argument("--top-k", type=int, default=3, help="Max ranked candidates per position (default: 3).")
    parser.add_argument("--min-gain", type=float, default=2.0, help="Minimum log-likelihood gain (default: 2.0).")
    parser.add_argument("--alpha", type=float, default=0.05, help="Add-k Laplace smoothing constant (default: 0.05).")
    parser.add_argument("--radius", type=int, default=4, help="Context window radius (default: 4).")
    parser.add_argument(
        "--only-flagged",
        action="store_true",
        help="Scan only cells/pages tagged ref_gap, ref_lacuna, unaligned, seg_unaligned, or ref_none_solo.",
    )
    parser.add_argument(
        "--reasons",
        default=None,
        help="Comma-separated reason filter (overrides --only-flagged default set).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    args = parser.parse_args(argv)

    if args.top_k < 1:
        parser.error("--top-k must be >= 1")
    if args.alpha <= 0:
        parser.error("--alpha must be > 0")

    lm = build_ngram_lm(args.corpus, alpha=args.alpha)
    shape_map = {} if args.no_shape_pairs else load_shape_pairs(args.shape_pairs)
    cands_map, cell_cands_map = load_cands_map(args.cands)
    reasons_filter = (
        frozenset(r.strip() for r in args.reasons.split(",") if r.strip())
        if args.reasons
        else None
    )

    report = scan_targets(
        args.target,
        lm,
        shape_map=shape_map,
        cands_map=cands_map,
        cell_cands_map=cell_cands_map,
        top_k=args.top_k,
        min_gain=args.min_gain,
        radius=args.radius,
        only_flagged=args.only_flagged,
        reasons_filter=reasons_filter,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        st = report["lm_stats"]
        print(
            f"Rare n-gram scan (read-only): targets={report['targets_scanned']} "
            f"positions={report['positions_flagged']} tokens={st['total_tokens']} vocab={st['vocab_size']}"
        )
        for grp in report["groups"]:
            top = grp["candidates"][0]
            print(
                f"  [{grp['vol']} {grp['cell']}] {grp['old_ctx']} -> {top['new_ctx']} "
                f"(+{top['score_gain']:.2f}, src={top['source']})"
            )
            for c in grp["candidates"][1:]:
                print(
                    f"      #{c['rank']} {c['old_text']}->{c['new_text']} "
                    f"(+{c['score_gain']:.2f}, src={c['source']})"
                )
    return 0


if __name__ == "__main__":
    sys.exit(main())
