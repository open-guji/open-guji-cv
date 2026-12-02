"""备选切法换了列的页：收尾产物里这些列的格号是备选格网的号，换成主切法同位置的格号（score、gate_bench 共用，CV4 11-27 起）。

脉经目录页前导空格：备选格网把空格剔了，主切法第 3 格＝备选第 1 格。按原图框（row_segment quad_page）IoU≥0.5 换号，
金标（按主切法冻结格号）才对得上；对不上主切法任何格的备选格改成 `alt!<号>`，免得和主切法同号的另一格撞车。
"""
from __future__ import annotations

import json
from pathlib import Path


def _box(q):
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    return [min(xs), min(ys), max(xs), max(ys)]


def _iou(p, q):
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - ix * iy
    return ix * iy / u if u > 0 else 0.0


def alt_remap(root, sa: dict) -> dict[str, str]:
    """`sa`＝收尾页产物 dict（含 page、alt_cols、columns）→ {备选格号: 主切法格号｜alt!备选格号}；没换列＝{}。"""
    if not sa.get("alt_cols"):
        return {}
    page = sa["page"]
    f = Path(root) / "row_segment" / f"p{page:04d}.json"
    if not f.exists():
        return {}
    cells = json.load(open(f))["cells"]
    # 备选列一列可有多份（alt_id a1、a2…）：按 (列, alt_id) 取，缺省 a1（PageAdmit.alt_cols 新形状 {列: alt_id}，旧形状 [列]）
    want = sa["alt_cols"] if isinstance(sa["alt_cols"], dict) else {}

    def boxes(cols, only=None, alt=False):
        out = {}
        for col in cols:
            if only is not None and col["col"] not in only:
                continue
            if alt and (col.get("alt_id") or "a1") != (want.get(col["col"]) or "a1"):
                continue
            for cl in col.get("cells") or []:
                if cl.get("quad_page") and cl.get("kind") not in ("blank", None):
                    out[f"{col['col']}:{cl['slot']}{cl.get('sub') or ''}"] = _box(cl["quad_page"])
        return out
    alt_cols = {int(c) for c in sa["alt_cols"]}
    main, alt = boxes(cells["columns"], alt_cols), boxes(cells.get("alt_columns") or [], alt_cols, alt=True)
    remap = {}
    pre = next((x["id"].rsplit(":", 2)[0] for c in sa["columns"] for x in c["chars"][:1]), None)
    for k, b in alt.items():
        best = max(((_iou(b, mb), mk) for mk, mb in main.items()), default=(0, None))
        remap[f"{pre}:{k}"] = f"{pre}:{best[1]}" if best[0] >= 0.5 else f"alt!{pre}:{k}"
    return remap
