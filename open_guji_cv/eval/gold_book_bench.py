# -*- coding: utf-8 -*-
"""Gold-book regression benchmark, Wilson 95% CI, and per-gate 3-number closure (CV4).

Pure read-only module: zero database, zero network, zero ML dependencies.
Computes:
- Exact Wilson score interval (`wilson_ci`).
- Per-gate 3-number closure (`GATE_HIT` / `GATE_CONFIRMED` / `GATE_OVERRIDDEN`)
  by walking `evidence.trail_base` + `evidence.trail` demotion steps.
- Gold-slice evaluation (`evaluate_gold_slice`) with strict `None` + `MISSING`
  semantics for unavailable or non-unbiased rates.
- CV0 TVQ formatting (`format_gold_tvq`) matching `eval/decide_stats.py::to_tvq`.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

import yaml

from ..core.decide_names import ADMIT_STEPS, final_page_dict

_GOLD_BOOKS_PATH = Path(__file__).resolve().parents[2] / "config" / "gold_books.yaml"
_DEFAULT_Z_95 = 1.959963984540054


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 6) if b else None


def _cell_id(rec: Mapping[str, Any]) -> str:
    return str(rec.get("id") or rec.get("cell_id") or "")


def _norm_gold(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val)
    return s if s else None


def _chars_match(
    a: str | None,
    b: str | None,
    same_semantic_variant: Callable[[str, str], bool] | None = None,
) -> tuple[bool, bool]:
    """Return `(matched, is_variant_diff)` for two character strings."""
    if not a or not b:
        return False, False
    if a == b:
        return True, False
    if same_semantic_variant is not None and bool(same_semantic_variant(a, b)):
        return True, True
    return False, False


def _trail_steps(rec: Mapping[str, Any]) -> tuple[str | None, list[Any]]:
    ev = rec.get("evidence")
    ev_dict = ev if isinstance(ev, Mapping) else {}
    tb = ev_dict.get("trail_base")
    if isinstance(tb, (list, tuple)) and len(tb) >= 2:
        base_char: str | None = tb[1] if isinstance(tb[1], str) and tb[1] else None
    else:
        raw_ch = rec.get("char")
        base_char = raw_ch if isinstance(raw_ch, str) and raw_ch else None
    raw_trail = ev_dict.get("trail") or ()
    steps = list(raw_trail) if isinstance(raw_trail, (list, tuple)) else []
    return base_char, steps


def _pre_demote_info(rec: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """Walk `trail_base` + `trail` and return `(pre_char, last_minus_gate)`."""
    cur_char, steps = _trail_steps(rec)
    last_minus_gate: str | None = None
    last_pre_char: str | None = None
    for step in steps:
        if not (isinstance(step, (list, tuple)) and len(step) >= 2):
            continue
        gate = str(step[0])
        act = str(step[1])
        post_raw = step[2] if len(step) >= 3 else None
        post_char = post_raw if isinstance(post_raw, str) and post_raw else None
        if act == "-":
            last_minus_gate = gate
            last_pre_char = cur_char if cur_char is not None else post_char
        cur_char = post_char
    if last_minus_gate is not None:
        return last_pre_char, last_minus_gate
    raw_ch = rec.get("char")
    fallback = raw_ch if isinstance(raw_ch, str) and raw_ch else cur_char
    return fallback, None


def wilson_ci(
    errors: int,
    n: int,
    z: float = _DEFAULT_Z_95,
) -> tuple[float | None, float | None]:
    """Exact Wilson score confidence interval for binomial error rate.

    Returns `(None, None)` when `n <= 0`.
    """
    if n <= 0:
        return (None, None)
    if errors < 0 or errors > n:
        raise ValueError(f"errors must be in [0, n], got errors={errors}, n={n}")
    p = errors / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    lo = 0.0 if errors == 0 else max(0.0, center - half)
    hi = 1.0 if errors == n else min(1.0, center + half)
    return (lo, hi)


def load_gold_books(path: Path | None = None) -> list[dict[str, Any]]:
    """Load mature gold / silver-gold book entries from `config/gold_books.yaml`."""
    target = Path(path) if path is not None else _GOLD_BOOKS_PATH
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    books = raw.get("books") or []
    if not isinstance(books, list):
        raise ValueError(f"Expected 'books' list in {target}")
    return [dict(item) for item in books if isinstance(item, Mapping)]


def load_pack_recs(pack_dir: str | Path, *, vol: str = "") -> list[dict[str, Any]]:
    """Read-only loader for `char_decide` (preferred) / `seed_admit` page records."""
    base = Path(pack_dir)
    vol_dir: Path | None = None
    for step in ADMIT_STEPS:
        if (base / step).is_dir():
            vol_dir = base
            break
    if vol_dir is None and vol:
        sub = base / vol
        for step in ADMIT_STEPS:
            if (sub / step).is_dir():
                vol_dir = sub
                break
    if vol_dir is None:
        raise FileNotFoundError(f"No char_decide or seed_admit directory found under {base}")

    by_name: dict[str, Path] = {}
    for step in ADMIT_STEPS:
        step_dir = vol_dir / step
        if not step_dir.is_dir():
            continue
        for pf in sorted(step_dir.glob("p*.json")):
            if pf.name not in by_name:
                by_name[pf.name] = pf

    recs: list[dict[str, Any]] = []
    for pname in sorted(by_name):
        raw_doc = json.loads(by_name[pname].read_text(encoding="utf-8"))
        if not isinstance(raw_doc, dict):
            continue
        page = final_page_dict(raw_doc, strict=False)
        for col in page.get("columns") or ():
            if not isinstance(col, Mapping):
                continue
            for rec in col.get("chars") or ():
                if isinstance(rec, Mapping):
                    recs.append(dict(rec))
    return recs


def compute_gate_3num(
    recs: Iterable[Mapping[str, Any]],
    gold_chars: Mapping[str, str],
    *,
    same_semantic_variant: Callable[[str, str], bool] | None = None,
) -> dict[str, dict[str, int]]:
    """Compute per-gate 3-number closure from `evidence.trail_base` + `evidence.trail`.

    For every demotion step `(gate, "-", ...)` where `cell_id` has a gold char `g`:
    - `hit += 1`
    - `confirmed += 1` if `pre_char` matches `g` (false hold / 误拦)
    - `overridden += 1` otherwise (true hold / 真拦)

    When gold is missing for the cell, increments `hit_unlabeled`.
    """
    out: dict[str, dict[str, int]] = {}
    for rec in recs:
        cid = _cell_id(rec)
        gold_char = _norm_gold(gold_chars.get(cid)) if cid else None
        cur_char, steps = _trail_steps(rec)
        for step in steps:
            if not (isinstance(step, (list, tuple)) and len(step) >= 2):
                continue
            gate = str(step[0])
            act = str(step[1])
            post_raw = step[2] if len(step) >= 3 else None
            post_char = post_raw if isinstance(post_raw, str) and post_raw else None
            if act == "-":
                pre_char = cur_char if cur_char is not None else post_char
                entry = out.setdefault(
                    gate,
                    {"hit": 0, "confirmed": 0, "overridden": 0, "hit_unlabeled": 0},
                )
                if gold_char is None:
                    entry["hit_unlabeled"] += 1
                else:
                    entry["hit"] += 1
                    matched, _is_var = _chars_match(pre_char, gold_char, same_semantic_variant)
                    if matched:
                        entry["confirmed"] += 1
                    else:
                        entry["overridden"] += 1
            cur_char = post_char
    return dict(sorted(out.items()))


def evaluate_gold_slice(
    recs: Iterable[Mapping[str, Any]],
    gold_chars: Mapping[str, str],
    *,
    ws: str = "",
    vol: str = "",
    same_semantic_variant: Callable[[str, str], bool] | None = None,
    unbiased_sample: bool = False,
    ts: str | None = None,
) -> dict[str, Any]:
    """Evaluate decision records against a gold character map."""
    rec_list = list(recs)
    total_cells = len(rec_list)
    admitted_cells = 0
    pending_cells = 0

    gold_total_cells = 0
    gold_match_cells = 0
    wrong_admit_cells = 0
    false_hold_cells = 0
    true_hold_cells = 0
    variant_diff_cells = 0
    mismatches: list[dict[str, Any]] = []

    for rec in rec_list:
        cid = _cell_id(rec)
        is_admitted = bool(rec.get("admit") and rec.get("char"))
        pred_char = str(rec.get("char")) if is_admitted else None
        if is_admitted:
            admitted_cells += 1
        else:
            pending_cells += 1

        gold_char = _norm_gold(gold_chars.get(cid)) if cid else None
        if gold_char is None:
            continue
        gold_total_cells += 1

        pre_char, last_minus_gate = _pre_demote_info(rec)
        channel = rec.get("channel")

        if is_admitted:
            matched, is_var = _chars_match(pred_char, gold_char, same_semantic_variant)
            if matched:
                gold_match_cells += 1
                if is_var:
                    variant_diff_cells += 1
                    mismatches.append(
                        {
                            "cell_id": cid,
                            "category": "variant_diff",
                            "pred_char": pred_char,
                            "gold_char": gold_char,
                            "channel": channel,
                            "pre_char": pre_char,
                            "last_minus_gate": last_minus_gate,
                        }
                    )
            else:
                wrong_admit_cells += 1
                mismatches.append(
                    {
                        "cell_id": cid,
                        "category": "wrong_admit",
                        "pred_char": pred_char,
                        "gold_char": gold_char,
                        "channel": channel,
                        "pre_char": pre_char,
                        "last_minus_gate": last_minus_gate,
                    }
                )
        else:
            matched, _is_var = _chars_match(pre_char, gold_char, same_semantic_variant)
            if matched:
                false_hold_cells += 1
                mismatches.append(
                    {
                        "cell_id": cid,
                        "category": "false_hold",
                        "pred_char": pred_char,
                        "gold_char": gold_char,
                        "channel": channel,
                        "pre_char": pre_char,
                        "last_minus_gate": last_minus_gate,
                    }
                )
            else:
                true_hold_cells += 1

    admitted_gold_n = gold_match_cells + wrong_admit_cells
    pending_gold_n = false_hold_cells + true_hold_cells
    gold_match_rate = _rate(gold_match_cells, admitted_gold_n)
    wrong_admit_rate = _rate(wrong_admit_cells, admitted_gold_n)
    ci_lo, ci_hi = wilson_ci(wrong_admit_cells, admitted_gold_n)
    unbiased_error_rate = wrong_admit_rate if (unbiased_sample and admitted_gold_n > 0) else None

    gate_3num = compute_gate_3num(
        rec_list,
        gold_chars,
        same_semantic_variant=same_semantic_variant,
    )

    return {
        "ws": ws,
        "vol": vol,
        "ts": ts,
        "unbiased_sample": bool(unbiased_sample),
        "total_cells": total_cells,
        "gold_total_cells": gold_total_cells,
        "admitted_cells": admitted_cells,
        "pending_cells": pending_cells,
        "admitted_gold_cells": admitted_gold_n,
        "pending_gold_cells": pending_gold_n,
        "admit_rate": _rate(admitted_cells, total_cells),
        "review_rate": _rate(pending_cells, total_cells),
        "gold_match_cells": gold_match_cells,
        "gold_match_rate": gold_match_rate,
        "wrong_admit_cells": wrong_admit_cells,
        "wrong_admit_rate": wrong_admit_rate,
        "wrong_admit_wilson95_lo": ci_lo,
        "wrong_admit_wilson95_hi": ci_hi,
        "unbiased_error_rate": unbiased_error_rate,
        "false_hold_cells": false_hold_cells,
        "true_hold_cells": true_hold_cells,
        "variant_diff_cells": variant_diff_cells,
        "gold_suspect_cells": 0,
        "gate_3num": gate_3num,
        "mismatches": mismatches,
    }


def _tvq_row(
    *,
    ts: str,
    ws: str,
    vol: str,
    signal: str,
    value: float | int | None,
    n: int | None,
    unit: str,
    src: str,
    window: str = "latest",
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    missing = value is None
    if missing:
        quality = "MISSING"
    elif unit == "ratio" and (n or 0) < 20:
        quality = "UNCERTAIN"
    else:
        quality = "GOOD"
    eff_detail: dict[str, Any] = dict(detail or {})
    if missing and "note" not in eff_detail:
        eff_detail["note"] = "missing or denominator=0"
    return {
        "ts": ts,
        "tag": f"BOOK.{ws}.{vol}.DEC.{signal}",
        "value": None if missing else value,
        "n": n,
        "window": window,
        "unit": unit,
        "quality": quality,
        "src": src,
        "detail": eff_detail,
    }


def format_gold_tvq(
    report: Mapping[str, Any],
    *,
    ts: str | None = None,
    src: str = "cv4_gold_book_bench@v1",
) -> list[dict[str, Any]]:
    """Emit strict CV0 `BOOK.<ws>.<vol>.DEC.*` TVQ rows from `evaluate_gold_slice`."""
    ws = str(report.get("ws") or "unknown")
    vol = str(report.get("vol") or "all")
    eff_ts = ts or report.get("ts") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    admitted_gold_n = report.get("admitted_gold_cells")
    if admitted_gold_n is None:
        admitted_gold_n = int(report.get("gold_match_cells") or 0) + int(report.get("wrong_admit_cells") or 0)
    pending_gold_n = report.get("pending_gold_cells")
    if pending_gold_n is None:
        pending_gold_n = int(report.get("false_hold_cells") or 0) + int(report.get("true_hold_cells") or 0)
    gold_total_n = int(report.get("gold_total_cells") or 0)
    unbiased = bool(report.get("unbiased_sample"))

    rows: list[dict[str, Any]] = [
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_MATCH_RATE",
            value=report.get("gold_match_rate"),
            n=admitted_gold_n,
            unit="ratio",
            src=src,
            detail={"matched": report.get("gold_match_cells"), "variant_diff": report.get("variant_diff_cells")},
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_WRONG_ADMIT_CELLS",
            value=report.get("wrong_admit_cells"),
            n=admitted_gold_n,
            unit="count",
            src=src,
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_WRONG_ADMIT_RATE",
            value=report.get("wrong_admit_rate"),
            n=admitted_gold_n,
            unit="ratio",
            src=src,
            detail={
                "wilson95_lo": report.get("wrong_admit_wilson95_lo"),
                "wilson95_hi": report.get("wrong_admit_wilson95_hi"),
            },
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_WRONG_ADMIT_WILSON95_HI",
            value=report.get("wrong_admit_wilson95_hi"),
            n=admitted_gold_n,
            unit="ratio",
            src=src,
            detail={"wilson95_lo": report.get("wrong_admit_wilson95_lo")},
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_FALSE_HOLD_CELLS",
            value=report.get("false_hold_cells"),
            n=pending_gold_n,
            unit="count",
            src=src,
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_TRUE_HOLD_CELLS",
            value=report.get("true_hold_cells"),
            n=pending_gold_n,
            unit="count",
            src=src,
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="GOLD_SUSPECT_CELLS",
            value=report.get("gold_suspect_cells"),
            n=gold_total_n,
            unit="count",
            src=src,
        ),
        _tvq_row(
            ts=eff_ts,
            ws=ws,
            vol=vol,
            signal="UNBIASED_ERROR_RATE",
            value=report.get("unbiased_error_rate") if unbiased else None,
            n=admitted_gold_n if unbiased else None,
            unit="ratio",
            src=src,
            detail={
                "unbiased_sample": unbiased,
                **({} if unbiased else {"note": "not an unbiased sample"}),
            },
        ),
    ]

    for gate, counts in sorted((report.get("gate_3num") or {}).items()):
        gsig = str(gate).upper().replace(".", "_").replace("-", "_")
        hit = int(counts.get("hit") or 0)
        hit_unl = int(counts.get("hit_unlabeled") or 0)
        confirmed = int(counts.get("confirmed") or 0)
        overridden = int(counts.get("overridden") or 0)
        rows.append(
            _tvq_row(
                ts=eff_ts,
                ws=ws,
                vol=vol,
                signal=f"GATE_HIT_{gsig}",
                value=hit,
                n=hit + hit_unl,
                unit="count",
                src=src,
                detail={"gate": gate, "hit_unlabeled": hit_unl},
            )
        )
        rows.append(
            _tvq_row(
                ts=eff_ts,
                ws=ws,
                vol=vol,
                signal=f"GATE_CONFIRMED_{gsig}",
                value=confirmed,
                n=hit,
                unit="count",
                src=src,
                detail={"gate": gate},
            )
        )
        rows.append(
            _tvq_row(
                ts=eff_ts,
                ws=ws,
                vol=vol,
                signal=f"GATE_OVERRIDDEN_{gsig}",
                value=overridden,
                n=hit,
                unit="count",
                src=src,
                detail={"gate": gate},
            )
        )
    return rows
