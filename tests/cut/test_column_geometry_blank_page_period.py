# -*- coding: utf-8 -*-
"""column_geometry：无墨空栏页、册没配 period_prior 时用版框格距兜底，不整页拒收（CV2，2026-12-22）。

后汉书 09 p53 是空栏页（界行齐全、栏内无字）。6d788f3 把不足自相关窗口的短列从周期估计里剔掉后，页上没有任何一列
够长 → `estimate_shared_period` 抛「no column produced a usable period estimate」；册没配 period_prior（后汉书不能配，
118 会把考證页的窗口收错）→ 整页 period_fallback 拒收、8 列 0 格（页级未过 L1），旧包是 8 列×21 个空格。
"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类
from helpers import make_book, make_borders, make_ctx, make_gate1, ruled_page
from open_guji_cv.core.step import STEPS

PAGE = 1
W, H, NCOLS = 900, 1400, 9


def _run(tmp_path, period_prior=None, page=None):
    book = make_book(expected_cols=NCOLS, period_prior=period_prior)
    ctx = make_ctx(tmp_path, book, raw={PAGE: ruled_page(W, H, NCOLS) if page is None else page})
    ctx.store.write(book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(W, H, NCOLS)})
    ctx.store.write(book.id, "border_detect_gate", f"p{PAGE:04d}",
                    {"border_detect_gate_manifest": make_gate1(PAGE, n_cols=NCOLS, expected_cols=NCOLS, page_type="body")})
    for sid in ("column_warp", "column_band", "column_end"):
        ctx.store.write(ctx.book.id, sid, f"p{PAGE:04d}", STEPS[sid].run_page(ctx, PAGE))
    return STEPS["column_geometry"].run_page(ctx, PAGE)["column_geometry"]


def test_blank_page_without_prior_uses_frame_pitch(tmp_path):
    g = _run(tmp_path)
    assert g.admitted is True, g.reject
    assert g.period and g.period > 0 and g.period_from_prior is True
    assert any(f.startswith("period_fallback") and "版框格距" in f for f in g.flags)


def test_blank_page_with_prior_still_uses_prior(tmp_path):
    g = _run(tmp_path, period_prior=60.0)
    assert g.admitted is True and g.period == 60.0
    assert not any("版框格距" in f for f in g.flags)
