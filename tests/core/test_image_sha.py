# -*- coding: utf-8 -*-
"""只改图、数值不变的上游改动要让读图的下游过期（`core/image_sha.py`，2026-12-23）；旧条目没记图摘要按未知、不过期。"""
from __future__ import annotations

import dataclasses

import cv2
import numpy as np
import pytest
from pydantic import BaseModel

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core.book import BookSpec
from open_guji_cv.core.engine import FRESH, STALE, Engine
from open_guji_cv.core.pipeline import Pipeline
from open_guji_cv.core.spec import ProductKindSpec, StepSpec, page_key
from open_guji_cv.core.step import KINDS, STEPS, RunContext, Step, register_kind, register_step
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.store import ProductStore


class _N(BaseModel):
    page: int
    v: float


class _Q(BaseModel):
    pass


class _P(BaseModel):
    fill: int = 0


if "t_is_a" not in KINDS:
    register_kind(ProductKindSpec(id="t_is_a", title="A", storage="numeric", unit="page", schema=_N))
    register_kind(ProductKindSpec(id="t_is_img", title="img", storage="image_cache", unit="page"))
    register_kind(ProductKindSpec(id="t_is_b", title="B", storage="numeric", unit="page", schema=_N))

if "t_is_step_a" not in STEPS:
    @register_step
    class _A(Step):
        # 改参数只改图，数值产物不变（像 column_band.side_cut_keep_blobs）
        spec = StepSpec(id="t_is_step_a", title="A", version="1", unit="page",
                        consumes=("raw_page",), produces=("t_is_a", "t_is_img"), params=_P)

        def run_page(self, ctx, page):
            img = ctx.raw_page(page).copy()
            img[:5] = ctx.params_for(self).fill
            ctx.cache.put(ctx.book.id, "t_is_img", page_key(page), img)
            return {"t_is_a": _N(page=page, v=1.0)}

    @register_step
    class _B(Step):
        spec = StepSpec(id="t_is_step_b", title="B", version="1", unit="page",
                        consumes=("t_is_a", "t_is_img"), produces=("t_is_b",), params=_Q)

        def run_page(self, ctx, page):
            return {"t_is_b": _N(page=page, v=float(ctx.image("t_is_img", page_key(page)).mean()))}


@pytest.fixture
def world(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    cv2.imwrite(str(raw / "1.png"), np.full((40, 30), 200, np.uint8))
    book = BookSpec(id="tis", title="t", raw_dir=raw, dev_set=[1])
    pl = Pipeline(id="tis", title="t", steps=["t_is_step_a", "t_is_step_b"])
    pl.validate()
    return book, pl, ProductStore(tmp_path / "products"), ImageCache(tmp_path / "cache")


def _engine(world, fill=0):
    book, pl, store, cache = world
    return Engine(book, pl, store=store, cache=cache, params={"t_is_step_a": {"fill": fill}}, log=lambda s: None)


def _b(world):
    return world[2].read("tis", "t_is_step_b", "p0001", "t_is_b").v


def test_image_only_change_reruns_consumer(world):
    _engine(world).run(pages=[1])
    before = _b(world)
    e = _engine(world, fill=100)
    e.run(pages=[1], steps=["t_is_step_a"])
    step_b = STEPS["t_is_step_b"]
    assert e.page_status(step_b, 1)[0] == STALE
    assert e.stale_reason(step_b, 1, e.page_status(step_b, 1)[1]) == "上游图变了：t_is_img"
    e.run(pages=[1])
    assert _b(world) != before
    assert e.page_status(step_b, 1)[0] == FRESH


def test_same_image_rerun_stays_fresh(world):
    e = _engine(world)
    e.run(pages=[1])
    e.run(pages=[1], steps=["t_is_step_a"], force=True)
    assert e.page_status(STEPS["t_is_step_b"], 1)[0] == FRESH


def _drop(e, sid, field):
    m = e.store.manifest("tis", sid)
    m.put(dataclasses.replace(m.get("p0001"), **{field: None}))


def test_producer_without_digest_is_unknown_not_stale(world):
    e = _engine(world)
    e.run(pages=[1])
    _drop(e, "t_is_step_a", "images")
    assert e.page_status(STEPS["t_is_step_b"], 1)[0] == FRESH


def test_consumer_without_digest_reruns_once_producer_rewrites_images(world):
    """旧底的下游没记摘要、上游重写过图（记了摘要）→ 重算，不整页跳过。"""
    e = _engine(world)
    e.run(pages=[1])
    before = _b(world)
    _drop(e, "t_is_step_b", "upstream_images")
    e = _engine(world, fill=100)
    e.run(pages=[1], steps=["t_is_step_a"])
    assert e.page_status(STEPS["t_is_step_b"], 1)[0] == STALE
    e.run(pages=[1])
    assert _b(world) != before
    assert e.page_status(STEPS["t_is_step_b"], 1)[0] == FRESH


def test_cache_stamp_carries_image_digest(world):
    e = _engine(world)
    e.run(pages=[1])
    ent = e.store.manifest("tis", "t_is_step_a").get("p0001")
    ctx = RunContext(world[0], world[2], world[3], pipeline=world[1], log=lambda s: None)
    assert ctx.cache_stamp("t_is_img", "p0001") == f"{ent.sha256}+{ent.images['t_is_img']}"
