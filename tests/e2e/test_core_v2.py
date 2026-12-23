# -*- coding: utf-8 -*-
"""四个抽象 P0：Step / Product / 指纹 / stale / 缓存 / DAG。

合成两步（t_step_a → t_step_b）在 tmp 目录里跑，不碰 output/。
末尾一条集成测试跑真实 keben_body_v2 的第 24 页，缺原图就跳过。
"""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from pydantic import BaseModel

import open_guji_cv.steps  # noqa: F401  —— 注册 raw_page 等产物种类与 v2 五步
from open_guji_cv.core.book import BookSpec
from open_guji_cv.core.engine import BLOCKED, FAILED, FRESH, MISSING, STALE, Engine
from open_guji_cv.core.pipeline import Pipeline
from open_guji_cv.core.spec import (GateSpec, ProductKindSpec, StepSpec, cell_key, column_key,
                                    page_key, parse_key)
from open_guji_cv.core.step import (KINDS, STEPS, RunContext, Step, attach_gate, register_kind,
                                    register_step)
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.store import ProductStore

REPO = Path(__file__).resolve().parents[2]


def _ws_raw():
    """原图根：优先 GUJI_WORKSPACE（数据已迁 siku-zongmu-workspace），
    没设则退回仓根——引擎自带的小样本仍在仓内。"""
    from open_guji_cv.core.workspace import raw_root
    return raw_root()


# ── 合成种类与步骤 ───────────────────────────────────────────────────
class NumA(BaseModel):
    page: int
    mean: float


class NumB(BaseModel):
    page: int
    doubled: float
    img_shape: tuple[int, int]


if "t_a" not in KINDS:
    register_kind(ProductKindSpec(id="t_a", title="A", storage="numeric", unit="page", schema=NumA))
    register_kind(ProductKindSpec(id="t_b", title="B", storage="numeric", unit="page", schema=NumB))
    register_kind(ProductKindSpec(id="t_img", title="img", storage="image_cache", unit="page"))


class ParamsA(BaseModel):
    gain: float = 1.0
    fail_page: int | None = None


class ParamsB(BaseModel):
    pass


if "t_step_a" not in STEPS:
    @register_step
    class StepA(Step):
        spec = StepSpec(id="t_step_a", title="合成 A", version="1", unit="page",
                        consumes=("raw_page",), produces=("t_a", "t_img"), params=ParamsA)

        def run_page(self, ctx, page):
            p = ctx.params_for(self)
            if p.fail_page == page:
                raise RuntimeError("故意失败")
            img = ctx.raw_page(page)
            ctx.cache.put(ctx.book.id, "t_img", page_key(page), 255 - img)
            return {"t_a": NumA(page=page, mean=float(img.mean()) * p.gain)}

        def render(self, ctx, kind_id, key):
            return 255 - ctx.raw_page(parse_key(key)[0])

    @register_step
    class StepB(Step):
        spec = StepSpec(id="t_step_b", title="合成 B", version="1", unit="page",
                        consumes=("t_a", "t_img"), produces=("t_b",), params=ParamsB)

        def run_page(self, ctx, page):
            a = ctx.product("t_a", page)
            img = ctx.image("t_img", page_key(page))
            return {"t_b": NumB(page=page, doubled=a.mean * 2, img_shape=img.shape[:2])}


@pytest.fixture
def world(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    rng = np.random.default_rng(0)
    for pg in (1, 2, 3):
        cv2.imwrite(str(raw / f"{pg}.png"), rng.integers(0, 255, (40, 30), dtype=np.uint8))
    book = BookSpec(id="tb", title="t", raw_dir=raw, dev_set=[1, 2])
    pl = Pipeline(id="t", title="t", steps=["t_step_a", "t_step_b"])
    pl.validate()
    store = ProductStore(tmp_path / "products")
    cache = ImageCache(tmp_path / "cache")
    return book, pl, store, cache, raw


def make_engine(world, params=None):
    book, pl, store, cache, _ = world
    return Engine(book, pl, store=store, cache=cache, params=params, log=lambda s: None)


# ── 键 ───────────────────────────────────────────────────────────────
def test_keys_roundtrip():
    assert page_key(42) == "p0042"
    assert parse_key(column_key(42, 3)) == (42, 3, None)
    assert parse_key(cell_key(42, 3, -1)) == (42, 3, -1)
    with pytest.raises(ValueError):
        parse_key("x")


# ── DAG ──────────────────────────────────────────────────────────────
def test_pipeline_dag(world):
    _, pl, _, _, _ = world
    assert pl.upstream("t_step_b") == ["t_step_a"]
    assert pl.downstream("t_step_a") == ["t_step_b"]
    assert {(a, b) for a, b, _ in pl.edges()} == {("t_step_a", "t_step_b")}
    assert pl.slice("t_step_b") == ["t_step_b"]
    bad = Pipeline(id="bad", title="", steps=["t_step_b"])
    with pytest.raises(ValueError):
        bad.validate()


# ── 挂在别的步上的闸不能单独 `step <gate_id>`（库路径 P0 §二·②）─────────
if "t_gate_host" not in STEPS:
    register_kind(ProductKindSpec(id="t_gate_host_out", title="host 产出",
                                  storage="numeric", unit="page", schema=NumA))
    register_kind(ProductKindSpec(id="t_gate_child_out", title="闸产出",
                                  storage="numeric", unit="page", schema=NumA))

    @register_step
    class GateHostStep(Step):
        spec = StepSpec(id="t_gate_host", title="闸的宿主", version="1", unit="page",
                        consumes=(), produces=("t_gate_host_out",), params=ParamsB)

        def run_page(self, ctx, page):
            return {"t_gate_host_out": NumA(page=page, mean=0.0)}

    @register_step
    class GateChildStep(Step):
        spec = StepSpec(id="t_gate_child", title="挂出去的闸", version="1", unit="page",
                        consumes=(), produces=("t_gate_child_out",), params=ParamsB)

        def run_page(self, ctx, page):
            return {"t_gate_child_out": NumA(page=page, mean=0.0)}

    attach_gate("t_gate_host", GateSpec(id="t_gate_child", unit="page", on_fail="block"))


def test_slice_rejects_gate_id_with_clear_message():
    """`step <闸的 id>` 曾直接 `ValueError: '<id>' is not in list`（2026-09-09 回归，
    `column_gate` 就是这么炸的）——闸不出现在 `pipeline.steps` 里，`self.steps.index`
    自然找不到它。修复后要么能跑（本测试不要求），要么把报错换成指名宿主步骤的提示。
    """
    pl = Pipeline(id="tg", title="", steps=["t_gate_host"])
    pl.validate()
    assert pl.slice("t_gate_host") == ["t_gate_host"]
    with pytest.raises(ValueError, match="t_gate_host"):
        pl.slice("t_gate_child")


def test_slice_unknown_step_still_raises_a_named_error():
    pl = Pipeline(id="tg2", title="", steps=["t_gate_host"])
    with pytest.raises(ValueError, match="没有步骤"):
        pl.slice("not_a_real_step")


# ── 产物仓 ───────────────────────────────────────────────────────────
def test_store_roundtrip_is_deterministic(tmp_path):
    st = ProductStore(tmp_path)
    _, sha1 = st.write("b", "s", "p0001", {"t_a": NumA(page=1, mean=1.5)})
    _, sha2 = st.write("b", "s", "p0001", {"t_a": NumA(page=1, mean=1.5)})
    assert sha1 == sha2
    assert st.read("b", "s", "p0001", "t_a") == NumA(page=1, mean=1.5)
    assert st.read("b", "s", "p0001", "t_b") is None
    assert st.keys("b", "s") == ["p0001"]


# ── 引擎：跑 / 跳过 / 过期 / 失败 ────────────────────────────────────
def test_engine_run_skip_and_stale(world):
    book, pl, store, cache, raw = world
    eng = make_engine(world)
    rep = eng.run()
    assert rep.counts() == {"t_step_a": {"ok": 2, "skipped": 0, "failed": 0},
                            "t_step_b": {"ok": 2, "skipped": 0, "failed": 0}}
    b = store.read("tb", "t_step_b", "p0001", "t_b")
    assert b.img_shape == (40, 30)

    # 再跑一遍：全部新鲜 → 跳过
    rep = eng.run()
    assert all(o.status == "skipped" for o in rep.outcomes)
    st = eng.status()
    assert st["steps"]["t_step_a"]["counts"][FRESH] == 2
    assert st["steps"]["t_step_b"]["counts"][FRESH] == 2
    assert 3 not in st["steps"]["t_step_a"]["pages"]          # dev_set 只有 1、2
    assert eng.status(pages=[3])["steps"]["t_step_a"]["pages"][3]["status"] == MISSING

    # 改 A 的参数 → A、B 都过期；只重跑 A 后 B 仍过期（上游 sha 变了）
    eng2 = make_engine(world, params={"t_step_a": {"gain": 2.0}})
    st = eng2.status()
    assert st["steps"]["t_step_a"]["counts"][STALE] == 2
    assert st["steps"]["t_step_b"]["counts"][STALE] == 2
    eng2.run(steps=["t_step_a"])
    st = eng2.status()
    assert st["steps"]["t_step_a"]["counts"][FRESH] == 2
    assert st["steps"]["t_step_b"]["counts"][STALE] == 2
    eng2.run(steps=["t_step_b"])
    assert eng2.status()["steps"]["t_step_b"]["counts"][FRESH] == 2
    assert store.read("tb", "t_step_b", "p0001", "t_b").doubled == pytest.approx(
        store.read("tb", "t_step_a", "p0001", "t_a").mean * 2)

    # 改原图第 1 页 → 只有第 1 页过期
    time.sleep(0.01)
    img = cv2.imread(str(raw / "1.png"), 0)
    cv2.imwrite(str(raw / "1.png"), 255 - img)
    st = eng2.status()
    assert st["steps"]["t_step_a"]["pages"][1]["status"] == STALE
    assert st["steps"]["t_step_a"]["pages"][2]["status"] == FRESH
    assert st["steps"]["t_step_b"]["pages"][1]["status"] == STALE


def test_engine_records_failure_and_blocks_downstream(world):
    eng = make_engine(world, params={"t_step_a": {"fail_page": 2}})
    rep = eng.run()
    assert rep.counts()["t_step_a"] == {"ok": 1, "skipped": 0, "failed": 1}
    st = eng.status()
    assert st["steps"]["t_step_a"]["pages"][2]["status"] == FAILED
    assert "故意失败" in st["steps"]["t_step_a"]["pages"][2]["error"]
    assert st["steps"]["t_step_b"]["pages"][2]["status"] == BLOCKED
    assert st["steps"]["t_step_b"]["pages"][1]["status"] == FRESH
    # 上游失败的页在 manifest 里留了记录
    m = eng.store.manifest("tb", "t_step_a").get("p0002")
    assert m.status == "failed"


def test_failed_rerun_does_not_feed_stale_upstream_product(world):
    """先跑成、再跑同一页失败：盘上留着上一轮的旧产物，下游不能拿它接着跑（GUJI-748 vol23 p10）。"""
    make_engine(world).run()
    eng = make_engine(world, params={"t_step_a": {"fail_page": 2, "gain": 2.0}})
    eng.run(steps=["t_step_a"])
    assert eng.store.exists("tb", "t_step_a", "p0002")          # 旧产物还在盘上
    st = eng.status()
    assert st["steps"]["t_step_a"]["pages"][2]["status"] == FAILED
    assert st["steps"]["t_step_b"]["pages"][2]["status"] == BLOCKED
    rep = eng.run(steps=["t_step_b"])
    assert not [o for o in rep.outcomes if o.page == 2 and o.status == "ok"]


def test_force_reruns_fresh_pages(world):
    eng = make_engine(world)
    eng.run()
    rep = eng.run(force=True)
    assert all(o.status == "ok" for o in rep.outcomes)


def test_rerun_invalidates_stale_image_cache_for_that_page(world):
    """步骤重跑前必须清掉**这一页、这一步产出的图像种类**的旧缓存（2026-09-17）。

    `ImageCache.materialize` 是「有就返回」：产物 JSON 重写了，缓存里的图还是上一版
    切的。实锤 bxgb p4 c14 s1「巨」——cell_shrink 产物 bbox 已含上横，控制台 /api/cache
    给出的图块却是旧的 59×61，用户对着旧图裁了一批「顶横被切」。`run_page` 里的
    `cache.put` 只覆盖它这次产出的键，被合并/删除的格位、惰性 render 的键都覆盖不到。
    """
    book, pl, store, cache, _ = world
    eng = make_engine(world)
    eng.run()
    # 埋一个「上一版切出来、这一版不再产出」的陈旧键（同页前缀），以及把别页的图记下来
    stale = cache.path("tb", "t_img", "p0001c99")
    stale.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(stale), np.zeros((5, 5), np.uint8))
    other = cache.path("tb", "t_img", "p0002")
    other_mtime = other.stat().st_mtime_ns
    rep = eng.run(pages=[1], force=True)
    assert all(o.status == "ok" for o in rep.outcomes)
    assert not stale.exists(), "重跑 p1 后，p1 前缀下的陈旧缓存必须被清掉"
    assert cache.path("tb", "t_img", "p0001").exists(), "重跑后该页的图要重新产出"
    assert other.exists() and other.stat().st_mtime_ns == other_mtime, "别的页的缓存不能被误清"


# ── 图像缓存 ─────────────────────────────────────────────────────────
def test_cache_materialize_regenerates(world):
    book, pl, store, cache, _ = world
    eng = make_engine(world)
    eng.run()
    p = cache.path("tb", "t_img", "p0001")
    assert p.exists()
    p.unlink()
    ctx = RunContext(book, store, cache, log=lambda s: None)
    img = ctx.image("t_img", "p0001")
    assert img.shape == (40, 30) and p.exists()
    n_bytes, n_files = cache.usage()
    assert n_files == 2 and n_bytes > 0
    freed = cache.prune(limit_bytes=0)
    assert freed == n_bytes and cache.usage()[1] == 0


def test_engine_rejects_image_kind_returned_as_numeric(world):
    book, pl, store, cache, _ = world

    class Bad(Step):
        spec = StepSpec(id="t_bad", title="", version="1", unit="page",
                        consumes=("raw_page",), produces=("t_img",), params=ParamsB)

        def run_page(self, ctx, page):
            return {"t_img": NumA(page=page, mean=0)}

    STEPS["t_bad"] = Bad()
    try:
        eng = Engine(book, Pipeline(id="x", title="", steps=["t_bad"]), store=store, cache=cache,
                     log=lambda s: None)
        rep = eng.run(pages=[1])
        assert rep.outcomes[0].status == "failed" and "图像类" in rep.outcomes[0].error
    finally:
        STEPS.pop("t_bad", None)


# ── 真实链路（`tests/fixtures` 那张冻结真页，从 Step1 跑到 C1）────────────
#
# 2026-09-20 改：原先钉 `vol01/24` + 工作区字形库，两个前提各挂一道 skipif，
# 云端两样都没有、本机也要先 `glyph-db rebuild`——于是这条**唯一的全链验收**
# 常年不执行。现在用 fixture 册 `keben`（八列二十一字）与它配的冻结真页：
# 整条 `keben_body_v2`（Step1→C1 十二步）在这页上跑得通，5 秒出头。
#
# 断言只钉**结构性**的东西（版式列数、格数、bbox 在页内、二次跑全跳过、
# 字块删了能现算回来），不钉识别准确率——那是评测的事，钉在这里会变成
# 「算法不许改进」。


_ENV_INSTALL = ('装法：① pip install -e ".[dev,torch,shadow]"（只跑 CPU 可先装 CPU 版 torch：'
                'pip install torch --index-url https://download.pytorch.org/whl/cpu）；'
                '② 设 GUJI_DATA_TOKEN 或 GUJI_DATA_TOKEN_READ；③ guji model fetch；④ guji cache pull-rare-index')


def _need_full_chain_env():
    """全链要 torch、r5 权重、全字表向量包（按需 3c 缺省开，缺一整步失败）。
    缺了跳过并写明装法；`GUJI_TEST_STRICT_ENV=1`（发版跑全套）则报失败，不许悄悄跳过。"""
    import os

    from open_guji_cv.preflight import _glyph_candidate_missing

    try:
        import torch  # noqa: F401
    except ImportError:
        why = "没装 torch"
    else:
        try:
            why = _glyph_candidate_missing()
        except (Exception, SystemExit) as e:  # noqa: BLE001 —— 取包失败（没令牌、网络不通）
            why = f"取全字表向量包失败：{e}"
    if not why:
        return
    msg = f"环境缺件，全链没跑：{why}。{_ENV_INSTALL}"
    if os.environ.get("GUJI_TEST_STRICT_ENV") == "1":
        pytest.fail(msg, pytrace=False)
    pytest.skip(msg)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_keben_body_v2_on_the_frozen_fixture_page(tmp_path, monkeypatch, ws, cnn_test_ckpt):
    from open_guji_cv.clustering import cnn_candidates as cc
    from open_guji_cv.clustering import rare_panel
    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.pipeline import load_pipeline

    from open_guji_cv.steps.align_ref import AlignRefParams
    from open_guji_cv.steps.context_decide import ContextDecideParams

    _need_full_chain_env()
    monkeypatch.setenv("GUJI_PRODUCTS_DIR", str(tmp_path / "products"))
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    pl = load_pipeline("keben_body_v2")
    book = load_book("keben")
    store, cache = ProductStore(tmp_path / "products"), ImageCache(tmp_path / "cache")
    # 影子闸（2026-10-24 起缺省开）要真字形库与 sklearn，fixture 册没摆
    eng = Engine(book, pl, store=store, cache=cache, log=lambda s: None,
                 params={"seed_admit": {"shadow_veto": False}})

    # ⚠️ 语料两处都必须显式指到 fixture 里那份，否则这一跑会去读**仓里的生产语料**：
    #   - `AlignRefParams.corpus` 缺省 = `corpus/zongmu_wenyuange_wikisource.txt`；
    #   - `ContextDecideParams.general_corpus_dir` 缺省 = `"corpus/external"`，
    #     **相对 cwd** 解析（不走 core.workspace），里面是两份 15 MB 泛古籍语料。
    # 后者尤其要命：它会在 `corpus/external/` 下**写一份 22 MB 的 LM 缓存**
    # （`.general_lm_cache.json`）——测试往仓库里写东西，且下一次跑要花几分钟
    # 去加载它。2026-09-20 实测：这条用例因此从 5 秒变成跑不完。
    corpus = ws / "corpus" / "reference.txt"
    eng.ctx.params["align_ref"] = AlignRefParams(corpus=str(corpus))
    eng.ctx.params["context_decide"] = ContextDecideParams(
        corpus=str(corpus), general_corpus_dir=str(tmp_path / "no_general_corpus"))

    # ⚠️ Step5-b（`rare_candidates`）也在这条链上：装了 torch 时它拿真实 `DEFAULT_CKPT`
    # 对 fixture 册的基集（unicode-cjk-a，约 2.9 万字）**冷建整张 embedding 索引**——
    # 单核 15~25 分钟，而且落进真实 `models/glyph_cnn_r5/emb_*.npz`（overview#236 值守报的
    # 「测试往 models/ 写文件」就是这条，#246 查出；`_no_new_files_in_models` 守卫会红）。
    # 改用 tmp 拷贝的 checkpoint，字表收成语料自己的字：这里只钉结构，不钉候选。
    cnn = cc.CnnCandidates(cnn_test_ckpt)
    monkeypatch.setattr(cc, "shared", lambda *a, **k: cnn)
    small = tuple(sorted({ch for ch in corpus.read_text(encoding="utf-8") if not ch.isspace()}))
    real_charsets = rare_panel.book_charsets
    monkeypatch.setattr(rare_panel, "book_charsets",
                        lambda book, corpus_: (small, (), real_charsets(book, corpus_)[2]))

    rep = eng.run(pages=[1])
    assert not rep.to_dict()["failed"], rep.to_dict()["failed"]

    borders = store.read(book.id, "border_detect", "p0001", "borders")
    assert len(borders.verticals) == book.expected_cols + 1
    gate = store.read(book.id, "cut_gate", "p0001", "gate_manifest")
    assert gate.admitted and gate.period and gate.ref_w
    cells = store.read(book.id, "row_segment", "p0001", "cells")
    assert sum(1 for c in cells.columns if c.ok) == book.expected_cols
    # 钉 `n_body_slots` 而不是 `len(cells)`：格表里除了版式的二十一个正文格，
    # 还可能有抬头格（slot ≤ 0）这类额外条目，长度本来就允许多出来。
    assert all(c.n_body_slots == book.chars_per_line for c in cells.columns if c.ok), \
        [(c.col, c.n_body_slots, len(c.cells)) for c in cells.columns if c.ok]
    chars = store.read(book.id, "cell_shrink", "p0001", "char_index")
    n = sum(c.n_instances for c in chars.columns)
    assert n > 100, f"整页只切出 {n} 个字实例"
    W, H = borders.width, borders.height
    for col in chars.columns:
        for ch in col.chars:
            x0, y0, x1, y1 = ch.bbox_page
            assert 0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H
            assert ch.patch_key is None or cache.path(book.id, "char_patch",
                                                      ch.patch_key).exists()
    # 第二遍：切分链（Step1→Step4）必须全跳过——它的输入只有原图与参数，
    # 没有任何活的外部状态，重跑就是白跑。
    #
    # ⚠️ **不能断言「十二步全跳过」**：Step5 起吃的是活的外部状态（字形库、
    # 整理本语料）。这一跑里 `seed_admit` 会建起字形库，于是下一次
    # `glyph_match` 的库指纹变了、立刻转 stale——那正是 stale 传播在正常
    # 工作（同 `test_glyph_match_step` 那条的 docstring）。原先这里写的是
    # `all(skipped)`，只在"库恰好一次都没变"时成立。
    rep = eng.run(pages=[1])
    seg = {"border_detect", "border_detect_gate", "column_warp", "column_band", "column_end", "column_geometry",
           "row_segment", "cell_shrink", "cut_gate"}
    again = {o.step: o.status for o in rep.outcomes}
    assert all(again[s] == "skipped" for s in seg), \
        {s: again[s] for s in seg if again[s] != "skipped"}
    key = next(ch.patch_key for col in chars.columns for ch in col.chars if ch.patch_key)
    cache.path(book.id, "char_patch", key).unlink()
    ctx = RunContext(book, store, cache, log=lambda s: None)
    assert ctx.image("char_patch", key).size > 0
