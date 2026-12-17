# -*- coding: utf-8 -*-
"""页级开关表（`core/page_switch.py`，CV0 2026-12-17，GUJI-792 按页定点重放）。合成步骤、纯 tmp 数据。

要守的事：没列的页指纹逐位不变、照旧新鲜；列了的页只这一步这一页过期、跑时参数叠上表里的值；
过期原因报「页级开关变了」（不是「代码或版本变了」，manager pack_purity 不当混版本）；下游只在上游 sha 真变了的页连锁。"""
from __future__ import annotations

import dataclasses
import json

import cv2
import numpy as np
import pytest
from pydantic import BaseModel

import open_guji_cv.steps  # noqa: F401  —— 注册 raw_page 等产物种类

from open_guji_cv.core import page_switch as ps
from open_guji_cv.core.book import BookSpec
from open_guji_cv.core.engine import FRESH, STALE, Engine
from open_guji_cv.core.pipeline import Pipeline
from open_guji_cv.core.spec import ProductKindSpec, StepSpec
from open_guji_cv.core.step import KINDS, STEPS, Step, register_kind, register_step
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.store import ProductStore


class _Out(BaseModel):
    page: int
    val: float


class _P(BaseModel):
    gain: float = 1.0
    retry: bool = False


if "t_ps_a" not in KINDS:
    register_kind(ProductKindSpec(id="t_ps_a", title="a", storage="numeric", unit="page", schema=_Out))
    register_kind(ProductKindSpec(id="t_ps_b", title="b", storage="numeric", unit="page", schema=_Out))

if "t_ps_a" not in STEPS:
    @register_step
    class _A(Step):
        spec = StepSpec(id="t_ps_a", title="合成 A", version="1", unit="page",
                        consumes=("raw_page",), produces=("t_ps_a",), params=_P)

        def run_page(self, ctx, page):
            p = ctx.params_for(self)
            return {"t_ps_a": _Out(page=page, val=p.gain * (2 if p.retry else 1))}

    @register_step
    class _B(Step):
        spec = StepSpec(id="t_ps_b", title="合成 B", version="1", unit="page",
                        consumes=("t_ps_a",), produces=("t_ps_b",), params=_P)

        def run_page(self, ctx, page):
            return {"t_ps_b": ctx.product("t_ps_a", page)}


@pytest.fixture
def world(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for pg in (1, 2, 3):
        cv2.imwrite(str(raw / f"{pg}.png"), np.full((20, 20), 200, np.uint8))
    book = BookSpec(id="tps", title="t", raw_dir=raw, dev_set=[1, 2, 3])
    pl = Pipeline(id="tps", title="t", steps=["t_ps_a", "t_ps_b"])
    pl.validate()
    return book, pl, ProductStore(tmp_path / "products"), ImageCache(tmp_path / "cache")


def _eng(book, pl, store, cache):
    return Engine(book, pl, store=store, cache=cache, log=lambda s: None)


def _fp(eng, sid, pg):
    return eng.fingerprint(STEPS[sid], pg)[0]


def test_load_filters_book_and_merges(tmp_path):
    f = tmp_path / "page_switches.jsonl"
    rows = [{"book": "13", "step": "row_segment", "pages": [33, "40-41"], "set": {"a": True}, "why": "x"},
            {"book": "13", "step": "row_segment", "page": 33, "set": {"b": 2}},
            {"book": "14", "step": "row_segment", "pages": [1], "set": {"a": True}}]
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    t = ps.load(str(f), "13")
    assert t == {"row_segment": {33: {"a": True, "b": 2}, 40: {"a": True}, 41: {"a": True}}}
    assert ps.load(None, "13") == {} and ps.load("", "13") == {}
    with pytest.raises(FileNotFoundError):
        ps.load(str(tmp_path / "nope.jsonl"), "13")
    f.write_text(json.dumps({"book": "13", "step": "s", "pages": [1]}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="set"):
        ps.load(str(f), "13")


def test_steps_wrapped():
    assert getattr(type(STEPS["t_ps_a"]).run_page, "_page_switch_view", False)
    assert getattr(type(STEPS["row_segment"]).run_page, "_page_switch_view", False)


def test_only_listed_page_goes_stale_and_runs_with_override(world):
    book, pl, store, cache = world
    _eng(book, pl, store, cache).run()
    base = _eng(book, pl, store, cache)
    fps = {pg: (_fp(base, "t_ps_a", pg), _fp(base, "t_ps_b", pg)) for pg in (1, 2, 3)}

    on = dataclasses.replace(book, page_switches={"t_ps_a": {2: {"retry": True}}})
    eng = _eng(on, pl, store, cache)
    # 没列的页：两步指纹逐位不变、新鲜
    for pg in (1, 3):
        assert (_fp(eng, "t_ps_a", pg), _fp(eng, "t_ps_b", pg)) == fps[pg]
        assert eng.page_status(STEPS["t_ps_a"], pg)[0] == FRESH
    # 列了的页：本步过期，原因是页级开关；下游此刻上游还没变
    st, entry = eng.page_status(STEPS["t_ps_a"], 2)
    assert st == STALE
    assert eng.stale_reason(STEPS["t_ps_a"], 2, entry).startswith("页级开关变了")
    assert _fp(eng, "t_ps_b", 2) == fps[2][1]

    eng.run()
    assert store.read("tps", "t_ps_a", "p0002", "t_ps_a").val == 2.0     # 跑时参数叠上了
    assert store.read("tps", "t_ps_a", "p0001", "t_ps_a").val == 1.0
    assert store.manifest("tps", "t_ps_a").get("p0002").page_switch == '{"retry": true}'
    assert store.manifest("tps", "t_ps_a").get("p0001").page_switch is None
    # 下游只在上游 sha 变了的那页重跑
    assert _fp(eng, "t_ps_b", 2) != fps[2][1] and _fp(eng, "t_ps_b", 1) == fps[1][1]
    after = _eng(on, pl, store, cache)
    assert all(after.page_status(STEPS[s], pg)[0] == FRESH for s in ("t_ps_a", "t_ps_b") for pg in (1, 2, 3))

    # 删掉表：那一页又过期（回到缺省），原因仍是页级开关
    back = _eng(book, pl, store, cache)
    st, entry = back.page_status(STEPS["t_ps_a"], 2)
    assert st == STALE and back.stale_reason(STEPS["t_ps_a"], 2, entry).startswith("页级开关变了")


def test_unknown_field_raises(world):
    book, pl, store, cache = world
    bad = dataclasses.replace(book, page_switches={"t_ps_a": {1: {"nope": 1}}})
    rep = _eng(bad, pl, store, cache).run()
    errs = [o.error for o in rep.outcomes if o.step == "t_ps_a" and o.page == 1]
    assert errs and "nope" in (errs[0] or "")


def test_params_for_outside_page_is_base(world):
    book, pl, store, cache = world
    on = dataclasses.replace(book, page_switches={"t_ps_a": {2: {"retry": True}}})
    eng = _eng(on, pl, store, cache)
    assert eng.ctx.params_for(STEPS["t_ps_a"]).retry is False
