"""出口闸选线（2026-12-24，CV1）：界行被 `col_ink_recenter` 重定、或 `bend_outlier_px` 离群护栏改过的页，
border_detect 在 borders 里多存一份 `orig`（改前那组线＋对应 line_index.lines）。这里在出口闸里把「新线」和「原线」
各往下试跑到切行，新线变差就退回原线。设计与审议：ai-team domain/CV/CV1/开关清理-1223/。

- **没带 orig 的页**（绝大多数）：`pick_lines` 直接返回 None，什么都不做，manifest 与产物与加这个模块前逐字节相同。
- **带 orig 的页**：用临时产物仓、同一册配置，把 `column_warp → column_band → column_end → column_geometry → row_segment`
  各跑一遍（新线臂、原线臂），按 `is_worse` 判：新线放行列数少了、夹注格（jiazhu_a+jiazhu_b）少了、或首末正文列丢了，任一发生就用原线；
  只差空白格不算；两边一样用新线。结果记进 `border_detect_gate_manifest.lines_use／lines_trial`。
- 下游读 borders／line_index 经 `RunContext.product` 取数钩子：该页 `lines_use == "orig"` 就把读到的线换成 orig；
  有 orig 却读不到 manifest（闸还没跑）直接报错，不悄悄用新线。选原线的页下游本来就 consume 这份 manifest，指纹自动带上选择。
- 试跑失败（任何异常）按新线走，`lines_trial.why` 写明原因，不静默。
- **TRIAL_REV**：试跑用到的几步判定逻辑有实质改动时手动升号（测试 `tests/gates/test_line_trial.py` 钉了这几步的代码哈希，
  哈希变了而 TRIAL_REV 没升就红）。它是本模块常量，随闸代码进闸指纹。
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from ..core.step import register_product_view

TRIAL_REV = 1
TRIAL_STEPS = ("column_warp", "column_band", "column_end", "column_geometry", "row_segment")
_OVERRIDE_ATTR = "_lines_override"


# ── 判法（写死；CV0 12-24） ─────────────────────────────────────────────
def arm_metrics(geom: dict | None, cells: dict | None) -> dict:
    """从一臂的 column_geometry、cells 产物（model_dump 后的 dict）量出判法要用的数。"""
    cols = (geom or {}).get("columns") or []
    adm = [c for c in cols if c.get("admitted") and c.get("col_kind") == "body"]
    n_adm = len(adm)
    ccols = (cells or {}).get("columns") or []
    by_col = {c.get("col"): c for c in ccols}
    jz = sum(1 for c in ccols for x in (c.get("cells") or []) if x.get("kind") in ("jiazhu_a", "jiazhu_b"))
    n_cells = sum(1 for c in ccols for x in (c.get("cells") or []) if x.get("kind") != "blank")
    body_cols = [c.get("col") for c in cols if c.get("col_kind") == "body"] or [c.get("col") for c in cols]

    def _lost(col) -> bool:
        if col is None:
            return False
        g = next((c for c in cols if c.get("col") == col), None)
        if g is None or g.get("col_kind") != "body" or not g.get("admitted"):
            return True
        cc = by_col.get(col)
        return cc is None or not any(x.get("kind") != "blank" for x in (cc.get("cells") or []))

    first, last = (cols[0].get("col"), cols[-1].get("col")) if cols else (None, None)
    return {"admitted": bool((geom or {}).get("admitted")), "n_admitted": n_adm, "jiazhu": jz, "cells": n_cells,
            "edge_lost": [c for c in (first, last) if _lost(c)] if cols else []}


def decide(new: dict, orig: dict) -> tuple[str, str]:
    """两臂指标 → (用哪组线, 理由)。先看出口闸：只新线放行用新线（023:4、145 原线被拒）；只原线放行用原线；
    两臂都拒用新线（保持原拒因，不因多了原线把页变拒）；两臂都放行才按 `is_worse` 判。"""
    gn, go = new.get("gate_admitted", True), orig.get("gate_admitted", True)
    if gn and not go:
        return "new", "只新线过出口闸"
    if go and not gn:
        return "orig", "只原线过出口闸（新线被拒）"
    if not gn and not go:
        return "new", "两臂都被出口闸拒，用新线"
    why = is_worse(new, orig)
    return ("orig", why) if why else ("new", "新线不比原线差")


def is_worse(new: dict, orig: dict) -> str | None:
    """新线比原线差返回理由，否则 None。差＝放行列数少了、夹注格少了、首末正文列新丢了；只差空白格不算。"""
    if new["n_admitted"] < orig["n_admitted"]:
        return f"放行列 {orig['n_admitted']}→{new['n_admitted']}"
    if new["jiazhu"] < orig["jiazhu"]:
        return f"夹注格 {orig['jiazhu']}→{new['jiazhu']}"
    lost = [c for c in new["edge_lost"] if c not in orig["edge_lost"]]
    if lost:
        return f"首末正文列丢 {lost}"
    return None


# ── 取数钩子 ─────────────────────────────────────────────────────────────
def _orig_of(ctx, page: int):
    """这一页 borders 的 orig（不经钩子读）；没产物或没 orig 返回 None。"""
    try:
        b = ctx.raw_product("borders", page)
    except FileNotFoundError:
        return None
    return b.orig


def _use_of(ctx, page: int) -> str:
    ov = getattr(ctx, _OVERRIDE_ATTR, None)
    if ov and page in ov:
        return ov[page]
    try:
        m = ctx.raw_product("border_detect_gate_manifest", page)
    except FileNotFoundError:
        raise RuntimeError(f"第 {page} 页 borders 带 orig（线被重定/护栏改过），但出口闸 manifest 还没有——不能悄悄用新线，先跑 border_detect_gate")
    if m.lines_use is None:
        raise RuntimeError(f"第 {page} 页 borders 带 orig，但出口闸 manifest 没有 lines_use——manifest 是旧闸跑的，重跑 border_detect_gate")
    return m.lines_use


def _view_borders(ctx, page: int, obj):
    if obj.orig is None:
        return obj
    if _use_of(ctx, page) != "orig":
        return obj
    from ..products.kinds.borders import Borders
    return Borders.model_validate(obj.orig["borders"])


def _view_line_index(ctx, page: int, obj):
    o = _orig_of(ctx, page)
    if o is None or _use_of(ctx, page) != "orig":
        return obj
    from ..products.kinds.line_index import LineRec
    return obj.model_copy(update={"lines": [LineRec.model_validate(x) for x in o["lines"]]})


register_product_view("borders", _view_borders)
register_product_view("line_index", _view_line_index)


def clear_override(ctx, page: int) -> None:
    ov = getattr(ctx, _OVERRIDE_ATTR, None)
    if ov:
        ov.pop(page, None)


# ── 试跑 ─────────────────────────────────────────────────────────────────
def _seed(tstore, book_id: str, step_id: str, page: int, products: dict) -> None:
    from ..core.spec import page_key
    from ..products.manifest import ManifestEntry
    key = page_key(page)
    _, sha = tstore.write(book_id, step_id, key, products)
    tstore.manifest(book_id, step_id).put(ManifestEntry(key=key, fingerprint="line_trial", sha256=sha, status="ok"))


def _run_arm(ctx, page: int, gate_step, borders, line_index) -> dict:
    """一臂：borders／line_index 种进临时仓，算本臂的出口闸 manifest 也种进去，再把试跑几步跑到切行，量指标。"""
    from ..core.engine import Engine
    from ..core.spec import page_key
    from ..products.cache import ImageCache
    from ..products.store import ProductStore
    book_id = ctx.book.id
    with tempfile.TemporaryDirectory(prefix="line_trial_") as td:
        tstore = ProductStore(root=Path(td) / "p")
        tcache = ImageCache(root=Path(td) / "c")
        eng = Engine(ctx.book, ctx.pipeline, store=tstore, cache=tcache, log=lambda s: None)
        # 其余上游（页面巡检）原样搬：它不依赖界行
        for sid in ("page_survey",):
            if ctx.pipeline is not None and sid in ctx.pipeline.steps and ctx.store.exists(book_id, sid, page_key(page)):
                _seed(tstore, book_id, sid, page, {k: ctx.store.read(book_id, sid, page_key(page), k)
                                                   for k in _kinds_of(sid)})
        _seed(tstore, book_id, "border_detect", page, {"borders": borders, "line_index": line_index})
        man = gate_step._judge(eng.ctx, page)
        _seed(tstore, book_id, "border_detect_gate", page, man)
        gate_ok = bool(man["border_detect_gate_manifest"].admitted)
        steps = [s for s in TRIAL_STEPS if s in ctx.pipeline.steps]
        eng.run(steps=steps, pages=[page], force=True)
        key = page_key(page)
        geom = tstore.read(book_id, "column_geometry", key, "column_geometry")
        cells = tstore.read(book_id, "row_segment", key, "cells")
        met = arm_metrics(geom.model_dump(mode="json") if geom is not None else None,
                          cells.model_dump(mode="json") if cells is not None else None)
        met["gate_admitted"] = gate_ok
        return met


def _kinds_of(step_id: str) -> tuple[str, ...]:
    from ..core.step import STEPS
    return tuple(STEPS[step_id].spec.produces)


def pick_lines(ctx, page: int, gate_step) -> dict | None:
    """带 orig 的页：试跑两臂选线，返回 {use, why, new, orig}，并把选择放进 ctx 的临时覆盖（供本次判闸用）；
    没带 orig 的页返回 None。"""
    o = _orig_of(ctx, page)
    if o is None:
        return None
    from ..products.kinds.borders import Borders
    from ..products.kinds.line_index import LineRec
    new_b = ctx.raw_product("borders", page)
    new_li = ctx.raw_product("line_index", page)
    new_b = new_b.model_copy(update={"orig": None})
    orig_b = Borders.model_validate(o["borders"])
    orig_li = new_li.model_copy(update={"lines": [LineRec.model_validate(x) for x in o["lines"]]})
    out: dict[str, Any] = {"by": o.get("by"), "rev": TRIAL_REV}
    try:
        out["new"] = _run_arm(ctx, page, gate_step, new_b, new_li)
        out["orig"] = _run_arm(ctx, page, gate_step, orig_b, orig_li)
        out["use"], out["why"] = decide(out["new"], out["orig"])
    except Exception as e:                       # noqa: BLE001 —— 试跑失败按新线走，原因写明，不静默
        out["use"] = "new"
        out["why"] = f"trial_error：{type(e).__name__}: {e}"[:300]
    ov = getattr(ctx, _OVERRIDE_ATTR, None)
    if ov is None:
        ov = {}
        setattr(ctx, _OVERRIDE_ATTR, ov)
    ov[page] = out["use"]
    return out
