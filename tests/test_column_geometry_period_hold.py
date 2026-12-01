# -*- coding: utf-8 -*-
"""`column_geometry.period_hold`：页级 period 记账（CV2 Q8，2026-12-01）。

页级 period 是逐列自相关取中位，第一步的线挪一两个像素它就跳，2d 的格线跟着成片变。记账后：估值离记账值不远
（`period_hold_tol`）就沿用记账值；差得多说明这页真变了，用估值。关着（缺省空）参数 dump 不变。
估值用 monkeypatch 钉住，只测拿到估值后怎么处置（同 `test_column_gate_period_prior.py` 的写法）。
"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类
from helpers import body_page, make_book, make_borders, make_ctx, make_gate1
from open_guji_cv.core.step import STEPS

PAGE = 1
W, H, NCOLS = 900, 1400, 9


def _pin_estimate(monkeypatch, value):
    import open_guji_cv.steps.column_geometry as cg
    monkeypatch.setattr(cg, "estimate_shared_period", lambda *a, **k: value)


def _run(tmp_path, period_prior=None, **params):
    book = make_book(expected_cols=NCOLS, period_prior=period_prior,
                     params={"column_geometry": params} if params else {})
    ctx = make_ctx(tmp_path, book, raw={PAGE: body_page(W, H, NCOLS, period=60)})
    ctx.store.write(book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(W, H, NCOLS)})
    ctx.store.write(book.id, "border_detect_gate", f"p{PAGE:04d}",
                    {"border_detect_gate_manifest": make_gate1(PAGE, n_cols=NCOLS, expected_cols=NCOLS, page_type="body")})
    for sid in ("column_warp", "column_band", "column_end"):
        ctx.store.write(ctx.book.id, sid, f"p{PAGE:04d}", STEPS[sid].run_page(ctx, PAGE))
    return STEPS["column_geometry"].run_page(ctx, PAGE)["column_geometry"]


def test_off_keeps_params_hash():
    from open_guji_cv.core.engine import params_hash
    from open_guji_cv.steps.column_geometry import ColumnGeometryParams
    d = ColumnGeometryParams().model_dump(mode="json")
    assert "period_hold" not in d and "period_hold_tol" not in d
    assert params_hash(ColumnGeometryParams()) != params_hash(ColumnGeometryParams(period_hold={1: 60.0}))


def test_hold_near_estimate(tmp_path, monkeypatch):
    """估值 58.5、记账 60（差 2.5%）：沿用 60，打旗；别的页的记账不影响本页。"""
    _pin_estimate(monkeypatch, 58.5)
    g = _run(tmp_path / "a", period_hold={PAGE: 60.0})
    assert g.period == 60.0 and g.period_from_prior is False
    assert any(f.startswith("period_hold：") for f in g.flags)
    other = _run(tmp_path / "b", period_hold={7: 60.0})
    assert other.period == 58.5 and not any("period_hold" in f for f in other.flags)


def test_hold_equal_estimate_is_byte_identical(tmp_path, monkeypatch):
    """记账值＝估值（没扰动的那一遍）：产物与没开时逐字段相同，不打旗。"""
    _pin_estimate(monkeypatch, 60.0)
    base = _run(tmp_path / "a")
    held = _run(tmp_path / "b", period_hold={PAGE: 60.0})
    assert held.model_dump() == base.model_dump()


def test_hold_off_when_far(tmp_path, monkeypatch):
    """估值 70、记账 60（差 17%，超 8%）：这页真变了，用估值，打旗 period_hold_off。"""
    _pin_estimate(monkeypatch, 70.0)
    g = _run(tmp_path, period_hold={PAGE: 60.0})
    assert g.period == 70.0
    assert any(f.startswith("period_hold_off") for f in g.flags)


def test_hold_still_checked_against_prior(tmp_path, monkeypatch):
    """记账值照样过 period_prior_tol：记账 60、先验 115 → 回落先验。"""
    _pin_estimate(monkeypatch, 61.0)
    g = _run(tmp_path, period_prior=115.0, period_hold={PAGE: 60.0})
    assert g.period == 115.0 and g.period_from_prior is True
