#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Thin read-only CLI for gold-book regression benchmarking (CV4)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from open_guji_cv.eval.gold_book_bench import (
    evaluate_gold_slice,
    format_gold_tvq,
    load_gold_books,
    load_pack_recs,
)


def _load_gold_chars(path: str | Path) -> dict[str, str]:
    raw: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        inner = raw.get("gold_chars") if isinstance(raw.get("gold_chars"), dict) else raw
        return {str(k): str(v) for k, v in inner.items() if v}
    if isinstance(raw, list):
        out: dict[str, str] = {}
        for item in raw:
            if not isinstance(item, dict):
                continue
            cid = item.get("cell_id") or item.get("id")
            ch = item.get("gold_char") or item.get("char")
            if cid and ch:
                out[str(cid)] = str(ch)
        return out
    raise ValueError(f"--gold-json must be a JSON object or list: {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only gold-book benchmark with Wilson 95% CI and per-gate 3-number closure (CV4).",
    )
    parser.add_argument("--pack-dir", default=None, help="Volume product dir (or parent containing --vol).")
    parser.add_argument("--ws", default="", help="Workspace / book ID label (e.g. 96mid1ogzk).")
    parser.add_argument("--vol", default="", help="Volume label (e.g. 01).")
    parser.add_argument("--gold-json", default=None, help="JSON mapping cell_id -> gold char.")
    parser.add_argument("--out-json", default=None, help="Optional output path for full JSON report.")
    parser.add_argument("--out-jsonl", default=None, help="Optional output path for CV0 TVQ JSONL rows.")
    parser.add_argument(
        "--unbiased",
        action="store_true",
        help="Mark sample as unbiased so UNBIASED_ERROR_RATE is populated.",
    )
    parser.add_argument(
        "--registry",
        default=None,
        help="Optional path to gold_books.yaml registry (defaults to config/gold_books.yaml).",
    )
    args = parser.parse_args(argv)

    registry_path = Path(args.registry) if args.registry else None
    books = load_gold_books(registry_path) if (args.registry or not args.pack_dir) else []
    book_meta = next((b for b in books if str(b.get("ws") or "") == args.ws), None) if args.ws else None

    if not args.pack_dir:
        if args.out_json:
            out_path = Path(args.out_json)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps({"books": books}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"gold_books={len(books)}")
        for b in books:
            print(f"  ws={b.get('ws')} tier={b.get('tier')} name={b.get('name')}")
        return 0

    if not args.gold_json:
        parser.error("--gold-json is required when --pack-dir is given")

    recs = load_pack_recs(args.pack_dir, vol=args.vol)
    gold_chars = _load_gold_chars(args.gold_json)
    report = evaluate_gold_slice(
        recs,
        gold_chars,
        ws=args.ws,
        vol=args.vol,
        unbiased_sample=bool(args.unbiased),
    )
    if book_meta is not None:
        report["book_meta"] = book_meta

    tvq_rows = format_gold_tvq(report)

    if args.out_json:
        out_path = Path(args.out_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.out_jsonl:
        jsonl_path = Path(args.out_jsonl)
        jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with jsonl_path.open("w", encoding="utf-8") as fh:
            for row in tvq_rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(
        f"ws={report['ws']} vol={report['vol']} "
        f"gold={report['gold_total_cells']} adm={report['admitted_gold_cells']} "
        f"match={report['gold_match_cells']} wrong={report['wrong_admit_cells']} "
        f"wilson95_hi={report['wrong_admit_wilson95_hi']} "
        f"false_hold={report['false_hold_cells']} true_hold={report['true_hold_cells']} "
        f"unbiased={report['unbiased_error_rate']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
