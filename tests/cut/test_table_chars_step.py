"""table_chars Step 与 RunContext 统一读口：缺省管线逐位不变；加了 table_chars 的管线并进表格列。"""
from __future__ import annotations

import numpy as np

import open_guji_cv.steps  # noqa: F401  —— 注册步骤
from open_guji_cv.core.spec import cell_key
from open_guji_cv.core.table_cols import TABLE_COL_BASE
from tests.helpers import make_book, make_ctx, page_chars, write_product


def test_default_pipeline_untouched(tmp_path):
    book = make_book("tb")
    ctx = make_ctx(tmp_path, book, raw={1: np.full((200, 300), 255, np.uint8)})
    assert not ctx.pipeline.provides("table_char_index")
    chars = page_chars(recs=[{"slot": 1, "bbox_page": (30.0, 60.0, 70.0, 100.0), "patch_key": "p0001c01s1"}], col=1)
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    assert ctx.product("char_index", 1) == chars


def test_table_keys_and_step_registered():
    from open_guji_cv.core.step import STEPS, _is_table_key
    assert "table_chars" in STEPS and STEPS["table_chars"].spec.produces == ("table_char_index", "table_layout", "table_char_patch")
    assert _is_table_key(cell_key(3, TABLE_COL_BASE + 101, 2)) and not _is_table_key(cell_key(3, 9, 2))


def _ctx_with_table(tmp_path, *, enabled=True, body=True):
    from open_guji_cv.core.pipeline import Pipeline
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.kinds.border_detect_gate import BorderDetectGateManifest
    from open_guji_cv.products.store import ProductStore
    from tests.cut.test_table_chars import _two_cell_page
    g, grid = _two_cell_page()
    book = make_book("tb", params={"table_chars": {"enabled": enabled, "judge": ""}})
    pipe = Pipeline(id="t", title="t", steps=["border_detect", "cell_shrink", "table_chars"])
    ctx = RunContext(book, ProductStore(tmp_path / "products"), ImageCache(tmp_path / "cache"),
                     log=lambda s: None, pipeline=pipe)
    ctx._raw[1] = g
    write_product(ctx, "border_detect_gate", 1, border_detect_gate_manifest=BorderDetectGateManifest(
        page=1, admitted=True, n_cols=1, expected_cols=1, table_grid=grid))
    chars = page_chars(recs=[{"slot": 1, "bbox_page": (300.0, 60.0, 340.0, 100.0), "patch_key": "p0001c01s1"}], col=1)
    if body:
        write_product(ctx, "cell_shrink", 1, char_index=chars)
    return ctx, chars


def test_step_and_merged_read_port(tmp_path):
    from open_guji_cv.core.step import STEPS
    ctx, chars = _ctx_with_table(tmp_path)
    res = STEPS["table_chars"].run_page(ctx, 1)
    ctx.store.write(ctx.book.id, "table_chars", "p0001", res)
    tab = res["table_char_index"]
    t = res["table_layout"].tables[0]
    assert (t.tab, t.size, [c.at for c in t.cells]) == (1, [1, 2], [[1, 1], [1, 2]])
    assert len(tab.columns) == 2 and all(c.col >= TABLE_COL_BASE for c in tab.columns)
    m = ctx.product("char_index", 1)                                  # 半文半表：正文列 1 ＋ 两条表格合成列
    assert [c.col for c in m.columns][0] == 1 and len(m.columns) == 3
    assert m.col_x == {"1": 300.0} and list(m.strip_x) == ["101"]
    key = tab.columns[0].chars[0].patch_key
    assert ctx.image("char_patch", key).size > 0                       # 表格键并进 table_char_patch
    from open_guji_cv.clustering.col_order import sort_cols
    from open_guji_cv.clustering.ids import page_col_rank
    rk = page_col_rank([c.col for c in m.columns], {int(k): v for k, v in m.col_x.items()}, {int(k): v for k, v in m.strip_x.items()})
    assert rk[tab.columns[0].col] < rk[1]                              # 表带在正文列右边（x_tr 小）先读
    assert [c.col for c in sort_cols(m.columns, col_x={1: 300.0}, strip_x={101: 0.0})][0] == tab.columns[0].col


def test_pure_table_page_and_disabled(tmp_path):
    from open_guji_cv.core.step import STEPS
    ctx, _ = _ctx_with_table(tmp_path, body=False)
    ctx.store.write(ctx.book.id, "table_chars", "p0001", STEPS["table_chars"].run_page(ctx, 1))
    m = ctx.product("char_index", 1)                                   # 整页表：没有正文列，只有表格列
    assert all(c.col >= TABLE_COL_BASE for c in m.columns) and m.columns
    ctx2, chars2 = _ctx_with_table(tmp_path / "d", enabled=False)
    res = STEPS["table_chars"].run_page(ctx2, 1)
    assert res["table_char_index"].columns == []                       # 缺省关：空表
    assert res["table_layout"].model_dump() == {"page": 1}
    ctx2.store.write(ctx2.book.id, "table_chars", "p0001", res)
    assert ctx2.product("char_index", 1) == chars2                    # 空表＝正文那份原样


def test_upstream_includes_table_chars_only_when_in_pipeline():
    from open_guji_cv.core.pipeline import Pipeline
    p = Pipeline(id="t", title="t", steps=["border_detect", "cell_shrink", "table_chars", "glyph_match"])
    assert "table_chars" in p.upstream("glyph_match")
    q = Pipeline(id="t", title="t", steps=["border_detect", "cell_shrink", "glyph_match"])
    assert "table_chars" not in q.upstream("glyph_match")


def test_table_src_recorded_and_dropped_when_none(tmp_path):
    from open_guji_cv.core.step import STEPS
    from open_guji_cv.products.kinds.chars import PageChars
    assert "table_src" not in PageChars(page=1, columns=[]).model_dump()
    ctx, _ = _ctx_with_table(tmp_path)
    src = STEPS["table_chars"].run_page(ctx, 1)["table_char_index"].table_src
    assert set(src) == {"img_sha256", "code", "version", "params"} and len(src["code"]) == 16
    assert set(src["params"]) == {"step", "cut"} and src["version"] == "1.9"


def test_borrow_reads_neighbour_grids(tmp_path, monkeypatch):
    """`borrow` 开着：邻页两页一样、本页不一样的，拿邻页的样子重定；关着不读邻页、不进参数 dump。"""
    from open_guji_cv.products.kinds.border_detect_gate import BorderDetectGateManifest
    from open_guji_cv.core.step import STEPS
    from open_guji_cv.steps import table_chars as M
    ctx, _ = _ctx_with_table(tmp_path, body=False)

    def grid(ys):
        return {"v": 1, "frame": [0, 1000], "image_size": [500, 1000],
                "strips": [{"kind": "table", "tab": 1, "row": 1, "cells": [1], "hl": [{"a": float(y)} for y in ys]}]}
    full, part = [100, 300, 500, 700, 900], [100, 300, 700, 900]
    for p, ys in ((1, part), (2, full), (3, full)):
        write_product(ctx, "border_detect_gate", p, border_detect_gate_manifest=BorderDetectGateManifest(
            page=p, admitted=True, n_cols=0, expected_cols=0, page_type="table", table_grid=grid(ys)))
    seen = []
    monkeypatch.setattr(M, "export", lambda g, **kw: seen.append(kw["like"]) or grid(full))
    step = STEPS["table_chars"]
    monkeypatch.setattr(type(ctx), "params_for", lambda self, s: M.TableCharsParams(enabled=True, borrow=0))
    assert step._grid(ctx, 1)["strips"][0]["hl"] == grid(part)["strips"][0]["hl"] and not seen
    monkeypatch.setattr(type(ctx), "params_for", lambda self, s: M.TableCharsParams(enabled=True))
    assert len(step._grid(ctx, 1)["strips"][0]["hl"]) == 5
    assert [round(v, 3) for v in seen[0][0]] == [0.1, 0.3, 0.5, 0.7, 0.9]
    step._grid(ctx, 2)
    assert len(seen) == 1                                                            # 样子一样的不重定
    assert "borrow" not in M.TableCharsParams().model_dump()
    assert M.TableCharsParams(enabled=True).model_dump()["borrow"] == 8
