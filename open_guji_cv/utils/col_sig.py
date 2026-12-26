# -*- coding: utf-8 -*-
"""Canonical column structural signature (`ColSig`) — pure Python stdlib.

Used by both runtime/CV checks and standalone full-corpus audits against
daizhige JSONL sources (`scripts/dzg_struct_audit.py`) with zero numpy/cv2/scipy
dependencies.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

_ADDR_RE = re.compile(r"^[^:]+:[^:]+:(-?\d+)([ab])?")


def slot_of(pos: int) -> int:
    """Map daizhige 0-based `pos` (negative for raised) to canonical `slot`."""
    return pos + 1 if pos >= 0 else pos


@dataclass(frozen=True)
class ColSig:
    """Structural signature of a single column.

    Fields:
        n_char: Main-body character count (`not sub`).
        n_a: Jiazhu right-side (`a`) character count; `None` if unknown.
        n_b: Jiazhu left-side (`b`) character count; `None` if unknown.
        runs_sig: Merged contiguous run signature:
            `("c", count)` for main chars, `("n", count_a, count_b)` for jiazhu.
            Empty tuple if no chars or if `n_a`/`n_b` is unknown.
        half_a: Sorted slot numbers having ONLY `a`-side jiazhu.
        half_b: Sorted slot numbers having ONLY `b`-side jiazhu.
        raised: Number of raised (negative-slot) rows above main frame.
    """

    n_char: int
    n_a: int | None
    n_b: int | None
    runs_sig: tuple[tuple, ...]
    half_a: tuple[int, ...] = ()
    half_b: tuple[int, ...] = ()
    raised: int = 0
    _has_slots: bool | None = field(default=None, repr=False, compare=False)

    @property
    def n_total(self) -> int:
        return self.n_char + (self.n_a or 0) + (self.n_b or 0)


def _merge_run(runs: list[tuple], item: tuple) -> None:
    if not runs or runs[-1][0] != item[0]:
        runs.append(item)
        return
    prev = runs[-1]
    if item[0] == "c":
        runs[-1] = ("c", prev[1] + item[1])
    else:
        runs[-1] = ("n", prev[1] + item[1], prev[2] + item[2])


def sig_from_dzg_col(col: dict) -> ColSig | None:
    """Build a `ColSig` from a daizhige column dict (`col["runs"]`).

    Returns `None` if the column has zero characters (`n_total == 0`).
    """
    n_char = 0
    n_a = 0
    n_b = 0
    slot_a: set[int] = set()
    slot_b: set[int] = set()
    min_neg: int | None = None
    runs: list[tuple] = []

    for r in col.get("runs", []) or []:
        rtype = r.get("t")
        if rtype == "text":
            s = r.get("s", "") or ""
            if not s:
                continue
            start = int(r.get("start", 0))
            slen = len(s)
            n_char += slen
            for i in range(slen):
                sl = slot_of(start + i)
                if sl < 0 and (min_neg is None or sl < min_neg):
                    min_neg = sl
            _merge_run(runs, ("c", slen))
        elif rtype == "note":
            start = int(r.get("start", 0))
            ra_cnt = 0
            rb_cnt = 0
            for off, s in r.get("r", []) or []:
                if not s:
                    continue
                slen = len(s)
                ra_cnt += slen
                off_i = int(off)
                for i in range(slen):
                    sl = slot_of(start + off_i + i)
                    slot_a.add(sl)
                    if sl < 0 and (min_neg is None or sl < min_neg):
                        min_neg = sl
            for off, s in r.get("l", []) or []:
                if not s:
                    continue
                slen = len(s)
                rb_cnt += slen
                off_i = int(off)
                for i in range(slen):
                    sl = slot_of(start + off_i + i)
                    slot_b.add(sl)
                    if sl < 0 and (min_neg is None or sl < min_neg):
                        min_neg = sl
            if ra_cnt == 0 and rb_cnt == 0:
                continue
            n_a += ra_cnt
            n_b += rb_cnt
            _merge_run(runs, ("n", ra_cnt, rb_cnt))
        elif rtype == "mnc":
            # Each Manchu glyph run occupies 1 full-width cell regardless of Unicode codepoint count.
            start = int(r.get("start", 0))
            n_char += 1
            sl = slot_of(start)
            if sl < 0 and (min_neg is None or sl < min_neg):
                min_neg = sl
            _merge_run(runs, ("c", 1))

    if n_char + n_a + n_b == 0:
        return None

    half_a = tuple(sorted(slot_a - slot_b))
    half_b = tuple(sorted(slot_b - slot_a))
    raised = -min_neg if min_neg is not None else 0
    return ColSig(
        n_char=n_char,
        n_a=n_a,
        n_b=n_b,
        runs_sig=tuple(runs),
        half_a=half_a,
        half_b=half_b,
        raised=raised,
        _has_slots=True,
    )


def _get(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def parse_cell_addr(addr: str | None) -> tuple[int | None, str | None]:
    """Parse `'<page>:<col>:<slot>[a|b]'` into `(slot, sub)`."""
    if not isinstance(addr, str) or not addr:
        return None, None
    m = _ADDR_RE.match(addr)
    if not m:
        return None, None
    return int(m.group(1)), m.group(2)


def is_skipped_cell(item: Any) -> bool:
    """Return True for blank/empty/excluded cells that do not count as chars."""
    kind = _get(item, "kind")
    cell_type = _get(item, "cell_type")
    if kind == "blank" or cell_type in ("blank", "empty"):
        return True
    evidence = _get(item, "evidence")
    if evidence is not None:
        if isinstance(evidence, dict):
            if evidence.get("excluded"):
                return True
        elif isinstance(evidence, str):
            if "excluded" in evidence:
                return True
        else:
            try:
                if "excluded" in evidence:
                    return True
            except TypeError:
                pass
    return False


def _classify_cell(item: Any) -> tuple[str, int | None, bool | int]:
    """Return `(cls, slot, raised_val)` where `cls` is `'c' | 'a' | 'b'`."""
    kind = _get(item, "kind")
    sub = _get(item, "sub")
    slot = _get(item, "slot")
    addr = _get(item, "a")
    if addr is None:
        addr = _get(item, "coord")
    addr_slot, addr_sub = parse_cell_addr(addr)

    if slot is None:
        slot = addr_slot
    elif not isinstance(slot, int):
        try:
            slot = int(slot)
        except (TypeError, ValueError):
            slot = addr_slot

    if kind == "jiazhu_solo":
        cls = "a"
    elif sub == "a" or kind == "jiazhu_a":
        cls = "a"
    elif sub == "b" or kind == "jiazhu_b":
        cls = "b"
    elif addr_sub == "a":
        cls = "a"
    elif addr_sub == "b":
        cls = "b"
    else:
        cls = "c"

    raised_val = _get(item, "raised", 0) or 0
    return cls, slot, raised_val


def sig_from_cells(cells: Iterable[Any]) -> ColSig:
    """Build a `ColSig` from an iterable of cell dicts or objects.

    Supports both `open-guji-cv` `CellRec`/`CharRec` (dicts or objects) and
    `open-guji/book-text` `NNN.char.json` cell dicts (`{'a': 'p:c:s[a|b]', 'c': '...'}`).

    Contiguous jiazhu cells (`a`/`b`/`jiazhu_solo`) are merged into a single
    `("n", count_a, count_b)` run regardless of whether cells are ordered
    all-`a`-then-all-`b` or interleaved slot-by-slot.
    """
    entries: list[tuple[int, str, int | None, bool | int]] = []
    n_char = 0
    n_a = 0
    n_b = 0
    slot_a: set[int] = set()
    slot_b: set[int] = set()
    min_neg: int | None = None
    raised_flag = 0
    has_any_slot = False

    for idx, item in enumerate(cells):
        if is_skipped_cell(item):
            continue
        cls, slot, raised_val = _classify_cell(item)
        if slot is not None:
            has_any_slot = True
            if slot < 0 and (min_neg is None or slot < min_neg):
                min_neg = slot
        if raised_val:
            if isinstance(raised_val, bool):
                raised_flag = max(raised_flag, 1)
            elif isinstance(raised_val, int):
                raised_flag = max(raised_flag, raised_val)

        if cls == "c":
            n_char += 1
        elif cls == "a":
            n_a += 1
            if slot is not None:
                slot_a.add(slot)
        else:
            n_b += 1
            if slot is not None:
                slot_b.add(slot)
        entries.append((idx, cls, slot, raised_val))

    if not entries:
        return ColSig(
            n_char=0,
            n_a=0,
            n_b=0,
            runs_sig=(),
            half_a=(),
            half_b=(),
            raised=0,
            _has_slots=has_any_slot,
        )

    # Sort by slot when every entry carries an integer slot so grouped
    # all-a-then-all-b notes and interleaved notes produce identical runs_sig
    # even if a note's b-side appears displaced.
    all_have_slots = all(e[2] is not None for e in entries)
    if all_have_slots:
        side_ord = {"c": 0, "a": 1, "b": 2}
        ordered = sorted(entries, key=lambda e: (e[2], side_ord[e[1]], e[0]))
    else:
        ordered = entries

    runs: list[tuple] = []
    for _, cls, _, _ in ordered:
        if cls == "c":
            _merge_run(runs, ("c", 1))
        elif cls == "a":
            _merge_run(runs, ("n", 1, 0))
        else:
            _merge_run(runs, ("n", 0, 1))

    half_a = tuple(sorted(slot_a - slot_b))
    half_b = tuple(sorted(slot_b - slot_a))
    raised = -min_neg if min_neg is not None else raised_flag
    return ColSig(
        n_char=n_char,
        n_a=n_a,
        n_b=n_b,
        runs_sig=tuple(runs),
        half_a=half_a,
        half_b=half_b,
        raised=raised,
        _has_slots=has_any_slot,
    )


def _records_slots(sig: ColSig) -> bool:
    if sig._has_slots is not None:
        return sig._has_slots
    return bool(sig.half_a or sig.half_b)


def classify_mismatch(got: ColSig, ref: ColSig) -> list[str]:
    """Compare candidate `got` against reference `ref` and return mismatch tags."""
    n_char_eq = got.n_char == ref.n_char
    n_a_eq = got.n_a == ref.n_a
    n_b_eq = got.n_b == ref.n_b
    runs_eq = got.runs_sig == ref.runs_sig

    count_flip = (
        ref.n_a is not None
        and ref.n_b is not None
        and got.n_a is not None
        and got.n_b is not None
        and got.n_a == ref.n_b
        and got.n_b == ref.n_a
        and got.n_a != got.n_b
    )
    half_flip = bool(
        (got.half_a or got.half_b)
        and (ref.half_a or ref.half_b)
        and set(got.half_a) == set(ref.half_b)
        and set(got.half_b) == set(ref.half_a)
        and set(got.half_a) != set(got.half_b)
    )
    side_flip = count_flip or half_flip

    both_have_slots = _records_slots(got) and _records_slots(ref)
    half_side_mismatch = (
        n_char_eq
        and n_a_eq
        and n_b_eq
        and runs_eq
        and both_have_slots
        and (len(got.half_a), len(got.half_b)) != (len(ref.half_a), len(ref.half_b))
    )

    if n_char_eq and n_a_eq and n_b_eq and runs_eq and not side_flip and not half_side_mismatch:
        return ["exact"]

    tags: list[str] = []
    if got.n_char < ref.n_char:
        tags.append("char_short")
    elif got.n_char > ref.n_char:
        tags.append("char_extra")

    if got.n_a is not None and ref.n_a is not None:
        if got.n_a < ref.n_a:
            tags.append("jz_a_short")
        elif got.n_a > ref.n_a:
            tags.append("jz_a_extra")

    if got.n_b is not None and ref.n_b is not None:
        if got.n_b < ref.n_b:
            tags.append("jz_b_short")
        elif got.n_b > ref.n_b:
            tags.append("jz_b_extra")

    if side_flip:
        tags.append("side_flip")

    if got.n_total == ref.n_total:
        if (
            got.n_char != ref.n_char
            and got.n_a is not None
            and got.n_b is not None
            and ref.n_a is not None
            and ref.n_b is not None
            and (got.n_a + got.n_b) != (ref.n_a + ref.n_b)
        ):
            tags.append("note_vs_char")

        if (
            got.n_char != ref.n_char
            or (ref.n_a is not None and got.n_a != ref.n_a)
            or (ref.n_b is not None and got.n_b != ref.n_b)
            or (ref.runs_sig and got.runs_sig and got.runs_sig != ref.runs_sig)
        ):
            tags.append("cancel_hidden")

    if n_char_eq and n_a_eq and n_b_eq and not runs_eq:
        tags.append("runs_mismatch")

    if half_side_mismatch:
        tags.append("half_side_mismatch")

    if not tags:
        tags.append("runs_mismatch" if not runs_eq else "jz_unknown")

    return tags


def sig_dist(cand: ColSig, ref: ColSig) -> tuple[int, int, int]:
    """Return `(d_total, d_typed, d_runs)` distance; `None` fields contribute 0."""
    d_total = abs(cand.n_total - ref.n_total)
    d_typed = abs(cand.n_char - ref.n_char)
    if cand.n_a is not None and ref.n_a is not None:
        d_typed += abs(cand.n_a - ref.n_a)
    if cand.n_b is not None and ref.n_b is not None:
        d_typed += abs(cand.n_b - ref.n_b)

    if not cand.runs_sig or not ref.runs_sig or cand.runs_sig == ref.runs_sig:
        d_runs = 0
    else:
        d_runs = abs(len(cand.runs_sig) - len(ref.runs_sig)) + sum(
            0 if a == b else 1 for a, b in zip(cand.runs_sig, ref.runs_sig)
        )
    return (d_total, d_typed, d_runs)
