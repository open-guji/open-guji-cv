"""page_kinds.banxin_cols → border_detect.col_kind_pages（GUJI-792 批 B，後漢書 18 册「第 8 列版心」的页型写法，CV2 12-17）。"""
from __future__ import annotations

import pytest

from helpers import make_book
from open_guji_cv.core import page_kinds as PK
from open_guji_cv.steps.border_detect import BorderDetectParams


def test_banxin_cols_maps_to_col_kind_pages_same_as_old_syntax():
    pk = PK.load_page_kinds({"banxin_cols": {82: [8], "172": ["8"]}})
    assert pk == {"banxin_cols": {82: [8], 172: [8]}}
    b = make_book(page_kinds={"banxin_cols": {82: [8], 172: [8]}})
    assert b.params["border_detect"]["col_kind_pages"] == {82: {8: "banxin"}, 172: {8: "banxin"}}
    old = make_book(params={"border_detect": {"col_kind_pages": {82: {8: "banxin"}, 172: {8: "banxin"}}}})
    assert BorderDetectParams(**b.params["border_detect"]).model_dump() == BorderDetectParams(**old.params["border_detect"]).model_dump()   # 参数指纹一字不差
    assert PK.table_cols_from_params(b.params, PK.BANXIN_COLS) == {82: [8], 172: [8]}
    assert PK.kinds_from_params(b.params) == {}


def test_banxin_cols_old_and_new_same_value_ok_different_value_rejected():
    make_book(page_kinds={"banxin_cols": {82: [8]}}, params={"border_detect": {"col_kind_pages": {82: {8: "banxin"}}}})
    with pytest.raises(ValueError, match="两处都写了"):
        make_book(page_kinds={"banxin_cols": {82: [8]}}, params={"border_detect": {"col_kind_pages": {82: {7: "banxin"}}}})


def test_banxin_cols_conflicts_and_old_syntax_still_allowed():
    with pytest.raises(ValueError, match="一列只能是一种"):
        PK.load_page_kinds({"banxin_cols": {9: [8]}, "table_cols": {9: ["7-8"]}})
    with pytest.raises(ValueError, match="一列只能是一种"):
        PK.load_page_kinds({"banxin_cols": {9: [8]}, "roster_cols": {9: [8]}})
    PK.load_page_kinds({"banxin_cols": {9: [8]}, "table_cols": {9: [1]}})
    assert PK.old_syntax_in({"params": {"border_detect": {"col_kind_pages": {1: {8: "banxin"}}}}}) == []     # 老写法不报错（已有册在用）
