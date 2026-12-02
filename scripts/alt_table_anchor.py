# -*- coding: utf-8 -*-
"""给老备选表（`row_segment.alt_cuts`，行里 `cuts`／`cells`）补版框锚点 `border_bottom`。

    python scripts/alt_table_anchor.py --book 2 --products <出表时那份产物根> --inp 旧表.jsonl --out 新表.jsonl [--vol 02]

锚点取出表时那遍 `row_segment` 产物里本列的下版框 y（列图坐标）。带了锚点的行，上游改上框使列窗变高后，
`row_segment._alt_row_follow` 会把表的 y 整体平移而不是整列作废。产物根要对应表出时的几何（改框之前那遍）；
行在产物里找不到锚点（该页该列不存在或没记）就原样写出，不补。表头行（`_table`）原样保留。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", required=True)
    ap.add_argument("--products", required=True, help="产物根（其下 <book>/row_segment/pNNNN.json）")
    ap.add_argument("--inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vol", default=None, help="表行里的 vol 名（缺省同 --book）")
    a = ap.parse_args()
    vol = a.vol or a.book
    anchors: dict[tuple[int, int], float] = {}
    for f in sorted((Path(a.products) / a.book / "row_segment").glob("p*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        d = d if "columns" in d else d[next(iter(d))]
        for c in d["columns"]:
            if c.get("border_bottom") is not None:
                anchors[(int(f.stem[1:]), int(c["col"]))] = float(c["border_bottom"])
    n = miss = 0
    out = []
    for ln in Path(a.inp).read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if "_table" in r or r.get("vol") != vol:
            out.append(r)
            continue
        an = anchors.get((int(r["page"]), int(r["col"])))
        if an is None:
            miss += 1
            out.append(r)
            continue
        n += 1
        out.append({**r, "border_bottom": round(an, 1)})
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(f"补锚点 {n} 行，找不到 {miss} 行 →", a.out)


if __name__ == "__main__":
    main()
