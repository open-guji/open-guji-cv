"""版面侧「受影响页」检测器（CV1，2026-12-17，GUJI-792）。输出格式同 scripts/affected_pages.py 的页级开关表 jsonl：
{"book","step","pages","set","why"}。只读：读产物包里的 column_geometry/*.json 与册 yaml，不写产物、不交单。

    python scripts/layout_affected_pages.py <册> --products <包根>/<册> --yaml <册.yaml> [--items wide_edge,declared,layout_off] [--out 文件.jsonl]

判法（保证是超集，宁多勿漏；开关名待 CV2/CV0 定，jsonl 的 set 键先用占位名，why 里写清是什么）：
- wide_edge：某列位被判「版框外页边、非正文」且宽 ≥ 1.7×本页正文列位宽中位（疑最外一条竖线漏探、两列并成一条；旧五代史 30:12 390px/192px＝2.0×）。
- declared：册 yaml page_kinds 声明的页（cover／roster／table 等，含区间写法）及其在版面产物里的 admitted 列数——版面只认位置，这些页靠声明让下游分流。
- layout_off：册 yaml row_segment.layout_off_pages 里仍留着的页（整套统一口径下待转页型声明）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics

import yaml


def _expand(v) -> list[int]:
    s: set[int] = set()
    for x in v or []:
        if isinstance(x, int):
            s.add(x)
        else:
            a, b = str(x).split("-")
            s.update(range(int(a), int(b) + 1))
    return sorted(s)


def _geometry(prod: str) -> dict[int, dict]:
    base = os.path.join(prod, "column_geometry")
    out = {}
    for fn in os.listdir(base):
        if re.fullmatch(r"p\d{4}\.json", fn):
            out[int(fn[1:5])] = json.load(open(os.path.join(base, fn), encoding="utf-8"))["column_geometry"]
    return out


def wide_edge(geo: dict[int, dict], ratio: float = 1.7) -> dict[int, list[float]]:
    hit = {}
    for pg, g in geo.items():
        cs = g.get("columns") or []
        ws = [c["band_width"] for c in cs if c.get("admitted") and c.get("band_width")]
        if len(ws) < 3:
            continue
        med = statistics.median(ws)
        wide = [round(c["band_width"]) for c in cs if not c.get("admitted") and c.get("band_width", 0) >= ratio * med]
        if wide:
            hit[pg] = wide
    return hit


def declared(y: dict, geo: dict[int, dict]) -> dict[str, dict[int, int]]:
    out = {}
    for kind, v in (y.get("page_kinds") or {}).items():
        out[kind] = {p: sum(1 for c in (geo.get(p, {}).get("columns") or []) if c.get("admitted")) for p in _expand(v)}
    return out


def _compress(pages: list[int]) -> list:
    out, i, ps = [], 0, sorted(set(pages))
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1] == ps[j] + 1:
            j += 1
        if j - i >= 2:
            out.append(f"{ps[i]}-{ps[j]}")
        else:
            out.extend(ps[i:j + 1])
        i = j + 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("--products", help="产物包根（含 column_geometry/）；只做 layout_off 时可不给")
    ap.add_argument("--yaml", required=True)
    ap.add_argument("--items", default="wide_edge,declared,layout_off")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    items = set(a.items.split(","))
    y = yaml.safe_load(open(a.yaml, encoding="utf-8")) or {}
    geo = _geometry(a.products) if a.products else {}
    lines = []

    def row(pages, sw, why):
        if pages:
            lines.append(json.dumps({"book": str(a.book), "step": "border_detect", "pages": _compress(pages), "set": {sw: True}, "why": why}, ensure_ascii=False))
    if "wide_edge" in items:
        w = wide_edge(geo)
        row(sorted(w), "vline_gap_check", "layout_affected_pages wide_edge：最外列位宽≥1.7×中位且被判页边（疑漏探竖线）；开关名占位，待 CV2/CV0 定。宽度 " + json.dumps({k: v for k, v in w.items()}, ensure_ascii=False))
    if "declared" in items:
        for kind, d in declared(y, geo).items():
            row(sorted(d), f"page_kind_{kind}", f"layout_affected_pages declared：册 yaml page_kinds.{kind} 声明页；占位。版面 admitted 列数分布 " + json.dumps({str(n): sum(1 for v in d.values() if v == n) for n in sorted(set(d.values()))}))
    if "layout_off" in items:
        old = _expand(((y.get("params") or {}).get("row_segment") or {}).get("layout_off_pages"))
        row(old, "layout_off_to_kind", "layout_affected_pages layout_off：册层 row_segment.layout_off_pages 旧写法仍留的页（应转 page_kinds.layout_off）；占位")
        new = _expand((y.get("page_kinds") or {}).get("layout_off"))
        row(new, "page_kind_layout_off", "layout_affected_pages layout_off：册 yaml page_kinds.layout_off 声明页（不套格位表）；占位")
    txt = "\n".join(lines) + ("\n" if lines else "")
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(txt, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
