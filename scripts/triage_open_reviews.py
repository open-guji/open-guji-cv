#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读 CLI：对单册产物执行开放待审分流与聚类压缩，输出 JSON 或终端摘要。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from open_guji_cv.eval.open_review_triage import CLUSTER_KEYS, triage_workspace
from open_guji_cv.steps.admit_policy import load_shadow_scorecard


def _load_open_ids(path: str | None) -> list[str] | None:
    if not path:
        return None
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, dict):
        if "open_ids" in raw and isinstance(raw["open_ids"], list):
            return [str(x) for x in raw["open_ids"]]
        return [str(k) for k in raw.keys()]
    raise ValueError(f"--open-ids-json must be a JSON list or object: {path}")


def _load_origins(path: str | None) -> dict[str, str] | None:
    if not path:
        return None
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"--origins-json must be a JSON object: {path}")
    return {str(k): str(v) for k, v in raw.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only open-review triage and cluster compression (CV4).",
    )
    parser.add_argument("--pack-dir", required=True, help="Volume product directory (or parent containing --book).")
    parser.add_argument("--ws", default="", help="Workspace label for output/clustering.")
    parser.add_argument("--book", default="", help="Book label (defaults to volume dir name).")
    parser.add_argument("--open-ids-json", default=None, help="Optional JSON file listing open cell IDs.")
    parser.add_argument("--origins-json", default=None, help="Optional JSON dict mapping id -> normalized lib_origin.")
    parser.add_argument("--out-json", default=None, help="Optional output path for full JSON report.")
    parser.add_argument(
        "--cluster-key",
        default="ws_pair_reason",
        choices=CLUSTER_KEYS,
        help="Clustering key (default: ws_pair_reason).",
    )
    parser.add_argument("--top-n", type=int, default=25, help="Number of top clusters to include (default: 25).")
    parser.add_argument(
        "--scorecard",
        default=None,
        help="Optional CalibratedScorecard for risk-priority ranking ('bundled' or path to JSON).",
    )
    args = parser.parse_args(argv)

    open_ids = _load_open_ids(args.open_ids_json)
    origins = _load_origins(args.origins_json)
    scorecard = load_shadow_scorecard(args.scorecard) if args.scorecard else None
    report = triage_workspace(
        args.pack_dir,
        ws=args.ws,
        book=args.book,
        open_ids=open_ids,
        origins=origins,
        cluster_key=args.cluster_key,
        top_n=args.top_n,
        scorecard=scorecard,
    )

    if args.out_json:
        out_path = Path(args.out_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cl = report["clusters"]
    summary = (
        f"book={report['book']} ws={report['ws']} dir={report['decide_dir']} "
        f"pages={report['pages_scanned']} open={report['open_cells']}/{report['total_cells']} "
        f"b1_clean={report['b1_strict_dual_clean_count']} "
        f"clusters={cl['total_clusters']} ({cl['key']}) "
        f"ratio={cl['ratio']}x reduction={cl['reduction_pct']}%"
    )
    if "scorer" in report:
        summary += f" high_risk={report['scorer']['high_risk_count']}"
    print(summary)
    for bname, cnt in report["bucket_counts"].items():
        print(f"  {bname}: {cnt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
