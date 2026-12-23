"""`bottom_bar_reslope` 不动 `page_kinds.cover` 点名的书衣／空叶页（CV1 2026-12-22；全上古文 002 p1、p168 曾被挪 164px）。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.border_detect import _cover_pages


def test_cover_pages_reads_page_kinds_cover_only():
    ctx = NS(book=NS(page_kinds={"cover": [1, "168-169"], "table": [5], "body": [9]}))
    assert _cover_pages(ctx) == {1, 168, 169}
    assert _cover_pages(NS(book=NS(page_kinds={}))) == set()
    assert _cover_pages(NS(book=NS(page_kinds=None))) == set()
