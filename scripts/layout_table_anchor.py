# -*- coding: utf-8 -*-
"""给格位表（`row_segment.layout_prior`，行里 `cuts`＋`col_h`）补页坐标锚 `cuts_page`（长期计划第五节「页坐标锚」）。

    python scripts/layout_table_anchor.py --table 表.jsonl --out 新表.jsonl --products 001=<产物根> 002=<产物根> …

`cuts_page`＝本列各条格线在页上的 y（规范空间，列中线处）：用出表时那遍 `column_warp` 产物里本列的窗口（`ColumnMapper`）把表里的列图 y
换出来；同时记 `top_y`（该遍列窗顶，只作参考）。产物根要对应表出时的几何：只在产物里本列列图高与行的 `col_h` 相差 ≤`LAYOUT_CUTS_H_TOL`
时才补（对不上说明这份产物不是出表时的几何，不乱补），其余行原样写出并在末尾报。已带 `cuts_page` 的行不动。套用见 `row_segment._layout_cuts`。
表头行（`_table`）原样保留。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from open_guji_cv.products.kinds.columns import PageWindows
from open_guji_cv.steps._warpmap import ColumnMapper

H_TOL = 4          # 同 row_segment.LAYOUT_CUTS_H_TOL


def _page(root: Path, vol: str, page: int, cache: dict):
    k = (vol, page)
    if k not in cache:
        f = root / vol / "column_warp" / f"p{page:04d}.json"
        try:
            cache[k] = PageWindows.model_validate(json.loads(f.read_text(encoding="utf-8"))["column_windows"])
        except (OSError, ValueError, KeyError):
            cache[k] = None
    return cache[k]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--products", nargs="+", required=True, help="册名=产物根（其下 <册>/column_warp/pNNNN.json）")
    a = ap.parse_args()
    roots = {}
    for kv in a.products:
        v, _, p = kv.partition("=")
        roots[v] = Path(p)
    cache: dict = {}
    n = {"cuts": 0, "added": 0, "had": 0, "mismatch": 0, "nopack": 0}
    bad: list[str] = []
    out = []
    for ln in Path(a.table).read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("cuts") is not None and "_table" not in r:
            n["cuts"] += 1
            if r.get("cuts_page") is not None:
                n["had"] += 1
            elif r.get("vol") not in roots:
                n["nopack"] += 1
            else:
                pw = _page(roots[r["vol"]], r["vol"], int(r["page"]), cache)
                w = None if pw is None else pw.column(int(r["col"]))
                if w is None:
                    n["nopack"] += 1
                    bad.append(f"{r['vol']}:{r['page']}:{r['col']} 产物里没有本列")
                elif abs(int(w.warped_size[1]) - int(r["col_h"])) > H_TOL:
                    n["mismatch"] += 1
                    bad.append(f"{r['vol']}:{r['page']}:{r['col']} 列图高 {w.warped_size[1]}≠col_h {r['col_h']}")
                else:
                    m = ColumnMapper.of(pw.page_size[0], w)
                    xm = w.warped_size[0] / 2.0
                    r = {**r, "top_y": round(float(w.top_y), 1),
                         "cuts_page": [round(m.to_page_tl(xm, float(y))[1], 1) for y in r["cuts"]]}
                    n["added"] += 1
        out.append(json.dumps(r, ensure_ascii=False))
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps(n, ensure_ascii=False))
    for b in bad[:50]:
        print("未补：", b)


if __name__ == "__main__":
    main()
