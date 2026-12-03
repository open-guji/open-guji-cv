"""row_segment 的钉子过期判据（登记进 `core/stale_hooks`，导入本模块时登记）。

钉子（中心库 manual-cells）不进指纹（`manual_cells_fingerprint` 是软参数，推钉子只报漂移不判过期：一次推几十列钉子
不该让整册过期），于是已经跑过的页再加一列钉子，`guji pipeline --from row_segment` 判「新鲜」跳过，要 `--force` 才生效
（MJ 12-02，脉经第 2 册 p50 加 2:50:1 钉子）。这里按页补一道：本页产物没用上的钉子列＝过期，只重跑这一页；
页没有钉子、或钉子都已用上的，判定与以前逐位相同。同时认：钉子的格号／框与产物不符（改过钉子；已换算的列只比格号）、
钉子已撤而产物仍带旗。

不进 row_segment 的 `code_deps`（改它不动指纹）。由 engine 经 `core.stale_hooks` 回调，core 不 import 本模块。
"""

from __future__ import annotations

from ..core import stale_hooks
from ..core.spec import page_key

#: 钉子框与产物框逐格比对的容差（px）：同 `MANUAL_REMAP_FLAG_PX`——换算位移 ≤ 它的列 cv 不打 remapped 旗。
PIN_BOX_TOL = 3.0


def pin_sha(pin: list[dict]) -> str:
    """钉子内容指纹（换算前；格号、种类、框逐项参与，按格号排序）。产物列的 `pin_sha` 记的是套用时这份钉子的指纹，
    钉子改了（哪怕只差 1px、哪怕列被换算过）就对不上。"""
    import hashlib
    import json
    rows = sorted(([int(c.get("slot", 0)), str(c.get("sub") or ""), str(c.get("kind") or "char"),
                    *[round(float(c.get(a, 0.0)), 3) for a in ("y0", "y1", "x0", "x1")]] for c in pin))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12]


def pin_same(pin: list[dict], col_raw: dict) -> bool:
    """产物这一列的格与钉子是否对得上：格号（slot＋sub）必须相同；列没打 `manual_cells_remapped` 旗时框也要对上
    （打了旗＝钉子被换算过，框本来就不逐位相同，只比格号）。"""
    key = lambda c: (int(c.get("slot", 0)), str(c.get("sub") or ""))      # noqa: E731
    got = {key(c): c for c in (col_raw.get("cells") or [])}
    want = {key(c): c for c in pin}
    if set(got) != set(want):
        return False
    if "manual_cells_remapped" in (col_raw.get("flags") or []):
        return True
    return all(abs(float(c[a]) - float(got[k][a])) <= PIN_BOX_TOL
               for k, c in want.items() for a in ("y0", "y1", "x0", "x1") if a in c and a in got[k])


def unapplied_pins(engine, step, page: int) -> list[int]:
    """本页有 active 钉子、产物里该列却没带 `manual_cells` 旗的列号（含钉子改过、钉子已撤的列）。"""
    if step.spec.id != "row_segment":
        return []
    memo = getattr(engine, "_pcache", None)       # 只活在一次 status()／跑批期间：长驻进程（控制台）下次查状态照样读到新钉子
    pins = memo.get("__pins__") if memo is not None else None
    if pins is None:
        pins = {}
        try:
            from ..feedback.lookup import resolved_manual_cells
            for (pg, col), cells in resolved_manual_cells(engine.book.id).items():
                pins.setdefault(pg, {})[col] = cells
        except Exception:  # noqa: BLE001 —— 读不到钉子只是少一道检查，不拦状态
            pins = {}
        if memo is not None:
            memo["__pins__"] = pins
    if not pins:
        return []                                # 本册没有（或读不到）钉子：不读产物，判定与以前逐位相同
    want = pins.get(page) or {}
    raw = engine.store.read_raw(engine.book.id, "row_segment", page_key(page)) or {}
    cols = ((raw.get("cells") or {}).get("columns")) or []
    # `_apply_manual_cells` 只套交接闸（column_geometry）里有的列，闸里没有的钉子列永远不打旗：别因此永远判过期
    gate = (engine.store.read_raw(engine.book.id, "column_geometry", page_key(page)) or {}).get("column_geometry") or {}
    in_gate = {g.get("col") for g in (gate.get("columns") or []) if g.get("col") is not None}
    if not in_gate:
        in_gate = {c.get("col") for c in cols}      # 读不到闸就不筛（保守：照旧按产物列）
    by_col = {c.get("col"): c for c in cols}
    bad = set()
    for col, cells in want.items():
        if col not in in_gate:
            continue
        c = by_col.get(col)
        if c is None or "manual_cells" not in (c.get("flags") or []):
            bad.add(col)
        elif c.get("pin_sha"):                            # 新产物：按钉子内容指纹比（不受换算位移影响，改 1px 也认得出）
            if c["pin_sha"] != pin_sha(cells):
                bad.add(col)
        elif not pin_same(cells, c):                      # 旧产物没有指纹：退回格号＋框（≤3px 容差、换算过的列只比格号）
            bad.add(col)                                  # 没用上／钉子改过（格号或框与产物不同）
    for col, c in by_col.items():
        if "manual_cells" in (c.get("flags") or []) and col not in want:
            bad.add(col)                                  # 钉子已撤，产物里还是按钉子切的
    return sorted(bad)


stale_hooks.register("row_segment", unapplied_pins)
