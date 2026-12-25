# -*- coding: utf-8 -*-
"""按页参数进按页指纹（`core/page_params.py`，CV0 2026-12-22）。合成步骤、纯 tmp 数据。

要守的事：
- 登记的字段非空时：只有命中的页带 `pages` 键，别的页指纹与「字段为空」时逐位相同；改名单只让进出名单的页过期。
- 过渡：旧口径（整表进参数哈希）跑出的条目照算新鲜，跑批时就地改写成新口径、不重算；`migrate_fingerprints` 一次改全册；
  升版前配置已改的页报「判不了」。
- 登记表守卫：登记的字段在参数模型里存在，置空后与缺省 dump 相同（不登空值也进 dump 而会让全书指纹变的字段）。"""
from __future__ import annotations

import dataclasses

import cv2
import numpy as np
import pytest
from pydantic import BaseModel

import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step

from open_guji_cv.core import page_params as pp
from open_guji_cv.core.book import BookSpec
from open_guji_cv.core.engine import FRESH, STALE, Engine, params_hash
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
    hit_pages: list[int | str] = []
    cols_by_page: dict[int, int] = {}


if "t_pp_a" not in KINDS:
    register_kind(ProductKindSpec(id="t_pp_a", title="a", storage="numeric", unit="page", schema=_Out))

if "t_pp_a" not in STEPS:
    @register_step
    class _A(Step):
        spec = StepSpec(id="t_pp_a", title="合成 A", version="1", unit="page",
                        consumes=("raw_page",), produces=("t_pp_a",), params=_P)

        def run_page(self, ctx, page):
            from open_guji_cv.core.book import _expand_pages
            p = ctx.params_for(self)
            hit = page in set(_expand_pages(p.hit_pages)) if p.hit_pages else False
            return {"t_pp_a": _Out(page=page, val=p.gain * (2 if hit else 1) + p.cols_by_page.get(page, 0))}


@pytest.fixture
def world(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for pg in (1, 2, 3, 4):
        cv2.imwrite(str(raw / f"{pg}.png"), np.full((20, 20), 200, np.uint8))
    book = BookSpec(id="tpp", title="t", raw_dir=raw, dev_set=[1, 2, 3, 4])
    pl = Pipeline(id="tpp", title="t", steps=["t_pp_a"])
    pl.validate()
    return book, pl, ProductStore(tmp_path / "products"), ImageCache(tmp_path / "cache")


@pytest.fixture
def registered(monkeypatch):
    monkeypatch.setitem(pp.PAGE_PARAMS, "t_pp_a", {"hit_pages": "pages", "cols_by_page": "by_page"})


def _eng(book, pl, store, cache):
    return Engine(book, pl, store=store, cache=cache, log=lambda s: None)


def _with(book, **params):
    return dataclasses.replace(book, params={"t_pp_a": params})


def _fp(eng, pg):
    return eng.fingerprint(STEPS["t_pp_a"], pg)[0]


def _st(eng, pg):
    return eng.page_status(STEPS["t_pp_a"], pg)[0]


def test_page_token_shapes():
    class P(BaseModel):
        a: list[int | str] = []
        b: dict[int, list[int]] = {}
    pp.PAGE_PARAMS["_t_shape"] = {"a": "pages", "b": "by_page"}
    try:
        p = P(a=["3-5", 9], b={4: [1, 2]})
        assert pp.page_token("_t_shape", p, 4) == '{"a": true, "b": [1, 2]}'
        assert pp.page_token("_t_shape", p, 9) == '{"a": true}'
        assert pp.page_token("_t_shape", p, 6) is None
        assert pp.page_token("_t_shape", P(), 4) is None
        assert params_hash(pp.core_params("_t_shape", p)) == params_hash(P())
    finally:
        del pp.PAGE_PARAMS["_t_shape"]


def test_only_named_pages_change(world, registered):
    book, pl, store, cache = world
    base = _eng(book, pl, store, cache)
    fps0 = {pg: _fp(base, pg) for pg in (1, 2, 3, 4)}
    on = _eng(_with(book, hit_pages=[2], cols_by_page={4: 7}), pl, store, cache)
    assert _fp(on, 1) == fps0[1] and _fp(on, 3) == fps0[3]          # 没点名的页逐位不变
    assert _fp(on, 2) != fps0[2] and _fp(on, 4) != fps0[4]
    on.run()
    more = _eng(_with(book, hit_pages=[2, "3-3"], cols_by_page={4: 7}), pl, store, cache)
    assert [_st(more, pg) for pg in (1, 2, 3, 4)] == [FRESH, FRESH, STALE, FRESH]
    entry = store.manifest("tpp", "t_pp_a").get("p0003")
    assert "hit_pages" in more.stale_reason(STEPS["t_pp_a"], 3, entry)


def test_legacy_entries_stay_fresh_and_upgrade(world, registered, monkeypatch):
    book, pl, store, cache = world
    cfg = _with(book, hit_pages=[2], cols_by_page={4: 7})
    # 旧口径跑：登记表里没有这一步（＝12-22 之前），整表进参数哈希
    monkeypatch.delitem(pp.PAGE_PARAMS, "t_pp_a")
    _eng(cfg, pl, store, cache).run()
    old_fp = {pg: store.manifest("tpp", "t_pp_a").get(f"p000{pg}").fingerprint for pg in (1, 2, 3, 4)}
    ts = {pg: store.manifest("tpp", "t_pp_a").get(f"p000{pg}").ts for pg in (1, 2, 3, 4)}
    monkeypatch.setitem(pp.PAGE_PARAMS, "t_pp_a", {"hit_pages": "pages", "cols_by_page": "by_page"})

    eng = _eng(cfg, pl, store, cache)
    assert all(_st(eng, pg) == FRESH for pg in (1, 2, 3, 4))           # 旧口径相符：照算新鲜
    assert all(eng.fp_match(STEPS["t_pp_a"], pg, store.manifest("tpp", "t_pp_a").get(f"p000{pg}"),
                            _fp(eng, pg)) == "legacy" for pg in (1, 2, 3, 4))
    rep = eng.run()
    assert all(o.status == "skipped" for o in rep.outcomes)            # 不重算
    for pg in (1, 2, 3, 4):
        e = store.manifest("tpp", "t_pp_a").get(f"p000{pg}")
        assert e.fingerprint == _fp(eng, pg) != old_fp[pg] and e.ts == ts[pg]
    # 改写之后再改名单：只有进出名单的页过期
    more = _eng(_with(book, hit_pages=[2, 3], cols_by_page={4: 7}), pl, store, cache)
    assert [_st(more, pg) for pg in (1, 2, 3, 4)] == [FRESH, FRESH, STALE, FRESH]


def test_migrate_reports_unknown_when_config_changed_first(world, registered, monkeypatch):
    book, pl, store, cache = world
    monkeypatch.delitem(pp.PAGE_PARAMS, "t_pp_a")
    _eng(_with(book, hit_pages=[2]), pl, store, cache).run()
    monkeypatch.setitem(pp.PAGE_PARAMS, "t_pp_a", {"hit_pages": "pages", "cols_by_page": "by_page"})
    # 升版前先改了名单：旧口径对不上，cv 判不了
    eng = _eng(_with(book, hit_pages=[2, 3]), pl, store, cache)
    res = eng.migrate_fingerprints(write=False)["t_pp_a"]
    assert res["upgraded"] == 0 and res["unknown"] == [1, 2, 3, 4]
    # 配置没改的册：全部可改写
    eng2 = _eng(_with(book, hit_pages=[2]), pl, store, cache)
    res2 = eng2.migrate_fingerprints()["t_pp_a"]
    assert res2["upgraded"] == 4 and not res2["unknown"]
    assert eng2.migrate_fingerprints()["t_pp_a"]["new"] == 4


def test_registry_fields_exist_and_empty_matches_default():
    """登记的字段都在参数模型里；置空（缺省值）后 dump 与缺省 dump 相同——空值不进 dump 的字段，置空后不出键；
    空值进 dump 的字段，置空后出同样的空值。否则没写这些字段的册指纹也会变。"""
    for sid, fields in pp.PAGE_PARAMS.items():
        if sid.startswith("t_") or sid.startswith("_t"):
            continue
        model = STEPS[sid].spec.params
        assert model is not None, sid
        for f in fields:
            assert f in model.model_fields, (sid, f)
        base = model()
        assert params_hash(pp.core_params(sid, base)) == params_hash(base), sid


def test_old_code_products_only_named_page_param_stale(world, registered, monkeypatch):
    """旧版 cv 跑的产物（代码对不上、按 code_ok 看新鲜）：fp-migrate 补记本页值后改名单，
    只有进出名单的页报「本页页级参数变了」，别的页仍只是「代码或版本变了」。"""
    import open_guji_cv.core.engine as E
    book, pl, store, cache = world
    monkeypatch.delitem(pp.PAGE_PARAMS, "t_pp_a")
    _eng(_with(book, hit_pages=[2]), pl, store, cache).run()
    real = E.code_hash
    monkeypatch.setattr(E, "code_hash", lambda step, **kw: "newcode" if step.spec.id == "t_pp_a" else real(step, **kw))
    monkeypatch.setitem(pp.PAGE_PARAMS, "t_pp_a", {"hit_pages": "pages", "cols_by_page": "by_page"})
    eng = _eng(_with(book, hit_pages=[2]), pl, store, cache)
    res = eng.migrate_fingerprints()["t_pp_a"]
    assert res.get("baseline") == 4 and res["upgraded"] == 0
    more = _eng(_with(book, hit_pages=[2, 3]), pl, store, cache)
    man = store.manifest("tpp", "t_pp_a")
    reasons = {pg: more.stale_reason(STEPS["t_pp_a"], pg, man.get(f"p000{pg}")) for pg in (1, 2, 3, 4)}
    assert reasons[1] == reasons[2] == reasons[4] == "代码或版本变了", reasons
    assert reasons[3].startswith("本页页级参数变了"), reasons


def test_special_kind_pages_are_per_page_tokens():
    """juanti_pages／guanxian_pages 点名：只让被点名的页的指纹变（要重算），别的页逐位不变；没点名时和没有这两个字段的旧指纹相同。"""
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams as P
    base = P()
    on = P(guanxian_pages=[1], juanti_pages=["164-165"])
    assert params_hash(pp.core_params("border_detect_gate", on)) == params_hash(pp.core_params("border_detect_gate", base))
    assert pp.page_token("border_detect_gate", on, 1) is not None
    assert pp.page_token("border_detect_gate", on, 164) is not None
    assert pp.page_token("border_detect_gate", on, 2) is None
    assert pp.page_token("border_detect_gate", base, 1) is None


def test_guanxian_pages_stale_only_on_named_pages():
    """官衔页专用代码（列窗、列内切分、待审旗）改了官衔页产物而指纹登记成「非官衔页逐字节同」：
    官衔页名单内的页在 column_geometry／row_segment／row_segment_gate 三步带按页键 `guanxian`（旧条目判过期），
    名单外的页、其它步不写键＝指纹逐位不变；新旧口径都带（旧口径相符不能把官衔页的旧条目当新鲜）。"""
    from open_guji_cv.core.engine import _page_tokens
    book = BookSpec(id="x", title="x", raw_dir="raw", params={"border_detect_gate": {"guanxian_pages": [1, "5-6"]}})
    plain = BookSpec(id="x", title="x", raw_dir="raw")
    for sid in ("column_geometry", "row_segment", "row_segment_gate"):
        st = STEPS[sid]
        for legacy in (False, True):
            assert _page_tokens(st, book, 1, None, legacy=legacy).get("guanxian") == "v1"
            assert _page_tokens(st, book, 6, None, legacy=legacy).get("guanxian") == "v1"
            assert "guanxian" not in _page_tokens(st, book, 2, None, legacy=legacy)
            assert _page_tokens(st, plain, 1, None, legacy=legacy) == {}
    for sid in ("border_detect", "cell_shrink", "cut_gate"):
        assert "guanxian" not in _page_tokens(STEPS[sid], book, 1, None)
