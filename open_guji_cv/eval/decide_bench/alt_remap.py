"""备选切法换了列的页：收尾产物里这些列的格号是备选格网的号，换成主切法同位置的格号（score、gate_bench 共用，CV4 11-27 起）。

脉经目录页前导空格：备选格网把空格剔了，主切法第 3 格＝备选第 1 格。按原图框（row_segment quad_page）IoU≥0.5 换号，
金标（按主切法冻结格号）才对得上；对不上主切法任何格的备选格改成 `alt!<号>`，免得和主切法同号的另一格撞车。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...products.alt_id import DEFAULT_ALT_ID, alt_cols_map


def _box(q):
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    return [min(xs), min(ys), max(xs), max(ys)]


def _cell_box(cl: dict[str, Any]) -> list[float] | None:
    if cl.get("quad_page"):
        return _box(cl["quad_page"])
    bp = cl.get("bbox_page")
    if isinstance(bp, (list, tuple)) and len(bp) == 4:
        x0, y0, x1, y1 = (float(v) for v in bp)
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y1, y0)]
    return None


def _iou(p, q):
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - ix * iy
    return ix * iy / u if u > 0 else 0.0


def _slot_of(cl: dict[str, Any]) -> str:
    if cl.get("slot") is not None:
        return f"{cl['slot']}{cl.get('sub') or ''}"
    cid = str(cl.get("id") or "")
    return cid.rsplit(":", 1)[-1] if cid else ""


def compare_col_slots(alt_chars: list[dict[str, Any]], main_chars: list[dict[str, Any]], iou_min: float = 0.5) -> list[dict[str, Any]]:
    """按「框位置 IoU + 格号集合」比较同一列里备选切法与主切法的格号对应。

    - 若两边都有框（quad_page 或 bbox_page），优先按框 IoU ≥ iou_min 找同物理格的主切格号；
      只有当 IoU 达标且格号不同，才判为 `shifted_slot`（真正错开）；
      格号相同为 `same_slot`；找不到达标框为 `alt_only`。
    - 若某格缺框，退回看格号集合：同号在主切集合里 → `same_slot_nobox`，否则 `no_box_match`。
    不再按列表下标 `pos` 顺移对齐（夹注列里单格排前、a/b 排后，不等长时下标顺移会把整列误报成错开）。
    """
    main_by_slot: dict[str, dict[str, Any]] = {}
    main_boxed: list[tuple[str, list[float]]] = []
    for mc in main_chars:
        if mc.get("kind") == "blank":
            continue
        ms = _slot_of(mc)
        if not ms:
            continue
        main_by_slot[ms] = mc
        mb = _cell_box(mc)
        if mb is not None:
            main_boxed.append((ms, mb))
    out: list[dict[str, Any]] = []
    for ac in alt_chars:
        if ac.get("kind") == "blank":
            continue
        aslot = _slot_of(ac)
        if not aslot:
            continue
        ab = _cell_box(ac)
        if ab is not None and main_boxed:
            best_iou, best_ms = max(((_iou(ab, mb), ms) for ms, mb in main_boxed), default=(0.0, None))
            if best_ms is not None and best_iou >= iou_min:
                kind = "same_slot" if best_ms == aslot else "shifted_slot"
                out.append({"alt": aslot, "main": best_ms, "iou": round(best_iou, 4), "kind": kind})
            else:
                out.append({"alt": aslot, "main": None, "iou": round(best_iou, 4), "kind": "alt_only"})
        else:
            if aslot in main_by_slot:
                out.append({"alt": aslot, "main": aslot, "iou": None, "kind": "same_slot_nobox"})
            else:
                out.append({"alt": aslot, "main": None, "iou": None, "kind": "no_box_match"})
    return out


def alt_remap(root, sa: dict) -> dict[str, str]:
    """`sa`＝收尾页产物 dict（含 page、alt_cols、columns）→ {备选格号: 主切法格号｜alt!备选格号}；没换列＝{}。"""
    want = alt_cols_map(sa.get("alt_cols"))
    if not want:
        return {}
    page = sa["page"]
    f = Path(root) / "row_segment" / f"p{page:04d}.json"
    if not f.exists():
        return {}
    cells = json.load(open(f, encoding="utf-8"))["cells"]
    # 按列隔离取框，防止跨列 IoU 错配；alt_cols_map 统一把 JSON 串键转成 int，修复 a2 等多份备选退回 a1。
    main_by_col: dict[int, dict[str, list[float]]] = {}
    for col in cells["columns"]:
        cno = int(col["col"])
        if cno not in want:
            continue
        dst = main_by_col.setdefault(cno, {})
        for cl in col.get("cells") or []:
            if cl.get("quad_page") and cl.get("kind") not in ("blank", None):
                dst[f"{cno}:{cl['slot']}{cl.get('sub') or ''}"] = _box(cl["quad_page"])
    pre = next((x["id"].rsplit(":", 2)[0] for c in sa["columns"] for x in c["chars"][:1]), None)
    remap: dict[str, str] = {}
    for col in cells.get("alt_columns") or []:
        cno = int(col["col"])
        if cno not in want:
            continue
        if (col.get("alt_id") or DEFAULT_ALT_ID) != want[cno]:
            continue
        main = main_by_col.get(cno) or {}
        for cl in col.get("cells") or []:
            if not (cl.get("quad_page") and cl.get("kind") not in ("blank", None)):
                continue
            k = f"{cno}:{cl['slot']}{cl.get('sub') or ''}"
            b = _box(cl["quad_page"])
            best = max(((_iou(b, mb), mk) for mk, mb in main.items()), default=(0.0, None))
            remap[f"{pre}:{k}"] = f"{pre}:{best[1]}" if best[0] >= 0.5 else f"alt!{pre}:{k}"
    return remap
