"""笔画归属的两遍跑法：表怎么存、哪些页过期、管线什么时候重跑、第四步怎么认这种备选。算法本身见 tests/seg/test_stroke_owner.py。"""
from __future__ import annotations

import argparse
from types import SimpleNamespace as NS

import pytest

import open_guji_cv.steps  # noqa: F401
from open_guji_cv import cli_v2
from open_guji_cv.core import stroke_moves as SM
from open_guji_cv.core.engine import params_hash
from open_guji_cv.steps.align_ref import _stroke_admit
from open_guji_cv.steps.row_segment import RowSegmentParams

ROW = {"vol": "b", "page": 3, "col": 5, "lines": [{"slot": 1, "sub": None, "was": 90.0, "y": 70.0}]}


@pytest.fixture
def table(tmp_path, monkeypatch):
    monkeypatch.setattr(SM, "table_path", lambda book: tmp_path / "stroke_moves" / f"{book}.jsonl")


def test_table_only_reports_pages_whose_rows_changed(table):
    assert SM.load("b") == {} and SM.page_rows("b", 3) == {}
    assert SM.update("b", {3: {"page": 3, "in": "x", "rows": [ROW]}, 4: {"page": 4, "in": "y", "rows": []}}) == [3]
    assert SM.page_rows("b", 3) == {5: ROW} and SM.load("b")[4]["in"] == "y"
    assert SM.update("b", {3: {"page": 3, "in": "z", "rows": [ROW]}}) == []         # 输入变了、改法没变：不用重跑
    assert SM.update("b", {3: {"page": 3, "in": "z", "rows": []}}) == [3]           # 不用挪了也要重跑，撤掉备选


def test_only_pages_with_rows_get_a_fingerprint_key(table):
    on, off = RowSegmentParams(), RowSegmentParams(stroke_moves=False)
    assert params_hash(on) == params_hash(off)
    assert RowSegmentParams(**off.model_dump()).stroke_moves is False
    assert SM.token("row_segment", on, "b", 3) is None
    SM.update("b", {3: {"page": 3, "in": "x", "rows": [ROW]}, 4: {"page": 4, "in": "y", "rows": []}})
    assert SM.token("row_segment", on, "b", 3)
    assert SM.token("row_segment", on, "b", 4) is None
    assert SM.token("row_segment", off, "b", 3) is None and SM.token("cell_shrink", on, "b", 3) is None


def test_second_pass_reruns_changed_pages_from_row_segment(monkeypatch):
    from open_guji_cv.ops import stroke_moves_gen as G
    allsteps, kept = ["row_segment", "cell_shrink", "align_ref", "char_decide"], []
    on = NS(stroke_moves=True)
    eng = NS(book=NS(id="b"), pipeline=NS(steps=allsteps), ctx=NS(params_for=lambda s: on),
             store=NS(keep_prev=lambda book, step, key: kept.append((step, key))))
    monkeypatch.setattr("open_guji_cv.report.slots.cells_step", lambda book: "row_segment")
    monkeypatch.setattr(cli_v2, "cli_steps", lambda e, a, b: allsteps[allsteps.index(a):allsteps.index(b) + 1])
    monkeypatch.setattr(G, "build", lambda book, pages, jobs, log: [p for p in pages if p == 3])
    ran = []

    def go(steps):
        ran.clear()
        args = argparse.Namespace(pages="3,4", force=True, jobs=1)
        rc = cli_v2._stroke_second_pass(args, eng, steps, [3, 4], lambda a, st, pg: ran.append((a.pages, a.force, st, pg)) or 7)
        return rc
    assert go(allsteps) == 7 and ran == [("3", False, allsteps, [3])]
    assert kept == [("row_segment", "p0003")]                                       # 重写之前先留住人裁时的那一代切分
    assert go(["align_ref", "char_decide"]) == 7 and ran[0][2] == allsteps          # 从第四步起跑的也回到切字重跑
    assert go(["row_segment", "cell_shrink"]) == 0 and not ran                      # 没跑到定字收尾
    on.stroke_moves = False
    assert go(allsteps) == 0 and not ran
    on.stroke_moves = True

    def boom(*a, **k):
        raise RuntimeError("没有模型")
    monkeypatch.setattr(G, "build", boom)
    assert go(allsteps) == 0 and not ran                                             # 出表失败：保住第一遍的结果


def test_stroke_columns_go_through_admission():
    """书没开 `alt_select: admit`：本页只有笔画归属的备选 → 按 admit；混着别的备选 → 别的照旧，这一种不看。"""
    from open_guji_cv.steps.align_ref import AlignRefParams

    def match(*cols):
        from open_guji_cv.products.kinds.recog import ColumnMatch, PageMatch
        return PageMatch.model_construct(page=1, columns=[], alt_columns=[ColumnMatch.model_construct(col=c, chars=[], alt_id=None) for c in cols])
    p = AlignRefParams.model_construct(alt_select="align")
    cells = NS(alt_columns=[NS(col=3, alt_id=None, flags=["stroke_move：…"]), NS(col=4, alt_id=None, flags=["alt_cut：…"])])
    q, m = _stroke_admit(p, match(3), lambda: cells)
    assert q.alt_select == "admit" and len(m.alt_columns) == 1 and p.alt_select == "align"
    q, m = _stroke_admit(p, match(3, 4), lambda: cells)
    assert q.alt_select == "align" and [c.col for c in m.alt_columns] == [4]
    q, m = _stroke_admit(p, match(4), lambda: cells)
    assert q is p and [c.col for c in m.alt_columns] == [4]


def test_stroke_alt_behind_other_alts_is_read():
    """本列已有别的备选时笔画归属排 a2：书没开 `alt_pick_k` 也读得到它，别的 a2 仍不读，已会读的不重复。"""
    from types import SimpleNamespace as N

    from open_guji_cv.steps.seed_admit_altcut import stroke_more_cols
    col = lambda n, aid=None, *flags: N(col=n, alt_id=aid, flags=list(flags), cells=[])  # noqa: E731
    cells = N(columns=[col(4), col(5)], alt_columns=[col(4, "a1"), col(4, "a2", "stroke_move：挪"), col(5, "a1"), col(5, "a2", "alt_cut：别的")])
    ref = N(alt_more={"a2": N(cand=[4, 5])})
    assert stroke_more_cols(cells, ref, {}) == {"a2": [4]}
    assert stroke_more_cols(cells, ref, {"a2": [4, 5]}) == {}
    assert stroke_more_cols(cells, N(alt_more=None), {}) == {}


def test_keep_prev_survives_one_rewrite_only(tmp_path):
    """同一次跑批写两遍：人裁时的那一代（上上代）还读得到；再重切一次就不认了，免得张冠李戴。"""
    from open_guji_cv.products.kinds.cells import PageCells
    from open_guji_cv.products.store import ProductStore
    st = ProductStore(tmp_path)
    put = lambda n: st.write("b", "row_segment", "p0001", {"cells": PageCells(page=n, columns=[], period=1.0, ref_w=1.0)})  # noqa: E731
    put(1)
    put(2)                                          # 第一遍：上一代＝1
    put(2)                                          # 内容没变的重写不挪上一代
    st.keep_prev("b", "row_segment", "p0001")
    assert st.read_prev("b", "row_segment", "p0001", "cells", kept=True) is None        # 还没重写，不认
    put(3)                                          # 第二遍：上一代＝2，另留的＝1
    assert st.read_prev("b", "row_segment", "p0001", "cells").page == 2
    assert st.read_prev("b", "row_segment", "p0001", "cells", kept=True).page == 1
    put(4)
    assert st.read_prev("b", "row_segment", "p0001", "cells", kept=True) is None
