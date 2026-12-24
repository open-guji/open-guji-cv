# -*- coding: utf-8 -*-
"""自动挂在 Step 后的闸，上游缺失时不整批记 failed（只跳过并点名缺什么）；用户点名跑的闸仍照旧记 failed。"""
from __future__ import annotations

from pydantic import BaseModel

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core.book import BookSpec
from open_guji_cv.core.engine import Engine
from open_guji_cv.core.pipeline import Pipeline
from open_guji_cv.core.spec import GateSpec, ProductKindSpec, StepSpec
from open_guji_cv.core.step import KINDS, STEPS, Step, attach_gate, register_kind, register_step
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.store import ProductStore


class _N(BaseModel):
    page: int


class _P(BaseModel):
    pass


if "t_sg_host_out" not in KINDS:
    for k in ("t_sg_host_out", "t_sg_gate_out", "t_sg_absent"):
        register_kind(ProductKindSpec(id=k, title=k, storage="numeric", unit="page", schema=_N))

if "t_sg_host" not in STEPS:
    @register_step
    class _Host(Step):
        spec = StepSpec(id="t_sg_host", title="宿主", version="1", unit="page", consumes=(),
                        produces=("t_sg_host_out",), params=_P)

        def run_page(self, ctx, page):
            return {"t_sg_host_out": _N(page=page)}

    @register_step
    class _Other(Step):
        spec = StepSpec(id="t_sg_other", title="另一步（产出闸要吃的东西，测试里不跑）", version="1", unit="page", consumes=(),
                        produces=("t_sg_absent",), params=_P)

        def run_page(self, ctx, page):
            return {"t_sg_absent": _N(page=page)}

    @register_step
    class _Gate(Step):
        spec = StepSpec(id="t_sg_gate", title="闸", version="1", unit="page", consumes=("t_sg_absent",),
                        produces=("t_sg_gate_out",), params=_P)

        def run_page(self, ctx, page):
            return {"t_sg_gate_out": _N(page=page)}

    attach_gate("t_sg_host", GateSpec(id="t_sg_gate", unit="page", on_fail="block"))


def _eng(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    book = BookSpec(id="tsg", title="t", raw_dir=raw, dev_set=[1, 2])
    pl = Pipeline(id="tsg", title="t", steps=["t_sg_other", "t_sg_host"])
    return Engine(book, pl, store=ProductStore(tmp_path / "p"), cache=ImageCache(tmp_path / "c"), log=lambda s: None)


def test_auto_gate_missing_upstream_is_skipped_not_failed(tmp_path):
    eng = _eng(tmp_path)
    rep = eng.run(steps=["t_sg_host"])
    gate = [o for o in rep.outcomes if o.step == "t_sg_gate"]
    assert [o.status for o in gate] == ["skipped", "skipped"]
    assert "上游缺失" in gate[0].error and "t_sg_absent" in gate[0].error
    assert eng.store.manifest("tsg", "t_sg_gate").get("p0001") is None   # 不写 failed 清单


def test_named_gate_missing_upstream_still_failed(tmp_path):
    eng = _eng(tmp_path)
    rep = eng.run(steps=["t_sg_host", "t_sg_gate"])
    assert [o.status for o in rep.outcomes if o.step == "t_sg_gate"] == ["failed", "failed"]
