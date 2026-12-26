# -*- coding: utf-8 -*-
"""`row_segment` 后处理修补（端墨吸收／超界旗／薄条／骑线／题列旗）须保留备选列；
真正替换主切法的步骤（标题列／封面模板／职名列／人钉列）仍应剔除该列备选。"""
from __future__ import annotations

import json

import numpy as np
import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册步骤与产物
from helpers import make_book, run_keben_chain
from open_guji_cv.core.spec import column_key
from open_guji_cv.core.step import STEPS, RunContext
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.seg import end_absorb as ea
from open_guji_cv.steps import row_segment as rs


def _setup_page(tmp_path, monkeypatch, *, n_cols: int = 4, n_chars: int = 8):
    """合成 4 列刻本页跑至 `column_geometry`，写出所有列的 `alt_cuts`（`src: model:g5`），
    返回 `(ctx, base_pc, alt_table_path)`。"""
    book = make_book(expected_cols=n_cols, chars_per_line=n_chars)
    ctx, _ = run_keben_chain(
        tmp_path, monkeypatch, book=book, through="column_geometry",
        h=1200, n_cols=n_cols, w=500, period=100,
        col_n_chars={c: n_chars for c in range(1, n_cols + 1)},
    )
    c_base = RunContext(
        ctx.book, ctx.store, ctx.cache,
        params={"row_segment": rs.RowSegmentParams(cut_judge="rule", jiazhu_net="")},
        log=lambda s: None,
    )
    base_pc = STEPS["row_segment"].run_page(c_base, 1)["cells"]
    rows = []
    for cc in base_pc.columns:
        if not cc.ok or not cc.cells:
            continue
        h = ctx.image("column_image", column_key(1, cc.col)).shape[0]
        x0, x1 = cc.content_x
        # 故意多切一格（与主切法墨格不同），确保不会被 `_alt_same_ink_cells` 去重
        y_top, y_bot = cc.cells[0].y0, cc.cells[-1].y1
        edges = np.linspace(y_top, y_bot, len(cc.cells) + 2)
        alt_cells = [
            {"slot": i + 1, "sub": None, "kind": "char", "x0": float(x0), "x1": float(x1),
             "y0": float(edges[i]), "y1": float(edges[i + 1])}
            for i in range(len(cc.cells) + 1)
        ]
        rows.append({
            "vol": book.id, "page": 1, "col": cc.col, "col_h": int(h),
            "src": "model:g5", "cells": alt_cells,
        })
    alt_path = tmp_path / "alt_g5.jsonl"
    alt_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return ctx, base_pc, alt_path


def _run_seg(ctx, alt_path, **kw) -> PageCells:
    p = rs.RowSegmentParams(cut_judge="rule", jiazhu_net="", alt_cuts=str(alt_path), alt_cells_first=True, **kw)
    c2 = RunContext(ctx.book, ctx.store, ctx.cache, params={"row_segment": p}, log=lambda s: None)
    return STEPS["row_segment"].run_page(c2, 1)["cells"]


def test_apply_end_absorb_overrun_does_not_clone_cells(tmp_path, monkeypatch):
    """`_apply_end_absorb` 只命中 `overrun` 时只追加列旗，不拷贝替换 `cc.cells`；命中 `absorb` 才更新 `cells`。"""
    ctx, base_pc, _ = _setup_page(tmp_path, monkeypatch)
    wins = ctx.product("column_windows", 1)
    p = rs.RowSegmentParams(cut_judge="rule", end_ink_absorb=True)
    cols = [c.col for c in base_pc.columns if c.ok and len(c.cells) >= 4]
    c_over, c_abs = cols[0], cols[1]
    orig_by = {c.col: c for c in base_pc.columns}

    def fake_plan(img, cells, period):
        # 借 cells 身份区分两列
        if cells is orig_by[c_over].cells:
            return [(0, "head", "overrun", 95)]
        if cells is orig_by[c_abs].cells:
            return [(len(cells) - 1, "tail", "absorb", 20)]
        return []

    monkeypatch.setattr(ea, "plan_column", fake_plan)
    got = rs._apply_end_absorb(base_pc, ctx, p, 1, wins, set())
    got_by = {c.col: c for c in got.columns}

    assert got_by[c_over].cells is orig_by[c_over].cells
    assert any(f.startswith("end_overrun:head:") for f in got_by[c_over].flags)

    assert got_by[c_abs].cells is not orig_by[c_abs].cells
    assert got_by[c_abs].cells[-1].y1 > orig_by[c_abs].cells[-1].y1
    assert "end_absorb" in got_by[c_abs].cells[-1].flags
    assert any(f.startswith("end_absorb:tail:") for f in got_by[c_abs].flags)


def test_run_page_end_overrun_and_absorb_keep_alt_columns(tmp_path, monkeypatch):
    """`end_overrun`（只打旗）和 `end_absorb`（延首／尾格 y0/y1）都必须保留该列的 `alt_columns`。"""
    ctx, base_pc, alt_path = _setup_page(tmp_path, monkeypatch)
    ok_cols = [c.col for c in base_pc.columns if c.ok]
    c_over, c_abs = ok_cols[0], ok_cols[1]

    calls = iter([c.col for c in base_pc.columns if c.ok])

    def fake_plan(img, cells, period):
        col = next(calls)
        if col == c_over:
            return [(0, "head", "overrun", 96)]
        if col == c_abs:
            return [(len(cells) - 1, "tail", "absorb", 25)]
        return []

    monkeypatch.setattr(ea, "plan_column", fake_plan)
    got = _run_seg(ctx, alt_path, end_ink_absorb=True)
    col_by = {c.col: c for c in got.columns}
    alt_by = {c.col: c for c in got.alt_columns}

    assert any(f.startswith("end_overrun:head:") for f in col_by[c_over].flags)
    assert any(f.startswith("end_absorb:tail:") for f in col_by[c_abs].flags)
    assert c_over in alt_by and alt_by[c_over].origin == "model"
    assert c_abs in alt_by and alt_by[c_abs].origin == "model"
    assert set(alt_by) == set(ok_cols)


def test_run_page_header_ref_thin_strip_and_straddle_keep_alt_columns(tmp_path, monkeypatch):
    """`_header_ref_flags`（加旗）、`_apply_thin_strip`（挪界）、`_apply_straddle`（骑线标旗）都只修补主切法，须保留备选列。"""
    ctx, base_pc, alt_path = _setup_page(tmp_path, monkeypatch)
    ok_cols = [c.col for c in base_pc.columns if c.ok]
    c_href, c_thin, c_sr, c_sl = ok_cols[0], ok_cols[1], ok_cols[2], ok_cols[3]

    # 1. _header_ref_flags 仅给 c_href 加旗
    def fake_href(ctx_, p_, page_, pc_):
        cols = [
            cc.model_copy(update={"flags": [*cc.flags, "header_ref:三國志卷十一"]}) if cc.col == c_href else cc
            for cc in pc_.columns
        ]
        return pc_.model_copy(update={"columns": cols})

    monkeypatch.setattr(rs.RowSegmentStep, "_header_ref_flags", staticmethod(fake_href))

    # 2. _apply_thin_strip 仅给 c_thin 挪第一格下沿
    from open_guji_cv.impl.keben import thin_strip
    seen = iter(ok_cols)

    def fake_shift(body, img, thr):
        col = next(seen)
        if col == c_thin and body:
            c0 = body[0]
            return {c0.slot: (c0.y0, c0.y1 - 4.0, c0.x0, c0.x1)}, ["thin_strip:test"]
        return {}, []

    monkeypatch.setattr(thin_strip, "shift_boundaries", fake_shift)

    # 3. _apply_straddle 标 c_sr 与 c_sl 第 1 格骑线
    monkeypatch.setattr(rs, "straddle_pairs", lambda raw, pc_, cfg: [(c_sr, 1, c_sl, 1)])

    got = _run_seg(ctx, alt_path, thin_strip_fix=True, straddle_merge={"min_width": 0.5})
    col_by = {c.col: c for c in got.columns}
    alt_cols = {c.col for c in got.alt_columns}

    assert any(f.startswith("header_ref:") for f in col_by[c_href].flags)
    assert "thin_strip:test" in col_by[c_thin].flags
    assert any(f.startswith(f"straddle:{c_sl}:1") for f in col_by[c_sr].cells[0].flags)
    assert any(f.startswith(f"straddle_into:{c_sr}:1") for f in col_by[c_sl].cells[0].flags)
    assert alt_cols == set(ok_cols)


@pytest.mark.parametrize("method_name", ["_header_columns", "_cover_tpl", "_roster_cols"])
def test_run_page_replacing_methods_drop_alt_for_replaced_col_only(tmp_path, monkeypatch, method_name):
    """`_header_columns` / `_cover_tpl` / `_roster_cols` 整列替换主切法时，剔除该列备选、保留其余列备选。"""
    ctx, base_pc, alt_path = _setup_page(tmp_path, monkeypatch)
    ok_cols = [c.col for c in base_pc.columns if c.ok]
    c_rep, c_absorb = ok_cols[0], ok_cols[1]

    def fake_replace(self, ctx_, p_, page_, gate_, wins_, pc_):
        cols = []
        for cc in pc_.columns:
            if cc.col == c_rep:
                new_cells = [
                    CellRec(slot=1, pos=1, y0=50.0, y1=150.0, x0=cc.cells[0].x0, x1=cc.cells[0].x1, kind="char", order=0)
                ]
                cols.append(cc.model_copy(update={"cells": new_cells, "boundaries": [], "flags": [*cc.flags, "roster"]}))
            else:
                cols.append(cc)
        return PageCells(page=pc_.page, period=pc_.period, ref_w=pc_.ref_w, columns=cols)

    monkeypatch.setattr(rs.RowSegmentStep, method_name, fake_replace)

    # 同页另一列同时触发 end_absorb，确保互不干扰
    def fake_plan(img, cells, period):
        return [(0, "head", "absorb", 15)]

    monkeypatch.setattr(ea, "plan_column", fake_plan)
    got = _run_seg(ctx, alt_path, end_ink_absorb=True)
    alt_cols = {c.col for c in got.alt_columns}

    assert c_rep not in alt_cols
    assert c_absorb in alt_cols
    assert alt_cols == set(ok_cols) - {c_rep}


def test_run_page_manual_cells_drops_alt_while_end_absorb_col_keeps_alt(tmp_path, monkeypatch):
    """人钉列（`_apply_manual_cells`）替换主切法时剔除该列备选；同页触发 `end_absorb` 的另一列仍保留备选。"""
    ctx, base_pc, alt_path = _setup_page(tmp_path, monkeypatch)
    ok_cols = [c.col for c in base_pc.columns if c.ok]
    c_man, c_abs = ok_cols[0], ok_cols[1]
    c0 = next(c for c in base_pc.columns if c.col == c_man)
    x0, x1 = c0.content_x
    manual_spec = {
        c_man: [
            {"slot": 1, "sub": None, "kind": "char", "x0": float(x0), "x1": float(x1), "y0": 60.0, "y1": 160.0},
            {"slot": 2, "sub": None, "kind": "char", "x0": float(x0), "x1": float(x1), "y0": 160.0, "y1": 260.0},
        ]
    }
    from open_guji_cv.feedback.seg_overrides import SegOverrides
    monkeypatch.setattr(SegOverrides, "page_manual", lambda self, page: manual_spec)
    monkeypatch.setattr(rs, "_page_manual_geom", lambda book_id, page: {})
    monkeypatch.setattr(ea, "plan_column", lambda img, cells, period: [(0, "head", "absorb", 15)])

    got = _run_seg(ctx, alt_path, end_ink_absorb=True, manual_nogeom="allow")
    col_by = {c.col: c for c in got.columns}
    alt_cols = {c.col for c in got.alt_columns}

    assert "manual_cells" in col_by[c_man].flags
    assert any(f.startswith("end_absorb:head:") for f in col_by[c_abs].flags)
    assert c_man not in alt_cols
    assert c_abs in alt_cols
    assert alt_cols == set(ok_cols) - {c_man}
