# -*- coding: utf-8 -*-
"""`row_segment` 人钉整列格换算、细条挪缝、列端墨吸收与自动配页小工具（自 `row_segment.py` 拆出，纯搬家，零行为变化）。"""

from __future__ import annotations

from ..core.spec import column_key
from ..products.kinds.cells import CellRec, ColumnCells, PageCells
from ..products.kinds.columns import PageWindows
from ..products.kinds.gate import GateManifest
from ._warpmap import ColumnMapper
from .row_segment_params import INK_THRESHOLD, RowSegmentParams


#: 钉子按列图几何变化换算后，格框角点最大位移超过这么多 px 的列打 `manual_cells_remapped`、出口闸送人核（CV0 11-26）。
MANUAL_REMAP_FLAG_PX = 3.0
#: 钉子写入时的列窗与现行同号列窗，在页坐标里列中线横向差超过这么多个列宽（取 1/4、1/2、3/4 高处最大）就拒切（汉书 23 CV0 12-22 建议：位移超半列）。
MANUAL_SHIFT_MAX_COLS = 0.5


def _page_manual_geom(book: str, page: int) -> dict[int, dict]:
    """本页整列钉子写入时的列图几何底：`col → geom`（manager v0.6.35 `seg_pin.column_geom` 写进
    `input.column_basis.geom`；格式见 manager doc/参考/钉子上游底.md）。没记的钉子不在表里。"""
    from ..feedback.lookup import MANUAL_CELLS_SHARD, _manual_items_lenient
    from ..gold.store import verdict_store
    store = verdict_store()
    try:
        items = store.list(MANUAL_CELLS_SHARD, legacy=False)
    except Exception:  # noqa: BLE001
        items = _manual_items_lenient(store.items_path(MANUAL_CELLS_SHARD))
    out: dict[int, dict] = {}
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book or it.anchor.page != page or it.anchor.col is None:
            continue
        g = ((it.input or {}).get("column_basis") or {}).get("geom")
        if isinstance(g, dict):
            out[int(it.anchor.col)] = g
    return out


def _geom_vline(v: list):
    from ..seg.frame_types import VLine
    return VLine(x_at_top=float(v[0]), slope=float(v[1]), k2=v[2], k3=v[3], y1=v[4], y2=v[5])


def _geom_of(wrec, page_w: int) -> dict:
    """现行列窗的几何底，口径同 manager `seg_pin.column_geom`（取整位数一致，才能逐项比）。"""
    def line(ln):
        d = ln.model_dump(mode="json")
        r = lambda x, n: None if x is None else round(float(x), n)  # noqa: E731
        return [r(d["x_at_top"], 3), r(d["slope"], 6), r(d.get("k2"), 6), r(d.get("k3"), 6),
                r(d.get("y1"), 3), r(d.get("y2"), 3)]
    return {"page_w": int(page_w), "left": line(wrec.left_line), "right": line(wrec.right_line),
            "top_y": round(float(wrec.top_y), 3), "bottom_y": round(float(wrec.bottom_y), 3),
            "ruled": bool(getattr(wrec, "ruled", False))}


_GEOM_KEYS = ("page_w", "left", "right", "top_y", "bottom_y", "ruled")


def _page_to_col(mapper: ColumnMapper, X: float, Y: float, guess: tuple[float, float]) -> tuple[float, float]:
    """原图左上原点 (X, Y) → 这个映射的列图坐标：牛顿迭代解 `to_page_tl(x, y) = (X, Y)`（三段、ruled 都适用；
    列图与原图近似等比，几步就收敛）。"""
    import numpy as np
    x, y = guess
    for _ in range(30):
        fx, fy = mapper.to_page_tl(x, y)
        ex, ey = fx - X, fy - Y
        if abs(ex) < 1e-3 and abs(ey) < 1e-3:
            break
        h = 0.5
        ax, ay = mapper.to_page_tl(x + h, y)
        bx, by = mapper.to_page_tl(x, y + h)
        j = np.array([[(ax - fx) / h, (bx - fx) / h], [(ay - fy) / h, (by - fy) / h]])
        try:
            dx, dy = np.linalg.solve(j, [ex, ey])
        except np.linalg.LinAlgError:
            break
        x, y = x - float(dx), y - float(dy)
    return x, y


def _remap_manual_spec(spec: list[dict], old: ColumnMapper, new: ColumnMapper) -> tuple[list[dict], float]:
    """钉子格框（旧列图坐标）经原图换到新列图坐标：四角各换、取外接框。→ (新格表, 角点最大位移 px)。"""
    out, worst = [], 0.0
    for c in spec:
        xs, ys = [], []
        for x, y in ((c["x0"], c["y0"]), (c["x1"], c["y0"]), (c["x1"], c["y1"]), (c["x0"], c["y1"])):
            X, Y = old.to_page_tl(float(x), float(y))
            nx, ny = _page_to_col(new, X, Y, (float(x), float(y)))
            worst = max(worst, abs(nx - x), abs(ny - y))
            xs.append(nx)
            ys.append(ny)
        out.append({**c, "x0": round(min(xs), 1), "x1": round(max(xs), 1),
                    "y0": round(min(ys), 1), "y1": round(max(ys), 1)})
    return out, worst


class ManualPinOffWindow(ValueError):
    """整列人钉按列图几何换算到现行列窗后，格框中心落在列图之外（列线改了、列号错位：钉子还是旧的第 N 列，现行第 N 列已是别的那一列）。"""


class ManualPinRepaged(ManualPinOffWindow):
    """整列人钉写入时的页图宽与现行页图宽不同（页图重裁过），或钉子所在列窗的页坐标位置与现行同号列窗差超半个列宽：
    钉子仍是旧页图／旧列号上的，换算不可信，拒切（`row_segment.manual_repage: refuse`）。"""


class ManualPinNoGeom(ValueError):
    """整列人钉没记列图几何底，重切被拒（`row_segment.manual_nogeom: refuse`）。"""


def _mid_xs(mapper: ColumnMapper) -> tuple[list[float], float]:
    """列中线在 1/4、1/2、3/4 高处的页坐标 x，和列图宽（取不到宽就返回 0）。"""
    ow = float(getattr(mapper, "out_w", 0) or 0)
    oh = float(getattr(mapper, "out_h", 0) or 0)
    if ow <= 0 or oh <= 0:
        return [], 0.0
    return [float(mapper.to_page_tl(ow / 2.0, oh * f)[0]) for f in (0.25, 0.5, 0.75)], ow


def _remap_manual(manual: dict[int, list[dict]], geoms: dict[int, dict] | None, wins: PageWindows,
                  page: int | None = None, nogeom: str = "allow", book: str | None = None,
                  repage: str = "allow") -> tuple[dict[int, list[dict]], set[int]]:
    """按钉子写入时记的列图几何底（manager `column_basis.geom`）把钉子换到现行列图（CV0 11-26 批的钉子护栏）。

    - 几何与现行列窗一致（绝大多数）→ 原样，逐字节不变；
    - 不一致 → 经旧／新两个列图映射换算；角点最大位移 > `MANUAL_REMAP_FLAG_PX` 的列返回在 flagged 里（打旗送人核）；
    - 没记几何底的老钉子 → 原样套（同以前），只在 stderr 提示一次（不进产物，免得老钉子所在页全部变样）。
    → (换算后的钉子表, 要打 `manual_cells_remapped` 的列)。"""
    import sys
    if not manual:
        return manual, set()
    geoms = geoms or {}
    page_w = wins.page_size[0]
    out, flagged, nobasis, offwin = dict(manual), set(), [], []
    repaged: list[tuple[int, str]] = []
    for col, spec in manual.items():
        g = geoms.get(col)
        wrec = wins.column(col)
        if g is None:
            nobasis.append(col)
            continue
        if wrec is None:
            continue
        now = _geom_of(wrec, page_w)
        if all(now.get(k) == g.get(k) for k in _GEOM_KEYS):
            continue
        pw_old = int(g.get("page_w") or 0)
        if repage == "refuse" and pw_old and pw_old != int(page_w):
            repaged.append((col, f"页宽 {pw_old}→{int(page_w)}"))
            continue
        try:
            old = ColumnMapper(int(g["page_w"]), _geom_vline(g["left"]), _geom_vline(g["right"]),
                               float(g["top_y"]), float(g["bottom_y"]), ruled=bool(g.get("ruled")))
        except (KeyError, TypeError, ValueError, IndexError):
            nobasis.append(col)
            continue
        new_mapper = ColumnMapper.of(page_w, wrec)
        if repage == "refuse":
            xo, wo = _mid_xs(old)
            xn, wn = _mid_xs(new_mapper)
            if xo and xn and max(wo, wn) > 0:
                sh = max(abs(a - b) for a, b in zip(xo, xn)) / max(wo, wn)
                if sh > MANUAL_SHIFT_MAX_COLS:
                    repaged.append((col, f"列窗页坐标位移 {sh:.2f} 列宽"))
                    continue
        new_spec, worst = _remap_manual_spec(spec, old, new_mapper)
        out[col] = new_spec
        out_w = float(getattr(new_mapper, "out_w", 0) or 0)
        if out_w > 0 and any(not 0.0 <= (float(c["x0"]) + float(c["x1"])) / 2.0 <= out_w for c in new_spec):
            offwin.append(col)
        if worst > MANUAL_REMAP_FLAG_PX:
            flagged.add(col)
            print(f"⚠️ manual-cells p{page}c{col}：列图几何变了，钉子已换算到新列图（最大位移 {worst:.1f}px），送人核",
                  file=sys.stderr)
    if repaged:
        lst = "、".join(f"{book}:{page}:{c}（{why}）" for c, why in sorted(repaged))
        raise ManualPinRepaged(
            f"row_segment 拒切：整列钉写入时的页图／列窗与现行对不上（页图重裁过，或同号列窗在页上挪了超半列）：{lst}（书:页:列）。"
            f"钉子还是旧页图上的，换算会落到别的列；须按新页图迁钉（geom 平移到新图、列号改成新号，参考 CV0 split_remap.py），"
            f"确认钉子仍准、要照旧换算的：册配置 row_segment.manual_repage: allow")
    if offwin:
        lst = "、".join(f"{book}:{page}:{c}" for c in sorted(offwin))
        raise ManualPinOffWindow(
            f"row_segment 拒切：整列钉按列图几何换算到现行列窗后落在列图之外（列线改了、列号错位，钉子还是旧的那一列）：{lst}（书:页:列）。"
            f"先核对册配置 vline_overrides／列数有没有变；列号移位的钉子须按新列号重钉，不要照旧坐标套")
    if nobasis and nogeom == "refuse":
        lst = "、".join(f"{book}:{page}:{c}" for c in sorted(nobasis))
        raise ManualPinNoGeom(
            f"row_segment 拒切：整列钉没记列图几何底（geom），列图变了钉框会在页面上漂（如史記 p2 漂 6–35px）：{lst}（书:页:列）。"
            f"补 geom：scripts/pins_geom_backfill.py（用钉子当时的产物包，不自动补）；确认列窗没变、要照原坐标套：册配置 row_segment.manual_nogeom: allow")
    if nobasis:
        print(f"ℹ️ manual-cells p{page} 列 {sorted(nobasis)}：钉子没记列图几何底，照原坐标套（列图变了不会自动换算；"
              f"manager `guji pipeline seg pins-backfill-geom` 可补）", file=sys.stderr)
    return out, flagged


def pin_sha(pin: list[dict]) -> str:
    """钉子内容指纹（换算前；格号、种类、框逐项参与，按格号排序）。产物列的 `pin_sha` 记的是套用时这份钉子的指纹，
    钉子改了（哪怕只差 1px、哪怕列被换算过）就对不上。"""
    import hashlib
    import json
    rows = sorted(([int(c.get("slot", 0)), str(c.get("sub") or ""), str(c.get("kind") or "char"),
                    *[round(float(c.get(a, 0.0)), 3) for a in ("y0", "y1", "x0", "x1")]] for c in pin))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12]


_pin_sha = pin_sha


def _box_ink_ratio(img, x0: float, y0: float, x1: float, y1: float, ink_threshold: int) -> float:
    """格框内墨占比（列图坐标；口径同 `row_boundaries._ink_ratio`：框内灰度 < 阈值的像素 / 框面积）。
    人钉整列格、职名列的格不走 segment_column，格框落定后在这里补算 `CellRec.ink_ratio`（此前一律 0.0）。"""
    if img is None:
        return 0.0
    h, w = img.shape[:2]
    xa, xb = max(0, min(w, int(round(x0)))), max(0, min(w, int(round(x1))))
    ya, yb = max(0, min(h, int(round(y0)))), max(0, min(h, int(round(y1))))
    patch = img[ya:yb, xa:xb]
    if patch.size == 0:
        return 0.0
    return round(float((patch < ink_threshold).sum()) / float(patch.size), 4)



def _apply_thin_strip(pc: PageCells, ctx, p: "RowSegmentParams", page: int, wins: PageWindows) -> PageCells:
    """`thin_strip_fix`（已收成固定开）：逐列把落在笔画间隙的格线挪到字间隙（`impl/keben/thin_strip`）。"""
    from ..impl.keben import thin_strip
    page_w = wins.page_size[0]
    cols, changed = [], False
    for cc in pc.columns:
        if not cc.ok or not cc.cells:
            cols.append(cc)
            continue
        img = ctx.image("column_image", column_key(page, cc.col))
        if img is not None and img.ndim == 3:
            img = img.mean(axis=2)
        body = [c for c in cc.cells if c.kind == "char" and not c.sub]
        moves, log = thin_strip.shift_boundaries(body, img, INK_THRESHOLD)
        if not moves:
            cols.append(cc)
            continue
        wrec = wins.column(cc.col)
        mapper = ColumnMapper.of(page_w, wrec) if wrec is not None else None
        cells = []
        for c in cc.cells:
            m = moves.get(c.slot) if (c.kind == "char" and not c.sub) else None
            if m is None:
                cells.append(c)
                continue
            y0, y1, x0, x1 = m
            cells.append(c.model_copy(update=dict(
                y0=y0, y1=y1, x0=x0, x1=x1,
                ink_ratio=_box_ink_ratio(img, x0, y0, x1, y1, INK_THRESHOLD),
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(x0, y0, x1, y1)]))))
        cols.append(cc.model_copy(update=dict(cells=cells, flags=[*cc.flags, *log])))
        changed = True
    return pc.model_copy(update=dict(columns=cols)) if changed else pc


def _apply_end_absorb(pc: PageCells, ctx, p: "RowSegmentParams", page: int, wins: PageWindows, manual_cols: set) -> PageCells:
    """`end_ink_absorb`（已收成固定开）：首格上边外／尾格下边外紧邻的连续墨并进格（吸收），或框外是整字时打列旗（`seg.end_absorb`）。
    开 `p.end_cell_fix` 时，纯正文整宽列改走 Rule A（`seg.end_absorb.plan_end_cell_fix`）：≥0.25h 吸收（上限 1.45×字距），
    装不下且 ≥0.5×字距则补格；骑线格、人钉列、职名列（roster）、抬头格不动。"""
    from ..seg import end_absorb as _ea
    page_w = wins.page_size[0]
    cols, changed = [], False
    for cc in pc.columns:
        if (not cc.ok or not cc.cells or cc.col in manual_cols or any(f.startswith(("roster", "manual")) for f in cc.flags)
                or any(f.startswith("straddle") for c_ in cc.cells for f in c_.flags)):
            cols.append(cc)
            continue
        img = ctx.image("column_image", column_key(page, cc.col))
        if img is None:
            cols.append(cc)
            continue
        if img.ndim == 3:
            img = img.mean(axis=2)
        period = cc.period or pc.period
        use_cell_fix = bool(p.end_cell_fix and _ea.is_end_cell_fix_eligible(cc.cells, period))
        plan = (_ea.plan_end_cell_fix(img, cc.cells, period) if use_cell_fix
                else _ea.plan_column(img, cc.cells, period))
        if not plan:
            cols.append(cc)
            continue
        wrec = wins.column(cc.col)
        mapper = ColumnMapper.of(page_w, wrec) if wrec is not None else None
        cells, flags = None, list(cc.flags)
        n_body_slots = cc.n_body_slots
        boundaries = None
        idx_shift = 0
        H = img.shape[0]
        for orig_i, end, act, e in plan:
            i = orig_i + idx_shift
            c = cc.cells[i] if cells is None else cells[i]
            if act == "overrun":
                flags.append(f"end_overrun:{end}:{c.slot}{c.sub or ''}:{e}")
                continue
            if act == "insert":
                if end == "head":
                    ny0, ny1 = max(0.0, c.y0 - period), c.y0
                else:
                    ny0, ny1 = c.y1, min(float(H), c.y1 + period)
                if ny1 <= ny0:
                    continue
                if cells is None:
                    cells = list(cc.cells)
                if boundaries is None:
                    boundaries = list(cc.boundaries)
                if end == "head":
                    new_slot, new_pos, new_order = c.slot, c.pos, c.order
                    for k in range(i, len(cells)):
                        ck = cells[k]
                        cells[k] = ck.model_copy(update=dict(slot=ck.slot + 1, pos=ck.pos + 1, order=ck.order + 1))
                    ins_at = i
                    if boundaries and ny0 < boundaries[0]:
                        boundaries.insert(0, ny0)
                else:
                    new_slot, new_pos, new_order = c.slot + 1, c.pos + 1, c.order + 1
                    for k in range(i + 1, len(cells)):
                        ck = cells[k]
                        cells[k] = ck.model_copy(update=dict(slot=ck.slot + 1, pos=ck.pos + 1, order=ck.order + 1))
                    ins_at = i + 1
                    if boundaries and ny1 > boundaries[-1]:
                        boundaries.append(ny1)
                new_cell = CellRec(
                    slot=new_slot, pos=new_pos, y0=ny0, y1=ny1, x0=c.x0, x1=c.x1,
                    kind="char", sub=None, order=new_order,
                    ink_ratio=_box_ink_ratio(img, c.x0, ny0, c.x1, ny1, INK_THRESHOLD),
                    quad_page=(None if mapper is None else
                               [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(c.x0, ny0, c.x1, ny1)]),
                    flags=["end_cell_fix", f"end_cell_insert:{end}"],
                )
                cells.insert(ins_at, new_cell)
                idx_shift += 1
                n_body_slots += 1
                flags.append(f"end_cell_insert:{end}:{c.slot}:{e}")
                continue
            if cells is None:
                cells = list(cc.cells)
            y0, y1 = c.y0, c.y1
            if end == "head":
                y0 = max(0.0, y0 - e - _ea.PAD)
            else:
                y1 = min(float(H), y1 + e + _ea.PAD)
            cells[i] = c.model_copy(update=dict(
                y0=y0, y1=y1, ink_ratio=_box_ink_ratio(img, c.x0, y0, c.x1, y1, INK_THRESHOLD),
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(c.x0, y0, c.x1, y1)]),
                flags=[*c.flags, "end_absorb"]))
            flags.append(f"end_absorb:{end}:{c.slot}{c.sub or ''}:{e}")
        upd = {"flags": flags} if cells is None else {"cells": cells, "flags": flags}
        if boundaries is not None:
            upd["n_body_slots"] = n_body_slots
            upd["boundaries"] = boundaries
        cols.append(cc.model_copy(update=upd))
        changed = True
    return pc.model_copy(update=dict(columns=cols)) if changed else pc


def _manual_follow_window(old: list[dict] | None, spec: list[dict], content_x) -> list[dict]:
    """钉子换算到新列窗后，贴着旧列窗边的格跟着窗边走（CV2 2026-12-21，脉经 2:18:2:8b，MJ 报）。

    钉子画在旧列窗里：最外侧的格（夹注左行 b 的左沿、右行 a 的右沿、整宽格的两沿）x 贴着旧窗边。后来 `column_warp.edge_expand` 把窗向外放宽，
    钉子经原图换算后仍停在旧窗边（x0 从 0 变 24），窗边外那截——越过界行的偏旁——不在任何钉格里，字框被钉格拦腰截掉（「以」左半）。
    这里把「钉子写入时 x 最外」（容差 5% 钉子总宽）的格的外沿放到新窗内容边（只外放、不收）；格框到墨还要经 `manual_ink_fit` 收，多放的空白不进产物框。
    `old`＝换算前的钉子（与 `spec` 同序同长），`content_x`＝新列窗内容区的左右沿（列图坐标）。"""
    if not old or not content_x or len(old) != len(spec):
        return spec
    ox0 = min(float(c["x0"]) for c in old)
    ox1 = max(float(c["x1"]) for c in old)
    cx0, cx1 = float(content_x[0]), float(content_x[1])
    out = []
    tol = max(0.5, 0.05 * (ox1 - ox0))                    # 手画的边差几 px（b 行左沿 2.0、个别格 0.0）都算贴着窗边
    for o, n in zip(old, spec):
        x0, x1 = float(n["x0"]), float(n["x1"])
        if float(o["x0"]) - ox0 < tol and x0 > cx0:
            x0 = cx0
        if ox1 - float(o["x1"]) < tol and x1 < cx1:
            x1 = cx1
        out.append({**n, "x0": x0, "x1": x1} if (x0, x1) != (float(n["x0"]), float(n["x1"])) else n)
    return out


def _apply_manual_cells(pc: PageCells, manual: dict[int, list[dict]], gate: GateManifest,
                        wins: PageWindows, grid_n: int = 0, geoms: dict[int, dict] | None = None,
                        img_of=None, ink_threshold: int = 128, nogeom: str = "allow", book: str | None = None,
                        follow_window: bool = False, repage: str = "allow") -> PageCells:
    """人工指定的整列格（`lookup.resolved_manual_cells`）替换算法切出的那一列。

    与职名页同一套下游约定：列级 flags 带 `roster`（闸3 不按版式格数拦、Step4 不按格线裁）加 `manual_cells`，
    `boundaries` 为空；雙行 a/b 同 slot 共 pos，`gap_center` = 两行之间的缝。未过交接闸的列不动。

    `grid_n`（职名页开了 `roster_grid_slots` 时 = 每列格数）：人裁的号是格网号、可以跳号，`n_body_slots` 取格数与
    最大号的大者（同职名分支），最大号超过格数的列打 `roster_slot_overflow`。0（缺省）＝照旧按不同号的个数。

    `img_of(col) -> 列图`（给了就按钉后的格框补算 `ink_ratio`；缺省不给＝0.0，单测用）。"""
    if not manual:
        return pc
    pin_src = manual                                       # 换算前的钉子：指纹按它算（过期判据拿中心库里的钉子比）
    manual, remapped = _remap_manual(manual, geoms, wins, pc.page, nogeom, book, repage) if geoms is not None else (manual, set())
    page_w = wins.page_size[0]
    cols = []
    for cc in pc.columns:
        spec = manual.get(cc.col)
        gc = next((g for g in gate.columns if g.col == cc.col), None)
        if spec is None or gc is None:
            cols.append(cc)
            continue
        spec = _manual_follow_window(pin_src.get(cc.col), spec, gc.content_x) if follow_window and cc.col in remapped else spec
        wrec = wins.column(cc.col)
        mapper = None
        if wrec is not None:
            mapper = ColumnMapper.of(page_w, wrec)
        # 缝按父路径算（2026-12-11 嵌套小注：`ba`／`bb` 用外层左行里嵌套两行之间的缝；一层夹注与單行小注照旧用列缝）
        gaps: dict[str, float] = {}
        for par in {(c.get("sub") or "")[:-1] for c in spec if c.get("sub")} | {""}:
            a_x = [c["x0"] for c in spec if (c.get("sub") or "") == par + "a"]
            b_x = [c["x1"] for c in spec if (c.get("sub") or "") == par + "b"]
            if a_x and b_x:
                gaps[par] = (min(a_x) + max(b_x)) / 2.0
        cells: list[CellRec] = []
        col_im = img_of(cc.col) if img_of is not None else None
        for order, c in enumerate(spec):
            kind = c.get("kind") or "char"
            cells.append(CellRec(
                ink_ratio=_box_ink_ratio(col_im, c["x0"], c["y0"], c["x1"], c["y1"], ink_threshold),
                slot=int(c["slot"]), pos=int(c["slot"]), y0=float(c["y0"]), y1=float(c["y1"]),
                x0=float(c["x0"]), x1=float(c["x1"]), kind=kind, sub=c.get("sub"), order=order,
                gap_center=gaps.get((c.get("sub") or "")[:-1]) if kind.startswith("jiazhu") else None, raised=False,
                flags=["manual"],
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2))
                            for x, y in mapper.quad_tr(c["x0"], c["y0"], c["x1"], c["y1"])])))
        n_pos = len({c.pos for c in cells})
        over = []
        if grid_n:
            top = max((c.pos for c in cells), default=0)
            n_pos = max(grid_n, top)
            over = ["roster_slot_overflow"] if top > grid_n else []
        cols.append(ColumnCells(
            ok=True, n_body_slots=n_pos, cells=cells, boundaries=[], em=None,
            flags=["roster", "manual_cells", *over, *(["manual_cells_remapped"] if cc.col in remapped else [])], col=cc.col, n_raised=0, period=gate.period,
            ref_w=gate.ref_w, content_x=gc.content_x, border_top=gc.border_top,
            border_bottom=gc.border_bottom, top_slack=0.0, pin_sha=_pin_sha(pin_src[cc.col])))
    return PageCells(page=pc.page, period=pc.period, ref_w=pc.ref_w, columns=cols)


def _ref_declared(book) -> bool:
    prof = getattr(book, "reference_profile", None)
    return bool(prof is not None and prof.declared)


def _ref_has_column(book) -> bool:
    """本册有没有可能是逐列参照的页（未声明＝有，行为照旧）。整册 none／text 时不自动配页。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return True
    return prof.default == "column" or any(s.kind == "column" for s in prof.segments)


def _pm_pins(p: "RowSegmentParams") -> str:
    """自动配页用的钉位表：逐列带格位只有 `pins` 档读；逐列无格位各档都读（已钉的页当硬约束）。"""
    return p.page_map_pins if p.page_map == "pins" or p.page_map_ref == "column_text" else ""


def _pm_ref(p: "RowSegmentParams") -> dict | None:
    """自动配页的参照类型（`row_segment_pagemap` 按它分派）；缺省 `column_slots` 给 None，走原路径。"""
    if p.page_map_ref == "column_text":
        return {"kind": "column_text", "file": p.page_map_ref_file, "overrides": p.page_map_overrides,
                **({"expect": True} if p.page_map_expect else {})}
    return None

