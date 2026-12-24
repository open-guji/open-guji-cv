"""border_detect.col_kind_pages 也认 body（12-22，CV2 汉书 05–11 改 table_cols 的表旁正文列）：点名页列强指正文；缺省与 banxin 写法不变。"""
import dataclasses
import json

import pytest
from helpers import run_keben_from_raw


def _kinds(ws):
    d = json.loads(next((ws / "products" / "keben" / "border_detect").glob("p*.json")).read_text(encoding="utf-8"))
    return [ln["kind"] for ln in d["line_index"]["lines"]]


def _run(ws, book, page, monkeypatch, pin):
    b = dataclasses.replace(book, params={**book.params, "border_detect": {**book.params.get("border_detect", {}), "col_kind_pages": pin}}) if pin else book
    run_keben_from_raw(ws, monkeypatch, book=b, gray=page, through="border_detect", memo=False)
    return _kinds(ws)


def test_pin_body_and_banxin_and_default_untouched(ws, keben_book, fixture_page, monkeypatch):
    base = _run(ws, keben_book, fixture_page, monkeypatch, None)
    assert "body" in base
    c = base.index("body") + 1
    k = _run(ws, keben_book, fixture_page, monkeypatch, {1: {c: "banxin"}})
    assert k[c - 1] == "banxin" and [x for i, x in enumerate(k) if i != c - 1] == [x for i, x in enumerate(base) if i != c - 1]
    assert _run(ws, keben_book, fixture_page, monkeypatch, {1: {c: "body"}}) == base
    with pytest.raises(Exception):
        _run(ws, keben_book, fixture_page, monkeypatch, {1: {c: "seal"}})
