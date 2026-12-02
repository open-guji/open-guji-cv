"""非正文列金标（dataset `char-segmentation/col-kind`）对产物：版心列、假竖线劈开的半列认出来没有、有没有还被切出字框。

用法（产物根下要有 `border_detect`、`column_geometry`、`cell_shrink` 三步产物，页是金标里的页）：

    python -m open_guji_cv.eval.col_kind_bench --items <col-kind/items.jsonl> --products <书的产物根，下面是 <册>/<步>/pNNNN.json>

列对法：金标的 `col_x_top`（页图左上原点像素）对第一步 `line_index.lines[].x0/x1`，取左右界重叠最大的一条，得产物列号。
指标（`role` 为 `excluded` 的不计；`pinned` 的列不进「被切出字框」）：
- `pos_recall`：正例里 `col_kind` 非 body／table 的比例（产物没有 col_kind 键时按 body 算）；
- `neg_fp`：负例里被判成非正文的列数（要 0）；
- `pos_cut`：正例里认出来了、却还有非空字框的列（`nonbody_cut` 旗要抓的）。
金标的 `label_origin` 不是 `human` 的数字另报 `provisional`。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def match_col(lines: list[dict], x_top: tuple[float, float]) -> int | None:
    """金标左右界在第一步列线里重叠最大的一列（重叠不到金标列宽一半算没对上）。"""
    a0, a1 = x_top
    best, bo = None, 0.0
    for ln in lines:
        o = min(a1, ln["x1"]) - max(a0, ln["x0"])
        if o > bo:
            best, bo = ln["col"], o
    return best if bo >= 0.5 * (a1 - a0) else None


def score(items: list[dict], products: Path) -> dict:
    rows, missing = [], 0
    for it in items:
        if it.get("role") not in ("pos", "neg"):
            continue
        base = products / it["vol"]
        pg = f"p{it['page']:04d}.json"
        li = (_load(base / "border_detect" / pg) or {}).get("line_index")
        cg = (_load(base / "column_geometry" / pg) or {}).get("column_geometry")
        cs = (_load(base / "cell_shrink" / pg) or {}).get("char_index")
        col = match_col(li["lines"], tuple(it["col_x_top"])) if li else None
        if col is None or not cg:
            missing += 1
            rows.append({"id": it["id"], "role": it["role"], "missing": True})
            continue
        gc = next((c for c in cg["columns"] if c["col"] == col), None) or {}
        kind = gc.get("col_kind") or "body"
        n = next((len(c["chars"]) for c in (cs or {}).get("columns", []) if c["col"] == col), 0)
        rows.append({"id": it["id"], "role": it["role"], "col": col, "kind": kind, "src": gc.get("col_kind_src"),
                     "cells": n, "pinned": bool(it.get("pinned")), "human": it.get("label_origin") == "human"})
    ok = [r for r in rows if not r.get("missing")]
    pos = [r for r in ok if r["role"] == "pos"]
    neg = [r for r in ok if r["role"] == "neg"]
    nb = lambda r: r["kind"] not in ("body", "table")  # noqa: E731
    return {
        "n_pos": len(pos), "n_neg": len(neg), "missing": missing,
        "pos_recall": (sum(nb(r) for r in pos) / len(pos)) if pos else None,
        "neg_fp": sum(nb(r) for r in neg),
        "pos_cut": [r["id"] for r in pos if nb(r) and r["cells"] and not r["pinned"]],
        "pos_missed": [r["id"] for r in pos if not nb(r)],
        "neg_fp_ids": [r["id"] for r in neg if nb(r)],
        "provisional": sum(1 for r in ok if not r["human"]),
        "rows": rows,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--items", required=True)
    ap.add_argument("--products", required=True)
    a = ap.parse_args(argv)
    items = [json.loads(x) for x in Path(a.items).read_text().splitlines() if x.strip()]
    r = score(items, Path(a.products))
    rows = r.pop("rows")
    print(json.dumps(r, ensure_ascii=False, indent=1))
    for x in rows:
        print(x)
    return 0 if (r["neg_fp"] == 0 and not r["pos_missed"] and not r["missing"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
