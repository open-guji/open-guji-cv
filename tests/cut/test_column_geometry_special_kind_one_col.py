# -*- coding: utf-8 -*-
"""column_geometry：册配置点名的特殊页型（官衔页书名叶只有一栏）栏数少于常规门槛也照估周期；正文页门槛不变。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_borders, make_ctx, make_gate1, ruled_page
from open_guji_cv.core.step import STEPS

PAGE, W, H = 1, 400, 1400


def _run(tmp_path, flags):
    book = make_book(expected_cols=1)
    ctx = make_ctx(tmp_path, book, raw={PAGE: ruled_page(W, H, 1)})
    ctx.store.write(book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(W, H, 1)})
    g1 = make_gate1(PAGE, n_cols=1, expected_cols=1, page_type="body")
    g1.flags = list(flags)
    ctx.store.write(book.id, "border_detect_gate", f"p{PAGE:04d}", {"border_detect_gate_manifest": g1})
    for sid in ("column_warp", "column_band", "column_end"):
        ctx.store.write(book.id, sid, f"p{PAGE:04d}", STEPS[sid].run_page(ctx, PAGE))
    return STEPS["column_geometry"].run_page(ctx, PAGE)["column_geometry"]


def test_body_page_with_one_column_still_rejected(tmp_path):
    g = _run(tmp_path, [])
    assert any("几何正常的列只剩" in r for r in g.reject)


def test_special_kind_page_with_one_column_not_rejected_for_count(tmp_path):
    g = _run(tmp_path, ["page_kind_guanxian：册配置点名"])
    assert not any("几何正常的列只剩" in r for r in g.reject)
