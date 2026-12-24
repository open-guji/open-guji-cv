# -*- coding: utf-8 -*-
"""cell_anchor 带 `page_sha`（串，本页产物戳）：manager 写 u 时只认身份账里同页同戳的行（不借同号主格，CV4 12-22）。"""
from __future__ import annotations

from open_guji_cv.feedback.anchor import cell_anchor
from open_guji_cv.feedback.rulings import page_cells_sha
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells


def _cells():
    def cell(slot, y0, y1):
        x0, x1 = 20.0, 40.0
        return CellRec(slot=slot, pos=slot, y0=y0, y1=y1, x0=x0, x1=x1, kind="char", order=slot,
                       quad_page=[(100.0, y0), (120.0, y0), (120.0, y1), (100.0, y1)])
    col = ColumnCells(col=3, ok=True, n_body_slots=2, cells=[cell(1, 10, 30), cell(2, 30, 50)])
    return PageCells(page=1, period=20.0, ref_w=20.0, columns=[col])


def test_cell_anchor_has_page_sha_string(tmp_path):
    from helpers import make_book, make_ctx, write_product
    from open_guji_cv.report.slots import CELLS_KIND, cells_step
    ctx = make_ctx(tmp_path, make_book("tbook"))
    write_product(ctx, cells_step("tbook"), 1, **{CELLS_KIND: _cells()})
    a = cell_anchor("tbook:1:3:1", store=ctx.store, with_ctx=False)
    assert a is not None
    assert isinstance(a["page_sha"], str) and a["page_sha"] == page_cells_sha("tbook", 1, ctx.store)
    assert isinstance(a["cells_sha"], dict)            # 老字段不变（对象，manager 核不了备选列状态）
