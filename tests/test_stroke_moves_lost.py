# -*- coding: utf-8 -*-
"""笔画归属丢表防护：上一版产物带挪界备选列、现在的表里没有本页记录 → 报错；从没用过表的册不受影响。"""
import pytest

from open_guji_cv.core import stroke_moves as SM

FLAG = "stroke_move：主切法只挪了几条格界的备选（横画改归邻格），下游按列挑"


def _product(*cols, flag=FLAG):
    return {"cells": {"alt_columns": [{"col": c, "flags": [flag]} for c in cols]}}


@pytest.fixture
def table(tmp_path, monkeypatch):
    p = tmp_path / "stroke_moves" / "35.jsonl"
    monkeypatch.setattr(SM, "table_path", lambda book_id: p)
    SM._CACHE.clear()
    yield p
    SM._CACHE.clear()


def test_lost_table_raises(table):
    with pytest.raises(RuntimeError, match="笔画归属表丢了"):
        SM.check_not_lost("35", 20, _product(3))


def test_table_without_this_page_raises(table):
    SM.update("35", {21: {"page": 21, "in": "x", "rows": []}})
    with pytest.raises(RuntimeError, match="列 3,5"):
        SM.check_not_lost("35", 20, _product(5, 3))


def test_page_recorded_with_empty_rows_passes(table):
    SM.update("35", {20: {"page": 20, "in": "x", "rows": []}})
    SM.check_not_lost("35", 20, _product(3))


@pytest.mark.parametrize("previous", [None, {}, {"cells": {"columns": []}}, _product(3, flag="其他备选")])
def test_book_that_never_used_a_table_passes(table, previous):
    SM.check_not_lost("35", 20, previous)


def test_columns_moved_by_alt_cuts_table_pass(table):
    SM.check_not_lost("35", 20, _product(3), {3})


def test_flag_prefix_matches_row_segment():
    from open_guji_cv.steps.row_segment import ALT_STROKE_FLAG
    assert ALT_STROKE_FLAG.startswith(SM.FLAG)


def test_build_records_page_without_ref_chars_so_guard_passes(table, monkeypatch):
    """上一版挪过、现在整页没有对位字：出表记一条空的，报重跑，之后防护放行。"""
    from open_guji_cv.ops import stroke_moves_gen as G
    monkeypatch.setattr(G, "_ctx", lambda book: None)
    monkeypatch.setattr(G, "input_key", lambda ctx, pg: None)
    monkeypatch.setattr(G, "_had_moves", lambda ctx, pg: pg == 20)
    assert G.build("35", [20, 21], log=lambda m: None) == [20]
    assert set(SM.load("35")) == {20}
    SM.check_not_lost("35", 20, _product(3))
