# -*- coding: utf-8 -*-
"""column_band.inner_bar_span＋stroke_guard 0.35 缺省开（CV2 2026-12-06，CV0 开关审计；两项成对，量过的组合）。

- 指纹口径：没写键的书不进 hash／dump（与改缺省前缺省关相同）；写关的普通 dump 留关值、算指纹时去键；显式写开的书仍带键。
- 端到端：真页（刻本，带双层版框与界行）与合成页各从头跑到 column_band，缺省＝显式写开，且与显式写关一样跑得通、列数不变。
"""
from __future__ import annotations

import pytest

from helpers import run_keben_chain, run_keben_from_raw, make_book
from open_guji_cv.steps.column_band import ColumnBandParams

OFF = {"column_band": {"inner_bar_span": False, "stroke_guard": 0.0}}
ON = {"column_band": {"inner_bar_span": True, "stroke_guard": 0.35}}


def _dump(p, hashing):
    return p.model_dump(context={"hash": True} if hashing else None)


def test_defaults_are_on():
    p = ColumnBandParams()
    assert p.inner_bar_span is True and p.stroke_guard == 0.35


def test_unset_not_in_dump_or_hash():
    d0, d1 = _dump(ColumnBandParams(), False), _dump(ColumnBandParams(), True)
    for d in (d0, d1):
        assert "inner_bar_span" not in d and "stroke_guard" not in d


def test_explicit_off_dump_keeps_hash_drops():
    p = ColumnBandParams(inner_bar_span=False, stroke_guard=0.0)
    d = _dump(p, False)
    assert d["inner_bar_span"] is False and d["stroke_guard"] == 0.0        # 重建参数不落回缺省开
    h = _dump(p, True)
    assert "inner_bar_span" not in h and "stroke_guard" not in h            # 指纹同改前（缺省关、无键）


def test_explicit_on_stays_in_hash():
    p = ColumnBandParams(inner_bar_span=True, stroke_guard=0.35)
    h = _dump(p, True)
    assert h["inner_bar_span"] is True and h["stroke_guard"] == 0.35        # 写了键的书（脉经 2、全唐文）指纹不变
    assert _dump(ColumnBandParams(stroke_guard=0.5), True)["stroke_guard"] == 0.5   # 史記 02 的 0.5 覆盖不受影响


@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_e2e_real_page_default_equals_explicit_on(ws, keben_book, fixture_page, monkeypatch, tmp_path):
    import dataclasses
    runs = {}
    for name, params in (("default", {}), ("on", ON), ("off", OFF)):
        book = dataclasses.replace(keben_book, params={**keben_book.params, **params})
        _ctx, prods = run_keben_from_raw(tmp_path / name, monkeypatch, book=book, gray=fixture_page, through="column_band")
        runs[name] = prods
    assert repr(runs["default"]["column_bands"]) == repr(runs["on"]["column_bands"])      # 缺省＝显式写开
    assert len(runs["off"]["column_bands"].columns) == len(runs["default"]["column_bands"].columns)         # 两臂列数一致、关着照样跑通


def test_e2e_synth_page_default_equals_explicit_on(tmp_path, monkeypatch):
    outs = {}
    for name, params in (("default", {}), ("on", ON), ("off", OFF)):
        book = make_book(params=params, expected_cols=8)
        _ctx, prods = run_keben_chain(tmp_path / name, monkeypatch, book=book, through="column_band", n_cols=8)
        outs[name] = prods
    assert repr(outs["default"]["column_bands"]) == repr(outs["on"]["column_bands"])
    assert len(outs["off"]["column_bands"].columns) == len(outs["default"]["column_bands"].columns)


def test_inner_ink_default_on_and_fingerprint_neutral():
    """stroke_guard_inner_ink 2026-12-17 起缺省 0.10：没写键的书不进 dump／hash（指纹同改前）；写关的 dump 留 0、hash 去键。"""
    from open_guji_cv.steps.column_band import bar_kwargs
    p = ColumnBandParams()
    assert p.stroke_guard_inner_ink == 0.10
    assert bar_kwargs(p)["guard_inner_ink"] == 0.10
    for d in (_dump(p, False), _dump(p, True)):
        assert "stroke_guard_inner_ink" not in d
    off = ColumnBandParams(stroke_guard_inner_ink=0.0)
    assert _dump(off, False)["stroke_guard_inner_ink"] == 0.0
    assert "stroke_guard_inner_ink" not in _dump(off, True)
    assert "guard_inner_ink" not in bar_kwargs(off)
