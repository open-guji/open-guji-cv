"""离线扫描字框质量分（`gates/cell_quality.py`），不跑 Step、不写产物、不动指纹。

给已出 v0.1、按规矩不重跑的册，和定阈值、挑人审样本用（CV2 2026-11-30）：读本机已有的 `cell_shrink` 产物（`char_index` 紧框）
与原图，一页一批过字框质量模型，每格四个分 foreign／trunc／merge／split。缺省只写四个分里最大 ≥ `--min` 的格；
人钉的格（row_segment 里整列人定框或带 manual 旗）不打分（`manual`＝1、分数 0）；
`--cols` 另写一张列级表（每列：过 `--flag` 的格数、最大分、分数和）。

用法::

    python scripts/cellq_scan.py -w <工作区> --book <册> [--pages 1-50] [--products <产物根>] [--net cellq_v1] \\
        --out <册>.cellq.tsv [--cols <册>.cellq.cols.tsv]

产物根缺省 `<工作区>/products`。原图按 `RunContext.raw_page`，与 cut_gate 同口径。要 torch 与权重（`guji model fetch`）。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

FIELDS = ("book", "page", "col", "slot", "sub", "id", "manual", "foreign", "trunc", "merge", "split", "max", "bbox_page")
COL_FIELDS = ("book", "page", "col", "n_cells", "n_flag", "col_score", "max", "sum")


def _layer(path: Path, key: str) -> dict | None:
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return d.get(key, d) if isinstance(d, dict) else None


def manual_keys(row_segment: dict) -> set[tuple]:
    """人钉的格（同 `cut_gate.manual_cell_keys`，读 json 字典）：整列人定框记 (col, None, None)，单格带 manual 旗记 (col, slot, sub)。"""
    out: set[tuple] = set()
    for cc in row_segment.get("columns") or []:
        if "manual_cells" in (cc.get("flags") or []):
            out.add((cc["col"], None, None))
        for c in cc.get("cells") or []:
            if "manual" in (c.get("flags") or []):
                out.add((cc["col"], c.get("slot"), c.get("sub") or None))
    return out


def scan_page(net: str, gray, char_index: dict, periods: dict, calib: dict | None = None,
              pinned: set[tuple] | None = None) -> list[dict]:
    """一页 → 每个字格一行（不筛）。`char_index` 是 json 字典（PageChars 口径）。给了列级判官系数表时每行带本列的 `col_score`。
    `pinned`（`manual_keys`）里的人钉格不进模型，分数记 0，行里 `manual`＝1。"""
    from open_guji_cv.gates import cell_quality as cq
    from open_guji_cv.gates.cell_foreign import to_tl
    W = gray.shape[1]
    cols, metas = [], []
    for col in char_index.get("columns") or []:
        chs = [c for c in col.get("chars") or [] if c.get("cell_type") == "char" and c.get("bbox_page")]
        pinned = pinned or set()
        cols.append({"boxes": [to_tl(c["bbox_page"], W) for c in chs], "subs": [bool(c.get("sub")) for c in chs],
                     "period": periods.get(col["col"]),
                     "skip": [(col["col"], None, None) in pinned or (col["col"], c.get("slot"), c.get("sub") or None) in pinned
                              for c in chs]})
        metas.append((col["col"], chs))
    out = []
    if calib is not None:
        scores, wrong = cq.score_page(net, gray, cols, calib=calib)
    else:
        scores, wrong = cq.score_page(net, gray, cols), [None] * len(cols)
    for (cno, chs), cc, sc, pw in zip(metas, cols, scores, wrong):
        for c, s, sk in zip(chs, sc, cc["skip"]):
            out.append({"col": cno, "slot": c["slot"], "sub": c.get("sub") or "", "id": c.get("id") or "", "manual": int(sk),
                        "col_score": "" if pw is None else round(1.0 - pw, 3),
                        **{h: round(float(v), 3) for h, v in zip(cq.HEADS, s)}, "max": round(float(s.max()), 3),
                        "bbox_page": json.dumps([round(float(v), 1) for v in c["bbox_page"]])})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--book", required=True)
    ap.add_argument("--products", default=None)
    ap.add_argument("--pages", default="")
    ap.add_argument("--net", default="cellq_v1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", default=None, help="另写列级表")
    ap.add_argument("--min", type=float, default=0.3, help="只写最大分 ≥ 它的格（0＝全写）")
    ap.add_argument("--flag", type=float, default=0.5, help="列级表里算「过旗」的门槛（同 cut_gate.quality_flag_min）")
    ap.add_argument("--calib", default="", help="列级判官系数表名（同 cut_gate.quality_calib；缺省空＝不出 col_score。随 #2307 带的 keben 表标定有泄漏，不要用）")
    ap.add_argument("--col-flag", type=float, default=0.15, help="列级旗：切错概率 ≥ 它（同 cut_gate.quality_col_flag）")
    a = ap.parse_args(argv)
    os.environ.setdefault("GUJI_WORKSPACE", a.workspace)
    prod = Path(a.products or Path(a.workspace) / "products")
    os.chdir(a.workspace)
    from open_guji_cv.core.book import _expand_pages, load_book
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.gates import cell_quality as cq
    from open_guji_cv.products import kinds as _k  # noqa: F401
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore

    calib = cq.load_calib(a.net, a.calib)
    why = cq.unusable(a.net)
    if why:
        print(f"✗ {why}，算不了", file=sys.stderr)
        return 2
    root = prod / a.book
    pages = set(_expand_pages([a.pages])) if a.pages else None
    ctx = RunContext(load_book(a.book), ProductStore(), ImageCache(), log=lambda s: None)
    ctx.step_id = "cut_gate"
    n_cell = n_row = n_colflag = 0
    t0 = time.perf_counter()
    fc = open(a.cols, "w", encoding="utf-8", newline="") if a.cols else None
    wc = csv.DictWriter(fc, COL_FIELDS, delimiter="\t") if fc else None
    if wc:
        wc.writeheader()
    with open(a.out, "w", encoding="utf-8", newline="") as fo:
        w = csv.DictWriter(fo, FIELDS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for f in sorted((root / "cell_shrink").glob("p*.json")):
            page = int(f.stem[1:])
            if pages is not None and page not in pages:
                continue
            ci = _layer(f, "char_index")
            if not ci:
                continue
            try:
                gray = ctx.raw_page(page)
            except Exception as e:  # noqa: BLE001
                print(f"p{page}: 原图取不到（{e}），跳过", file=sys.stderr)
                continue
            if gray is None or getattr(gray, "ndim", 0) != 2:
                continue
            rs = _layer(root / "row_segment" / f.name, "cells") or {}
            periods = {c["col"]: c.get("period") for c in rs.get("columns") or []}
            by_col: dict[int, list[float]] = {}
            col_score: dict[int, object] = {}
            for r in scan_page(a.net, gray, ci, periods, calib, manual_keys(rs)):
                n_cell += 1
                by_col.setdefault(r["col"], []).append(r["max"])
                col_score[r["col"]] = r["col_score"]
                if r["max"] >= a.min:
                    n_row += 1
                    w.writerow({**r, "book": a.book, "page": page})
            for cno, ms in sorted(by_col.items()):
                nf = sum(m >= a.flag for m in ms)
                cs = col_score.get(cno, "")
                n_colflag += (cs <= 1.0 - a.col_flag) if cs != "" else (nf >= 2 or any(m >= 0.9 for m in ms))
                if wc:
                    wc.writerow({"book": a.book, "page": page, "col": cno, "n_cells": len(ms), "n_flag": nf, "col_score": cs,
                                 "max": round(max(ms), 3), "sum": round(sum(m for m in ms if m >= 0.3), 3)})
    if fc:
        fc.close()
    dt = time.perf_counter() - t0
    print(f"{a.book}：{n_cell} 格，写 {n_row} 行（最大分 ≥ {a.min:g}），列级旗 {n_colflag} 列；{dt:.1f}s"
          f"（{1000 * dt / max(1, n_cell):.1f} ms/格）→ {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
