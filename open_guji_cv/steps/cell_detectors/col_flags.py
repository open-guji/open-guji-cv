# -*- coding: utf-8 -*-
"""列旗探测器（4c `cell_state`）：零 `r.admit`／`seed_admit`／`admit_score` 依赖。"""
from __future__ import annotations

import re

from ...core.step import RunContext
from ...products.alt_id import alt_id_of, want_alt_id
from ..decide import _opt

_JIAZHU_UNEVEN_RE = re.compile(r"jiazhu_uneven:(\d+)-(\d+)")


def jiazhu_uneven_spans(ctx: RunContext, page: int) -> dict[int, list[tuple[int, int]]]:
    """列旗 `jiazhu_uneven:<首格>-<末格>` → {列: [(首格, 末格)…]}（只读 Step3 字格的列旗，不看放行状态；4c `cell_state` 的证据）。
    备选格网（alt_columns）的列旗一并认；一列有多份备选（`alt_k`）时按 (列, alt_id) 分开认：只认这一遍钉住的那份（`AltView.alt_id`，
    没钉＝a1），a2／a3 的列旗不连带 a1。读不到字格或没有这面列旗就是空表。"""
    cells = _opt(ctx, "cells", page)
    if cells is None:
        return {}
    spans: dict[int, list[tuple[int, int]]] = {}
    pinned = ctx.alt_id(page) if hasattr(ctx, "alt_id") else None
    alts = [c for c in (getattr(cells, "alt_columns", None) or []) if alt_id_of(c) == want_alt_id(pinned, c.col)]
    for cc in list(cells.columns) + alts:
        for fl in cc.flags or []:
            m = _JIAZHU_UNEVEN_RE.match(fl)
            if m:
                spans.setdefault(cc.col, []).append((int(m.group(1)), int(m.group(2))))
    return spans


def header_formula_lines(ctx: RunContext, page: int, p) -> dict[int, str]:
    """题列（列旗 `header_ref:<整理本行>`）整行是套语的列 → {列: 整理本行}（读 Step3 列旗，不看放行状态；4c `cell_state` 的证据）。
    备选格网（`cells.alt_columns`）按 `(col, alt_id)` 一并认：只认这一遍钉住的那份（`AltView.alt_id`，没钉＝a1），
    a2／a3 的列旗不连带 a1。"""
    cells = _opt(ctx, "cells", page)
    if cells is None:
        return {}
    formula = re.compile(p.lane_header_formula_re)
    lines: dict[int, str] = {}
    pinned = ctx.alt_id(page) if hasattr(ctx, "alt_id") else None
    alts = [c for c in (getattr(cells, "alt_columns", None) or []) if alt_id_of(c) == want_alt_id(pinned, c.col)]
    for cc in list(cells.columns) + alts:
        # 列端有格被判成框线／碎墨记空（layout_frame_junk）＝这一列格位与字对不上，数字数靠不住
        if any(fl.startswith("layout_frame_junk") for fl in cc.flags or []):
            continue
        for fl in cc.flags or []:
            if fl.startswith("header_ref:") and formula.fullmatch(fl[len("header_ref:"):]):
                lines[cc.col] = fl[len("header_ref:"):]
    return lines
