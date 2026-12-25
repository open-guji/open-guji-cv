# -*- coding: utf-8 -*-
"""column_geometry 官衔页（page_kind_guanxian）：guanxian_layout 给的窗宽窄不等，列宽偏离页中位不当拒因（史記 17 等 9 册第 1 页整页 0 格）；
窄于页中位窗宽 0.2 倍的窗（书名叶外框细边）记非正文。正文页口径不变。自造数据（CV2 2026-12-25）。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, make_gate1, synth_page
from open_guji_cv.core.step import STEPS

PAGE, W, H = 1, 1100, 1400
XS = [40, 340, 361, 661, 811, 911, 1011]        # 窗宽 300、21、300、150、100、100


def _run(tmp_path, flags):
    img, borders = synth_page(w=W, h=H, n_cols=len(XS) - 1, xs=XS, period=60)
    book = make_book(expected_cols=len(XS) - 1)
    ctx = make_ctx(tmp_path, book, raw={PAGE: img})
    ctx.store.write(book.id, "border_detect", f"p{PAGE:04d}", {"borders": borders})
    g1 = make_gate1(PAGE, n_cols=len(XS) - 1, expected_cols=len(XS) - 1, page_type="body")
    g1.flags = list(flags)
    ctx.store.write(book.id, "border_detect_gate", f"p{PAGE:04d}", {"border_detect_gate_manifest": g1})
    for sid in ("column_warp", "column_band", "column_end"):
        ctx.store.write(book.id, sid, f"p{PAGE:04d}", STEPS[sid].run_page(ctx, PAGE))
    return STEPS["column_geometry"].run_page(ctx, PAGE)["column_geometry"]


def test_body_page_uneven_widths_rejected_as_before(tmp_path):
    g = _run(tmp_path, [])
    assert any("几何正常的列只剩" in r for r in g.reject)           # 宽窄不等的正文页：几何正常的列不过半，口径不变


def test_guanxian_page_uneven_widths_not_rejected_narrow_window_non_body(tmp_path):
    g = _run(tmp_path, ["page_kind_guanxian：册配置点名"])
    assert not any("几何正常的列只剩" in r for r in g.reject), g.reject
    by = {c.col: c for c in g.columns}
    assert any("non_body_column" in r for r in by[2].reject) and not by[2].admitted      # 21px 细边窗
    assert all(by[i].admitted for i in (3, 4, 5)), {i: by[i].reject for i in by}   # 其余宽窄不等的窗照常（贴边的第 1、6 列被列类型兜底判版心是合成图的鱼尾，真书由配方的 col_kind_pages 钉 body，不是本改动）
