#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone full-corpus structural audit: book-text `NNN.char.json` vs daizhige JSONL.

Pure Python stdlib (zero numpy/cv2/scipy dependencies).

Usage:
    python3 scripts/dzg_struct_audit.py \\
        --book-name shiji \\
        --book-dir /path/to/book-text/Book/.../default \\
        --dz-files /path/to/0243.jsonl,/path/to/0244.jsonl \\
        --out-dir /path/to/out \\
        [--dz-books "史記"] \\
        [--vols 001,002] \\
        [--ncol 8]
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

# Load col_sig.py directly so we never trigger open_guji_cv/__init__.py or numpy/cv2.
_COL_SIG_PATH = Path(__file__).resolve().parent.parent / "open_guji_cv" / "utils" / "col_sig.py"
_spec = importlib.util.spec_from_file_location("open_guji_cv_col_sig_standalone", _COL_SIG_PATH)
assert _spec is not None and _spec.loader is not None
_col_sig = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _col_sig
_spec.loader.exec_module(_col_sig)

ColSig = _col_sig.ColSig
classify_mismatch = _col_sig.classify_mismatch
is_skipped_cell = _col_sig.is_skipped_cell
parse_cell_addr = _col_sig.parse_cell_addr
sig_from_cells = _col_sig.sig_from_cells
sig_from_dzg_col = _col_sig.sig_from_dzg_col

UNMAPPED = "〓"
IMAGE_PH = "▣"
_HAN_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0003134f]")
_NGRAM_N = 4
_MIN_PAGE_CONF = 0.35
_SHIFT_GAIN = 0.15
_SHIFT_MIN_SIM = 0.35
_CAND_K = 20
_CAND_MIN_CONF = 0.25
_MAX_POSTING = 80
_MAJOR_TAGS = (
    "cancel_hidden",
    "side_flip",
    "note_vs_char",
    "char_short",
    "char_extra",
    "jz_a_short",
    "jz_a_extra",
    "jz_b_short",
    "jz_b_extra",
    "runs_mismatch",
    "half_side_mismatch",
    "missing_col",
    "extra_col",
)


def han_only(s: str) -> str:
    return "".join(_HAN_RE.findall(s))


def _is_pua(ch: str) -> bool:
    cp = ord(ch)
    return 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0x10FFFD


def _norm_field(v: Any) -> Any:
    if isinstance(v, str) and v[:1] in "[{":
        try:
            return ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return v
    return v


def fix_pua(s: str, pua_map: dict | None, glyphs: dict | None = None) -> str:
    if not s:
        return s
    pm = pua_map or {}
    gl = glyphs if isinstance(glyphs, dict) else {}
    out: list[str] = []
    for ch in s:
        key = f"U+{ord(ch):04X}"
        if key in gl:
            out.append(IMAGE_PH)
        elif _is_pua(ch):
            out.append(pm.get(key) or UNMAPPED)
        else:
            out.append(ch)
    return "".join(out)


def _fix_col(col: dict, pua_map: dict | None, glyphs: dict | None) -> dict:
    runs = []
    for run in col.get("runs", []) or []:
        r = dict(run)
        rt = r.get("t")
        if rt == "text":
            r["s"] = fix_pua(r.get("s", "") or "", pua_map, glyphs)
        elif rt == "note":
            for side in ("r", "l"):
                r[side] = [
                    [off, fix_pua(s or "", pua_map, glyphs)]
                    for off, s in (r.get(side, []) or [])
                ]
        runs.append(r)
    return {"no": col["no"], "zm": bool(col.get("zm")), "runs": runs}


def column_plain(col: dict) -> str:
    out: list[str] = []
    for run in col.get("runs", []) or []:
        if run.get("t") == "note":
            out.append("".join(s for _, s in (run.get("r", []) or [])))
            out.append("".join(s for _, s in (run.get("l", []) or [])))
        else:
            out.append(run.get("s", "") or "")
    return "".join(out)


def ngrams(text: str, n: int = _NGRAM_N) -> set[str]:
    if len(text) < n:
        return set()
    return {text[i : i + n] for i in range(len(text) - n + 1)}


def text_sim(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _cell_char(cell: Any) -> str:
    if isinstance(cell, dict):
        for k in ("c", "ch", "char", "text"):
            v = cell.get(k)
            if isinstance(v, str):
                return v
        return ""
    for k in ("c", "ch", "char", "text"):
        v = getattr(cell, k, None)
        if isinstance(v, str):
            return v
    return ""


@dataclass
class DzgHalf:
    idx: int
    key: str
    rid: str
    page: str
    side: int
    book_name: str | None
    roll: str | None
    cover: bool
    sigs: dict[int, ColSig] = field(default_factory=dict)
    texts: dict[int, str] = field(default_factory=dict)
    zm_cols: set[int] = field(default_factory=set)
    zm_texts: dict[int, str] = field(default_factory=dict)
    full_text: str = ""
    zm_full_text: str = ""
    ng: set[str] = field(default_factory=set)
    zm_ng: set[str] = field(default_factory=set)


@dataclass
class BookPage:
    vol: str
    page: int
    cols: dict[int, ColSig] = field(default_factory=dict)
    texts: dict[int, str] = field(default_factory=dict)
    full_text: str = ""
    ng: set[str] = field(default_factory=set)


def load_dzg_halves(
    dz_files: list[Path],
    ncol: int,
    dz_books: set[str] | None = None,
) -> list[DzgHalf]:
    halves: list[DzgHalf] = []
    for fpath in dz_files:
        with open(fpath, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                for k in ("cols", "book", "roll", "pua_map", "glyphs"):
                    if k in r:
                        r[k] = _norm_field(r[k])
                book_obj = r.get("book")
                book_name = book_obj.get("name") if isinstance(book_obj, dict) else None
                if dz_books is not None and book_name not in dz_books:
                    continue
                roll_obj = r.get("roll")
                roll_name = roll_obj.get("name") if isinstance(roll_obj, dict) else None
                pua_map = r.get("pua_map") if isinstance(r.get("pua_map"), dict) else None
                glyphs = r.get("glyphs") if isinstance(r.get("glyphs"), dict) else None
                is_cover = bool(r.get("cover"))
                cols = r.get("cols") if isinstance(r.get("cols"), list) else []
                rid = str(r.get("id", ""))
                pg = str(r.get("page", ""))

                for side in (0, 1):
                    h = DzgHalf(
                        idx=len(halves),
                        key=f"{rid}h{side}",
                        rid=rid,
                        page=pg,
                        side=side,
                        book_name=book_name,
                        roll=roll_name,
                        cover=is_cover,
                    )
                    for c in sorted(cols, key=lambda x: x.get("no", 0)):
                        no = c.get("no")
                        if not isinstance(no, int):
                            continue
                        if (no >= ncol) != bool(side):
                            continue
                        col_no = (no % ncol) + 1
                        fc = _fix_col(c, pua_map, glyphs)
                        plain = han_only(column_plain(fc))
                        if fc["zm"]:
                            h.zm_cols.add(col_no)
                            if plain:
                                h.zm_texts[col_no] = plain
                            continue
                        sig = sig_from_dzg_col(fc)
                        if sig is not None:
                            h.sigs[col_no] = sig
                        if plain:
                            h.texts[col_no] = plain
                    h.full_text = "".join(h.texts[k] for k in sorted(h.texts))
                    h.zm_full_text = "".join(h.zm_texts[k] for k in sorted(h.zm_texts))
                    h.ng = ngrams(h.full_text)
                    h.zm_ng = ngrams(h.zm_full_text)
                    halves.append(h)
    return halves


def _vol_sort_key(path: Path) -> tuple[int, int | str, str]:
    stem = path.name[: -len(".char.json")] if path.name.endswith(".char.json") else path.stem
    if stem.isdigit():
        return (0, int(stem), stem)
    return (1, stem, stem)


def load_book_volume(path: Path, vol: str) -> list[BookPage]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    pages_map: dict[int, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    blank_cols: set[tuple[int, int]] = set()

    if isinstance(data.get("pages"), list):
        for p in data["pages"]:
            pno = int(p.get("page", 0))
            _ = pages_map[pno]  # preserve empty pages for reporting
            for col in p.get("columns", []) or []:
                cno = int(col.get("col", 0))
                if col.get("kind") == "blank":
                    blank_cols.add((pno, cno))
                    continue
                cells = col.get("cells") or col.get("chars") or []
                pages_map[pno][cno].extend(cells)
    else:
        flat = data.get("chars") or data.get("cells") or []
        for item in flat:
            pno = item.get("page")
            cno = item.get("col")
            if pno is None or cno is None:
                addr = item.get("a") or item.get("coord") or ""
                parts = str(addr).split(":")
                if len(parts) >= 3:
                    if pno is None and parts[0].lstrip("-").isdigit():
                        pno = int(parts[0])
                    if cno is None and parts[1].lstrip("-").isdigit():
                        cno = int(parts[1])
            if pno is None or cno is None:
                continue
            pages_map[int(pno)][int(cno)].append(item)

    out: list[BookPage] = []
    for pno in sorted(pages_map):
        bp = BookPage(vol=vol, page=pno)
        cols_dict = pages_map[pno]
        for cno in sorted(cols_dict):
            if (pno, cno) in blank_cols:
                continue
            cells = cols_dict[cno]
            sig = sig_from_cells(cells)
            if sig.n_total == 0:
                continue
            bp.cols[cno] = sig
            txt = han_only("".join(_cell_char(c) for c in cells if not is_skipped_cell(c)))
            if txt:
                bp.texts[cno] = txt
        bp.full_text = "".join(bp.texts[k] for k in sorted(bp.texts))
        bp.ng = ngrams(bp.full_text)
        out.append(bp)
    return out


def build_ngram_index(
    halves: list[DzgHalf],
    *,
    use_zm: bool = False,
) -> dict[str, list[int]]:
    inv: dict[str, list[int]] = defaultdict(list)
    for h in halves:
        if h.cover:
            continue
        ngs = h.zm_ng if use_zm else h.ng
        if not ngs:
            continue
        for g in ngs:
            inv[g].append(h.idx)
    return {g: ps for g, ps in inv.items() if len(ps) <= _MAX_POSTING}


def _candidate_halves(
    page_ng: set[str],
    halves: list[DzgHalf],
    inv: dict[str, list[int]],
    *,
    use_zm: bool = False,
    cand_k: int = _CAND_K,
) -> list[tuple[int, float]]:
    if not page_ng:
        return []
    hits: Counter[int] = Counter()
    for g in page_ng:
        for hidx in inv.get(g, ()):
            hits[hidx] += 1
    if not hits:
        return []
    n_pg = len(page_ng)
    out: list[tuple[int, float]] = []
    for hidx, _ in hits.most_common(cand_k):
        h_ng = halves[hidx].zm_ng if use_zm else halves[hidx].ng
        conf = len(page_ng & h_ng) / n_pg
        out.append((hidx, conf))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out


def align_volume_pages(
    pages: list[BookPage],
    halves: list[DzgHalf],
    body_inv: dict[str, list[int]],
    zm_inv: dict[str, list[int]],
    *,
    min_conf: float = _MIN_PAGE_CONF,
) -> dict[int, tuple[str, int | None, float]]:
    """Return `{page_no: (status, half_idx_or_None, conf)}`.

    `status` is one of: `aligned`, `roster_skip`, `skip_nonbody`, `unaligned`.
    """
    result: dict[int, tuple[str, int | None, float]] = {}
    body_pages: list[tuple[int, BookPage, list[tuple[int, float]]]] = []

    for i, bp in enumerate(pages):
        if not bp.full_text or not bp.ng:
            # Check empty/very short pages; non-body.
            result[bp.page] = ("skip_nonbody", None, 0.0)
            continue
        cands = _candidate_halves(bp.ng, halves, body_inv, use_zm=False)
        body_pages.append((i, bp, cands))

    # Sparse monotonic DP over edges (seq_pos, hidx, conf).
    edges: list[tuple[int, int, float]] = []
    best_raw: dict[int, tuple[int | None, float]] = {}
    for seq_idx, (_, bp, cands) in enumerate(body_pages):
        if cands:
            best_raw[bp.page] = cands[0]
        else:
            best_raw[bp.page] = (None, 0.0)
        for hidx, conf in cands:
            if conf >= max(_CAND_MIN_CONF, min_conf * 0.7):
                edges.append((seq_idx, hidx, conf))

    assigned: dict[int, tuple[int, float]] = {}
    if edges:
        # Sort edges by (seq_idx, hidx) so predecessors always come earlier.
        edges.sort(key=lambda e: (e[0], e[1]))
        n_e = len(edges)
        dp = [0.0] * n_e
        prev = [-1] * n_e
        best_end = 0
        for j in range(n_e):
            sj, hj, cj = edges[j]
            score = cj
            bp_idx = -1
            for k in range(j - 1, -1, -1):
                sk, hk, _ = edges[k]
                if sk >= sj or hk >= hj:
                    continue
                gap_h = hj - hk - 1
                gap_s = sj - sk - 1
                penalty = 0.005 * min(gap_h, 60) + 0.01 * min(gap_s, 10)
                cand_score = dp[k] + cj - penalty
                if cand_score > score:
                    score = cand_score
                    bp_idx = k
            dp[j] = score
            prev[j] = bp_idx
            if dp[j] > dp[best_end]:
                best_end = j

        cur = best_end
        chain: list[tuple[int, int, float]] = []
        while cur != -1:
            chain.append(edges[cur])
            cur = prev[cur]
        chain.reverse()
        for seq_idx, hidx, conf in chain:
            bp = body_pages[seq_idx][1]
            if conf >= min_conf:
                assigned[bp.page] = (hidx, conf)

    for _, bp, _ in body_pages:
        if bp.page in assigned:
            hidx, conf = assigned[bp.page]
            result[bp.page] = ("aligned", hidx, conf)
            continue
        # Try matching against zm roster columns before marking unaligned.
        zm_cands = _candidate_halves(bp.ng, halves, zm_inv, use_zm=True) if zm_inv else []
        if zm_cands and zm_cands[0][1] >= min_conf:
            result[bp.page] = ("roster_skip", zm_cands[0][0], zm_cands[0][1])
        else:
            raw_h, raw_conf = best_raw.get(bp.page, (None, 0.0))
            result[bp.page] = ("unaligned", raw_h, raw_conf)

    return result


def detect_col_shift(bp: BookPage, half: DzgHalf) -> tuple[int, float]:
    """Check column offset in `(-1, 0, +1)` maximizing mean column Han similarity.

    Returns `(best_offset, best_sim)`. Only returns non-zero offset if it beats
    `offset == 0` by more than `_SHIFT_GAIN` and meets `_SHIFT_MIN_SIM`.
    """
    sims: dict[int, float] = {}
    for off in (-1, 0, 1):
        union_cols = set(bp.cols) | {c - off for c in half.sigs}
        if not union_cols:
            sims[off] = 1.0
            continue
        total = 0.0
        for c in union_cols:
            total += text_sim(bp.texts.get(c, ""), half.texts.get(c + off, ""))
        sims[off] = total / len(union_cols)

    sim_0 = sims[0]
    best_off = 0
    best_sim = sim_0
    for off in (-1, 1):
        if sims[off] > best_sim:
            best_off = off
            best_sim = sims[off]
    if best_off != 0 and best_sim > sim_0 + _SHIFT_GAIN and best_sim >= _SHIFT_MIN_SIM:
        return best_off, best_sim
    return 0, sim_0


def _fmt_runs(runs: tuple[tuple, ...] | None) -> str:
    if not runs:
        return ""
    parts: list[str] = []
    for r in runs:
        if r[0] == "c":
            parts.append(f"c{r[1]}")
        else:
            parts.append(f"n{r[1]}/{r[2]}")
    return "+".join(parts)


def _fmt_slots(slots: tuple[int, ...] | None) -> str:
    if not slots:
        return ""
    return ",".join(str(s) for s in slots)


def _opt_int(v: int | None) -> str:
    return "" if v is None else str(v)


def _col_severity(row: dict[str, Any]) -> tuple[int, float]:
    def _diff(a: int | None, b: int | None) -> int:
        return abs((a or 0) - (b or 0))

    delta = (
        _diff(row["got_total"], row["ref_total"])
        + _diff(row["got_char"], row["ref_char"])
        + _diff(row["got_a"], row["ref_a"])
        + _diff(row["got_b"], row["ref_b"])
    )
    return (delta, 1.0 - float(row["text_sim"]))


def run_audit(
    book_name: str,
    book_dir: Path,
    dz_files: list[Path],
    out_dir: Path,
    *,
    dz_books: set[str] | None = None,
    vols: set[str] | None = None,
    ncol: int = 8,
    min_conf: float = _MIN_PAGE_CONF,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    halves = load_dzg_halves(dz_files, ncol=ncol, dz_books=dz_books)
    body_inv = build_ngram_index(halves, use_zm=False)
    zm_inv = build_ngram_index(halves, use_zm=True)

    char_files = sorted(book_dir.glob("*.char.json"), key=_vol_sort_key)
    if vols is not None:
        vols_norm = {str(int(v)) for v in vols if v.isdigit()}
        filtered = []
        for p in char_files:
            stem = p.name[: -len(".char.json")]
            if stem in vols or (stem.isdigit() and str(int(stem)) in vols_norm):
                filtered.append(p)
        char_files = filtered

    page_rows: list[dict[str, Any]] = []
    col_rows: list[dict[str, Any]] = []
    vol_stats: list[dict[str, Any]] = []
    tag_counts: Counter[str] = Counter()
    page_status_counts: Counter[str] = Counter()

    for cf in char_files:
        vol = cf.name[: -len(".char.json")]
        pages = load_book_volume(cf, vol)
        alignment = align_volume_pages(pages, halves, body_inv, zm_inv, min_conf=min_conf)

        vs = Counter()
        vs_pages = len(pages)
        for bp in pages:
            status, hidx, conf = alignment[bp.page]
            half = halves[hidx] if hidx is not None else None
            dzg_key = half.key if half is not None else ""
            shift = 0
            n_exact = n_mismatch = n_missing = n_extra = n_roster = 0
            n_cols_dzg = len(half.sigs) if half is not None else 0

            if status == "aligned" and half is not None:
                shift, _ = detect_col_shift(bp, half)
                if shift != 0:
                    status = "col_shifted"

            page_status_counts[status] += 1
            vs[f"pg_{status}"] += 1

            if status == "aligned" and half is not None:
                all_cols = sorted(set(bp.cols) | set(half.sigs) | half.zm_cols)
                for cno in all_cols:
                    got = bp.cols.get(cno)
                    ref = half.sigs.get(cno)
                    sim = text_sim(bp.texts.get(cno, ""), half.texts.get(cno, ""))
                    if cno in half.zm_cols:
                        tags = ["roster_skip"]
                        n_roster += 1
                    elif got is None and ref is not None:
                        tags = ["missing_col"]
                        n_missing += 1
                    elif ref is None and got is not None:
                        tags = ["extra_col"]
                        n_extra += 1
                    elif got is None and ref is None:
                        continue
                    else:
                        tags = classify_mismatch(got, ref)
                        if tags == ["exact"]:
                            n_exact += 1
                        else:
                            n_mismatch += 1

                    for t in tags:
                        tag_counts[t] += 1
                        vs[f"tag_{t}"] += 1

                    col_rows.append(
                        {
                            "vol": vol,
                            "page": bp.page,
                            "col": cno,
                            "dzg_key": dzg_key,
                            "tags": tags,
                            "text_sim": sim,
                            "got_char": got.n_char if got else None,
                            "ref_char": ref.n_char if ref else None,
                            "got_a": got.n_a if got else None,
                            "ref_a": ref.n_a if ref else None,
                            "got_b": got.n_b if got else None,
                            "ref_b": ref.n_b if ref else None,
                            "got_total": got.n_total if got else 0,
                            "ref_total": ref.n_total if ref else 0,
                            "got_runs": _fmt_runs(got.runs_sig) if got else "",
                            "ref_runs": _fmt_runs(ref.runs_sig) if ref else "",
                            "got_half_a": _fmt_slots(got.half_a) if got else "",
                            "ref_half_a": _fmt_slots(ref.half_a) if ref else "",
                            "got_half_b": _fmt_slots(got.half_b) if got else "",
                            "ref_half_b": _fmt_slots(ref.half_b) if ref else "",
                            "got_raised": got.raised if got else None,
                            "ref_raised": ref.raised if ref else None,
                        }
                    )
            elif status == "col_shifted" and half is not None:
                for cno in sorted(set(bp.cols) | set(half.sigs)):
                    got = bp.cols.get(cno)
                    ref = half.sigs.get(cno)
                    sim = text_sim(bp.texts.get(cno, ""), half.texts.get(cno + shift, ""))
                    tag_counts["col_shifted"] += 1
                    vs["tag_col_shifted"] += 1
                    col_rows.append(
                        {
                            "vol": vol,
                            "page": bp.page,
                            "col": cno,
                            "dzg_key": dzg_key,
                            "tags": ["col_shifted"],
                            "text_sim": sim,
                            "got_char": got.n_char if got else None,
                            "ref_char": ref.n_char if ref else None,
                            "got_a": got.n_a if got else None,
                            "ref_a": ref.n_a if ref else None,
                            "got_b": got.n_b if got else None,
                            "ref_b": ref.n_b if ref else None,
                            "got_total": got.n_total if got else 0,
                            "ref_total": ref.n_total if ref else 0,
                            "got_runs": _fmt_runs(got.runs_sig) if got else "",
                            "ref_runs": _fmt_runs(ref.runs_sig) if ref else "",
                            "got_half_a": _fmt_slots(got.half_a) if got else "",
                            "ref_half_a": _fmt_slots(ref.half_a) if ref else "",
                            "got_half_b": _fmt_slots(got.half_b) if got else "",
                            "ref_half_b": _fmt_slots(ref.half_b) if ref else "",
                            "got_raised": got.raised if got else None,
                            "ref_raised": ref.raised if ref else None,
                        }
                    )
            elif status == "roster_skip" and half is not None:
                for cno in sorted(bp.cols):
                    got = bp.cols.get(cno)
                    n_roster += 1
                    tag_counts["roster_skip"] += 1
                    vs["tag_roster_skip"] += 1
                    col_rows.append(
                        {
                            "vol": vol,
                            "page": bp.page,
                            "col": cno,
                            "dzg_key": dzg_key,
                            "tags": ["roster_skip"],
                            "text_sim": text_sim(bp.texts.get(cno, ""), half.zm_texts.get(cno, "")),
                            "got_char": got.n_char if got else None,
                            "ref_char": None,
                            "got_a": got.n_a if got else None,
                            "ref_a": None,
                            "got_b": got.n_b if got else None,
                            "ref_b": None,
                            "got_total": got.n_total if got else 0,
                            "ref_total": 0,
                            "got_runs": _fmt_runs(got.runs_sig) if got else "",
                            "ref_runs": "",
                            "got_half_a": _fmt_slots(got.half_a) if got else "",
                            "ref_half_a": "",
                            "got_half_b": _fmt_slots(got.half_b) if got else "",
                            "ref_half_b": "",
                            "got_raised": got.raised if got else None,
                            "ref_raised": None,
                        }
                    )

            page_rows.append(
                {
                    "vol": vol,
                    "page": bp.page,
                    "status": status,
                    "dzg_key": dzg_key,
                    "page_conf": conf,
                    "shift": shift,
                    "n_cols_book": len(bp.cols),
                    "n_cols_dzg": n_cols_dzg,
                    "n_exact": n_exact,
                    "n_mismatch": n_mismatch,
                    "n_missing": n_missing,
                    "n_extra": n_extra,
                    "n_roster": n_roster,
                }
            )
            vs["n_exact"] += n_exact
            vs["n_mismatch"] += n_mismatch
            vs["n_missing"] += n_missing
            vs["n_extra"] += n_extra

        vol_stats.append({"vol": vol, "n_pages": vs_pages, **vs})

    pages_tsv = out_dir / f"{book_name}_pages.tsv"
    with open(pages_tsv, "w", encoding="utf-8") as f:
        f.write(
            "vol\tpage\tstatus\tdzg_key\tpage_conf\tshift\t"
            "n_cols_book\tn_cols_dzg\tn_exact\tn_mismatch\tn_missing\tn_extra\tn_roster\n"
        )
        for r in page_rows:
            f.write(
                f"{r['vol']}\t{r['page']}\t{r['status']}\t{r['dzg_key']}\t"
                f"{r['page_conf']:.4f}\t{r['shift']}\t{r['n_cols_book']}\t{r['n_cols_dzg']}\t"
                f"{r['n_exact']}\t{r['n_mismatch']}\t{r['n_missing']}\t{r['n_extra']}\t{r['n_roster']}\n"
            )

    cols_tsv = out_dir / f"{book_name}_cols.tsv"
    with open(cols_tsv, "w", encoding="utf-8") as f:
        f.write(
            "vol\tpage\tcol\tdzg_key\ttags\ttext_sim\t"
            "got_char\tref_char\tgot_a\tref_a\tgot_b\tref_b\t"
            "got_runs\tref_runs\tgot_half_a\tref_half_a\tgot_half_b\tref_half_b\t"
            "got_raised\tref_raised\n"
        )
        for r in col_rows:
            f.write(
                f"{r['vol']}\t{r['page']}\t{r['col']}\t{r['dzg_key']}\t"
                f"{','.join(r['tags'])}\t{r['text_sim']:.4f}\t"
                f"{_opt_int(r['got_char'])}\t{_opt_int(r['ref_char'])}\t"
                f"{_opt_int(r['got_a'])}\t{_opt_int(r['ref_a'])}\t"
                f"{_opt_int(r['got_b'])}\t{_opt_int(r['ref_b'])}\t"
                f"{r['got_runs']}\t{r['ref_runs']}\t"
                f"{r['got_half_a']}\t{r['ref_half_a']}\t"
                f"{r['got_half_b']}\t{r['ref_half_b']}\t"
                f"{_opt_int(r['got_raised'])}\t{_opt_int(r['ref_raised'])}\n"
            )

    total_exact = sum(vs["n_exact"] for vs in vol_stats)
    total_mismatch = sum(vs["n_mismatch"] for vs in vol_stats)
    total_missing = sum(vs["n_missing"] for vs in vol_stats)
    total_extra = sum(vs["n_extra"] for vs in vol_stats)
    total_body_cols = total_exact + total_mismatch + total_missing + total_extra
    exact_rate = (100.0 * total_exact / total_body_cols) if total_body_cols else 0.0

    summary_md = out_dir / f"{book_name}_summary.md"
    lines: list[str] = [
        f"# Structural Audit: {book_name}",
        "",
        f"- Daizhige halves loaded: {len(halves)} (filter `dz_books`: "
        f"{', '.join(sorted(dz_books)) if dz_books else 'ALL'})",
        f"- Volumes audited: {len(vol_stats)}",
        f"- `ncol`: {ncol}, `min_page_conf`: {min_conf}",
        "",
        "## Page Totals",
        "",
        f"- Total pages: {len(page_rows)}",
        f"- `aligned`: {page_status_counts['aligned']}",
        f"- `col_shifted`: {page_status_counts['col_shifted']}",
        f"- `roster_skip`: {page_status_counts['roster_skip']}",
        f"- `skip_nonbody`: {page_status_counts['skip_nonbody']}",
        f"- `unaligned`: {page_status_counts['unaligned']}",
        "",
        "## Column Totals (Aligned, Non-Shifted, Non-Roster)",
        "",
        f"- Total audited columns: {total_body_cols}",
        f"- `exact`: {total_exact} ({exact_rate:.2f}%)",
        f"- `mismatch`: {total_mismatch}",
        f"- `missing_col`: {total_missing}",
        f"- `extra_col`: {total_extra}",
        f"- `roster_skip` columns: {tag_counts['roster_skip']}",
        f"- `col_shifted` columns: {tag_counts['col_shifted']}",
        "",
        "## Per-Volume Breakdown",
        "",
        "| vol | pages | aligned | col_shifted | roster_skip | skip_nonbody | unaligned | exact | mismatch | missing | extra |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for vs in vol_stats:
        lines.append(
            f"| {vs['vol']} | {vs['n_pages']} | {vs.get('pg_aligned', 0)} | "
            f"{vs.get('pg_col_shifted', 0)} | {vs.get('pg_roster_skip', 0)} | "
            f"{vs.get('pg_skip_nonbody', 0)} | {vs.get('pg_unaligned', 0)} | "
            f"{vs.get('n_exact', 0)} | {vs.get('n_mismatch', 0)} | "
            f"{vs.get('n_missing', 0)} | {vs.get('n_extra', 0)} |"
        )

    lines.extend(["", "## Tag Counts", "", "| tag | count |", "|---|---:|"])
    for tag, cnt in sorted(tag_counts.items(), key=lambda x: (-x[1], x[0])):
        lines.append(f"| `{tag}` | {cnt} |")

    for tag in _MAJOR_TAGS:
        matching = [r for r in col_rows if tag in r["tags"]]
        if not matching:
            continue
        matching.sort(key=_col_severity, reverse=True)
        lines.extend(
            [
                "",
                f"## Top {min(20, len(matching))} Worst Columns: `{tag}`",
                "",
                "| vol | page | col | dzg_key | tags | sim | char (g/r) | a (g/r) | b (g/r) | runs (g vs r) |",
                "|---|---:|---:|---|---|---:|---|---|---|---|",
            ]
        )
        for r in matching[:20]:
            lines.append(
                f"| {r['vol']} | {r['page']} | {r['col']} | {r['dzg_key']} | "
                f"{','.join(r['tags'])} | {r['text_sim']:.3f} | "
                f"{_opt_int(r['got_char'])}/{_opt_int(r['ref_char'])} | "
                f"{_opt_int(r['got_a'])}/{_opt_int(r['ref_a'])} | "
                f"{_opt_int(r['got_b'])}/{_opt_int(r['ref_b'])} | "
                f"`{r['got_runs']}` vs `{r['ref_runs']}` |"
            )

    summary_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "pages": page_rows,
        "cols": col_rows,
        "vol_stats": vol_stats,
        "tag_counts": dict(tag_counts),
        "page_status_counts": dict(page_status_counts),
        "summary_md": summary_md,
        "pages_tsv": pages_tsv,
        "cols_tsv": cols_tsv,
    }


def _parse_csv(val: str | None) -> list[str] | None:
    if not val:
        return None
    items = [x.strip() for x in val.split(",") if x.strip()]
    return items or None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Full-corpus structural audit against daizhige JSONL.")
    ap.add_argument("--book-name", required=True)
    ap.add_argument("--book-dir", required=True, type=Path)
    ap.add_argument("--dz-files", required=True, help="Comma-separated daizhige JSONL paths.")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--dz-books", default=None, help="Comma-separated exact book.name matches.")
    ap.add_argument("--vols", default=None, help="Comma-separated volume stems (e.g. 001,002).")
    ap.add_argument("--ncol", type=int, default=8)
    ap.add_argument("--min-conf", type=float, default=_MIN_PAGE_CONF)
    args = ap.parse_args(argv)

    dz_files = [Path(p) for p in (_parse_csv(args.dz_files) or [])]
    if not dz_files:
        ap.error("--dz-files must specify at least one file")
    dz_books_list = _parse_csv(args.dz_books)
    vols_list = _parse_csv(args.vols)

    res = run_audit(
        book_name=args.book_name,
        book_dir=args.book_dir,
        dz_files=dz_files,
        out_dir=args.out_dir,
        dz_books=set(dz_books_list) if dz_books_list else None,
        vols=set(vols_list) if vols_list else None,
        ncol=args.ncol,
        min_conf=args.min_conf,
    )
    print(
        f"[{args.book_name}] pages={len(res['pages'])} "
        f"aligned={res['page_status_counts'].get('aligned', 0)} "
        f"col_shifted={res['page_status_counts'].get('col_shifted', 0)} "
        f"roster_skip={res['page_status_counts'].get('roster_skip', 0)} "
        f"unaligned={res['page_status_counts'].get('unaligned', 0)} "
        f"exact={res['tag_counts'].get('exact', 0)} "
        f"out={args.out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
