"""离线扫描字框外来墨（`gates/cell_foreign.py`），不跑 Step、不写产物、不动指纹。

给已出 v0.1、按规矩不重跑的册用（CV0 2026-11-30，Sheldon 定）：读本机已有的 `cell_shrink` 产物（`char_index` 紧框）与原图，
逐格算 nb（带进邻字墨）／out（带进版框、界行、污渍）／hl_rows（压进的横线行数），过任一「记旗」阈值的格写一行 TSV，
另标出是否过「高置信」档（`--hold-*`，缺省同 cut_gate `foreign_hold_nb`）。有 `char_decide`（或旧名 `seed_admit`）产物时
顺带写机器字与是否已放行，方便按书研究。

另量 `side`（字框左右沿切在字里、框外还留着半个字的程度，`cell_foreign.side_clip`，同 cut_gate `side_clip_min`；CV2 2026-12-03）：
≥ `--side-min`（缺省 0.3，0＝不量）的格 why 记 `side`；人钉的格、大印下的格（`seal_region`）不量，记空。跑完在 stderr 列出
同一列有 `--side-cells`（缺省 3）格以上命中的列——那是整列列窗斜了或切点太靠里的样子（殿本 43 册 p1 第 9 列）。

用法::

    python scripts/foreign_scan.py -w <工作区> --book <册> [--pages 1-50] [--products <产物根>] --out <册>.foreign.tsv

产物根缺省 `<工作区>/products`。原图按 `RunContext.raw_page`（读序空间，横排书已转好），与 cut_gate 同口径。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

FIELDS = ("book", "page", "col", "slot", "sub", "id", "char", "admit", "kind", "nb", "out", "hl_rows", "own_h", "side", "hold", "why")


def _layer(path: Path, key: str) -> dict | None:
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return d.get(key, d) if isinstance(d, dict) else None


def _decide(root: Path, name: str) -> dict:
    for step, key in (("char_decide", "char_decide"), ("seed_admit", "seed_admit")):
        d = _layer(root / step / name, key)
        if d:
            return {c["id"]: c for col in d.get("columns") or [] for c in col.get("chars") or []}
    return {}


def scan_page(gray, char_index: dict, periods: dict, thr: int, side: bool = False, pinned: frozenset = frozenset()) -> list[dict]:
    """一页 → 每个正文字格的分数（不筛）。`char_index` 是 json 字典（PageChars 口径）。
    `side`：另量左右沿切在字里（`side_clip`）；`pinned`＝人钉的格 `(列, 格, sub)`、整列人钉 `(列, None, None)`，与大印下的格一样不量（记 None）。"""
    from open_guji_cv.gates.cell_foreign import foreign_ink, side_clip, to_tl
    W = gray.shape[1]
    out = []
    page_boxes = {col["col"]: [to_tl(c["bbox_page"], W) for c in col.get("chars") or [] if c.get("cell_type") == "char" and c.get("bbox_page")]
                  for col in char_index.get("columns") or []} if side else {}
    for col in char_index.get("columns") or []:
        chs = [c for c in col.get("chars") or [] if c.get("cell_type") == "char" and c.get("bbox_page")]
        boxes = [to_tl(c["bbox_page"], W) for c in chs]
        others = [bb for k, v in page_boxes.items() if k != col["col"] for bb in v]
        for i, c in enumerate(chs):
            f = foreign_ink(gray, boxes[i], boxes, i, periods.get(col["col"]), thr)
            sv = None
            if (side and "seal_region" not in (c.get("flags") or [])
                    and not ({(col["col"], None, None), (col["col"], c["slot"], c.get("sub") or None)} & pinned)):
                sv = max(side_clip(gray, boxes[i], boxes, i, thr, others))
            out.append({"col": col["col"], "slot": c["slot"], "sub": c.get("sub") or "", "id": c["id"],
                        "kind": c.get("step3_kind") or "", **f, "side": sv})
    return out


def pinned_keys(row_segment: dict) -> frozenset:
    """`row_segment` 产物（json 字典）里人钉的格，口径同 `cut_gate.manual_cell_keys`。"""
    out = set()
    for cc in row_segment.get("columns") or []:
        if "manual_cells" in (cc.get("flags") or []):
            out.add((cc["col"], None, None))
        for c in cc.get("cells") or []:
            if "manual" in (c.get("flags") or []):
                out.add((cc["col"], c["slot"], c.get("sub") or None))
    return frozenset(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--book", required=True)
    ap.add_argument("--products", default=None)
    ap.add_argument("--pages", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--nb-min", type=float, default=0.1)
    ap.add_argument("--out-min", type=float, default=0.03)
    ap.add_argument("--hl-min", type=int, default=3)
    ap.add_argument("--hold-nb", type=float, default=0.3, help="高置信档：nb ≥ 它（同 cut_gate.foreign_hold_nb）")
    ap.add_argument("--hold-out", type=float, default=0.0, help="高置信档：out ≥ 它（0＝不算）")
    ap.add_argument("--hold-hl", type=int, default=0, help="高置信档：hl_rows ≥ 它（0＝不算）")
    ap.add_argument("--hold-own-h", type=float, default=0.45, help="高置信档另要 own_h ≥ 它（同 cut_gate.foreign_hold_min_own_h；0＝不看）")
    ap.add_argument("--side-min", type=float, default=0.3, help="左右沿切在字里：side ≥ 它记旗（同 cut_gate.side_clip_min 的建议值；0＝不量）")
    ap.add_argument("--side-cells", type=int, default=3, help="同一列 side 命中的格 ≥ 它时在 stderr 列出这一列（同 cut_gate.side_clip_cells）")
    ap.add_argument("--all", action="store_true", help="每格都写（定阈值用），缺省只写过记旗阈值的")
    a = ap.parse_args(argv)
    os.environ.setdefault("GUJI_WORKSPACE", a.workspace)
    prod = Path(a.products or Path(a.workspace) / "products")
    os.chdir(a.workspace)
    from open_guji_cv.core.book import _expand_pages, load_book
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.gates.cell_foreign import page_threshold
    from open_guji_cv.products import kinds as _k  # noqa: F401
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore

    root = prod / a.book
    pages = set(_expand_pages([a.pages])) if a.pages else None
    ctx = RunContext(load_book(a.book), ProductStore(), ImageCache(), log=lambda s: None)
    ctx.step_id = "cut_gate"
    n_cell = n_row = n_hold = 0
    side_cols: dict[tuple, list[str]] = {}
    t0 = time.perf_counter()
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
            dec = _decide(root, f.name)
            for r in scan_page(gray, ci, periods, page_threshold(gray), a.side_min > 0, pinned_keys(rs)):
                n_cell += 1
                clip = r["side"] is not None and r["side"] >= a.side_min
                why = [k for k, ok in (("nb", r["nb"] >= a.nb_min), ("out", r["out"] >= a.out_min),
                                       ("hl", r["hl_rows"] >= a.hl_min), ("side", clip)) if ok]
                if clip:
                    side_cols.setdefault((page, r["col"]), []).append(f"{r['slot']}{r['sub']}")
                hold = ((a.hold_nb and r["nb"] >= a.hold_nb and r["own_h"] >= a.hold_own_h) or (a.hold_out and r["out"] >= a.hold_out)
                        or (a.hold_hl and r["hl_rows"] >= a.hold_hl))
                if not (why or a.all):
                    continue
                d = dec.get(r["id"]) or {}
                n_row += 1
                n_hold += hold
                w.writerow({**r, "book": a.book, "page": page, "char": d.get("char") or "",
                            "admit": "" if not d else int(bool(d.get("admit"))),
                            "nb": f"{r['nb']:.3f}", "out": f"{r['out']:.3f}", "own_h": f"{r['own_h']:.3f}",
                            "side": "" if r["side"] is None else f"{r['side']:.3f}", "hold": int(hold), "why": ",".join(why)})
    dt = time.perf_counter() - t0
    print(f"{a.book}: {n_cell} 格，旗 {n_row}（{n_row / max(1, n_cell):.2%}），高置信 {n_hold}；{dt:.0f}s", file=sys.stderr)
    if a.side_min > 0:
        many = {k: v for k, v in side_cols.items() if len(v) >= max(1, a.side_cells)}
        print(f"{a.book}: 左右沿切在字里 {sum(map(len, side_cols.values()))} 格 / {len(side_cols)} 列；同列 ≥{a.side_cells} 格的 {len(many)} 列"
              + "".join(f"\n  p{pg} 第 {c} 列：{'、'.join(v)}" for (pg, c), v in sorted(many.items())), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
