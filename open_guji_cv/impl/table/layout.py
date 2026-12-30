"""`table_grid`（线检原始结果，按带写）→ `table_layout`（按表写：几块表、各多少行列、线和单元格）。纯换写法，不看图。

表格行＝竖栏（右→左），表格列＝横栏（上→下），都从 1 数，空格也占号；坐标仍是右上原点（x_tr = W−1−x）。
字段见 doc/formats/table_layout.md。短行、空行、大小字来自切字结果（`table_cut.TableCut`），给了才写。
"""
from __future__ import annotations

from ...core.table_cols import strip_at
from .table_cut import TableCut


def layout_of(grid: dict | None, cut: TableCut | None = None) -> list[dict]:
    """返回 `tables` 列表；没有 table_grid、线检失败、或一条表格带都没有时是空表。"""
    text = {(c.tab, c.row, c.tier): c for c in cut.cells} if cut else {}
    if not grid or grid.get("error"):
        return []
    vl = grid.get("vlines") or []
    by: dict[int, dict] = {}
    for st in grid.get("strips") or []:
        cells = st.get("cells") or []
        if st.get("kind") == "body" or not cells:
            continue
        tab, row = strip_at(st)
        t = by.setdefault(tab, {"tab": tab, "strips": [], "cells": []})
        sides = [vl[k] for k in (st.get("ia"), st.get("ib")) if k is not None and 0 <= k < len(vl)]
        t["strips"].append({
            "row": row, "kind": st.get("kind", "table"), "tiers": len(cells),
            # 右边线在前；seen=false 是图上没有线、按版框补的
            "sides": [{"a": v["a"], "b": v["b"], "yc": v["yc"], "seen": bool(v.get("occ"))} for v in sorted(sides, key=lambda v: v["a"])],
            "hlines": [{"a": h["a"], "b": h["b"], "xc": h["xc"], "xr": list(h["xr"]), "score": h.get("score"), "interp": bool(h.get("interp"))}
                       for h in st.get("hl") or [] if not h.get("weak") and st.get("kind") != "band"],
            **(cut.strips.get((tab, row), {}) if cut else {})})
        for c in cells:
            at = [row, int(c.get("r") or 0) + 1]
            w = text.get((tab, *at))
            t["cells"].append({"at": at, "quad": [[float(x), float(y)] for x, y in c["quad"]],
                               "kind": c.get("kind", "cell"), "weak": bool(c.get("weak")),
                               **({"lines": w.lines, "gap_solo": w.gap_solo} if w else {}),
                               **({"pin": w.pin} if w and w.pin else {})})
    out = []
    for tab in sorted(by):
        t = by[tab]
        pts = [p for c in t["cells"] for p in c["quad"]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out.append({"tab": tab, "box": [min(xs), min(ys), max(xs), max(ys)],
                    "size": [max(s["row"] for s in t["strips"]), max(s["tiers"] for s in t["strips"])],
                    **({"em": cut.em[tab]} if cut and tab in cut.em else {}), **t})
    return out
