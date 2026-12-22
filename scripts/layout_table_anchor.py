# -*- coding: utf-8 -*-
"""给格位表（`row_segment.layout_prior`，行里 `cuts`＋`col_h`）补页坐标顶锚 `top_y`（长期计划第五节「页坐标顶锚」）。

    python scripts/layout_table_anchor.py --table 表.jsonl --out 新表.jsonl --products 001=<产物根> 002=<产物根> …

`top_y`＝定线时本列列窗顶的页 y（规范空间），取出表时那遍 `column_warp` 产物里本列的 `top_y`；产物根要对应表出时的几何：
只在产物里本列列图高与行的 `col_h` 相差 ≤`LAYOUT_CUTS_H_TOL` 时才补（对不上说明这份产物不是出表时的几何，不乱补），
其余行原样写出并在末尾报。已带 `top_y` 的行不动。套用见 `row_segment._layout_cuts`。表头行（`_table`）原样保留。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

H_TOL = 4          # 同 row_segment.LAYOUT_CUTS_H_TOL


def _win(root: Path, vol: str, page: int, col: int, cache: dict) -> dict | None:
    k = (vol, page)
    if k not in cache:
        f = root / vol / "column_warp" / f"p{page:04d}.json"
        try:
            cache[k] = {c["col"]: c for c in json.loads(f.read_text(encoding="utf-8"))["column_windows"]["columns"]}
        except (OSError, ValueError, KeyError):
            cache[k] = {}
    return cache[k].get(col)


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
            if r.get("top_y") is not None:
                n["had"] += 1
            elif r.get("vol") not in roots:
                n["nopack"] += 1
            else:
                w = _win(roots[r["vol"]], r["vol"], int(r["page"]), int(r["col"]), cache)
                if w is None:
                    n["nopack"] += 1
                    bad.append(f"{r['vol']}:{r['page']}:{r['col']} 产物里没有本列")
                elif abs(int(w["warped_size"][1]) - int(r["col_h"])) > H_TOL:
                    n["mismatch"] += 1
                    bad.append(f"{r['vol']}:{r['page']}:{r['col']} 列图高 {w['warped_size'][1]}≠col_h {r['col_h']}")
                else:
                    r = {**r, "top_y": round(float(w["top_y"]), 1)}
                    n["added"] += 1
        out.append(json.dumps(r, ensure_ascii=False))
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps(n, ensure_ascii=False))
    for b in bad[:50]:
        print("未补：", b)


if __name__ == "__main__":
    main()
