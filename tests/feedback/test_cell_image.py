# -*- coding: utf-8 -*-
"""按格号取格图（`feedback/cell_image.py`）：右上原点 x→W−1−x 的镜像口径。合成页，不碰真书。"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.feedback.cell_image import cell_boxes, crop_cell, crop_cell_by_key, key_of_u, to_tl_box
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells

W, H = 200, 120


def _page():
    """白底；左上原点 x∈[20,40)、y∈[10,30) 画黑块 A，x∈[150,170)、y∈[50,80) 画灰块 B（不对称，镜像错了必露）。"""
    img = np.full((H, W), 255, np.uint8)
    img[10:30, 20:40] = 0
    img[50:80, 150:170] = 128
    return img


def _tr(x0, x1, y0, y1):
    """左上原点像素 [x0,x1) → 右上原点框（x 从右量，闭区间像素下标）。"""
    return [W - x1, y0, W - 1 - x0, y1 - 1]


def test_to_tl_box_roundtrip():
    assert to_tl_box(_tr(20, 40, 10, 30), W) == (20, 10, 40, 30)
    assert to_tl_box(_tr(150, 170, 50, 80), W) == (150, 50, 170, 80)


def test_crop_mirrors_x_known_cells():
    img = _page()
    a = crop_cell(img, _tr(20, 40, 10, 30))
    b = crop_cell(img, _tr(150, 170, 50, 80))
    assert a.shape == (20, 20) and (a == 0).all()
    assert b.shape == (30, 20) and (b == 128).all()
    # 不镜像（x 当左上原点）会裁到白纸——这就是坑
    wrong = img[10:30, W - 1 - 39:W - 1 - 19]
    assert (wrong != 0).any()


def test_other_width_uses_own_W():
    """同一格换一张宽度不同的图（如缩放后的页图）：W 取那张图自己的。"""
    img = np.full((H, 300), 255, np.uint8)
    img[10:30, 300 - 40:300 - 20] = 0          # 右边距 20 的一块
    box = [20, 10, 39, 29]                      # 右上原点：距右 20..39
    assert (crop_cell(img, box) == 0).all()


def test_pad_ink_fit_out_h_and_mark():
    img = _page()
    box = _tr(15, 45, 5, 35)                    # 比黑块大一圈
    plain = crop_cell(img, box)
    assert plain.shape == (30, 30)
    fit = crop_cell(img, box, ink_fit=True)
    assert fit.shape == (20, 20) and (fit == 0).all()
    fitp = crop_cell(img, box, ink_fit=True, pad=2)
    assert fitp.shape == (24, 24) and fitp[0, 0] == 255 and fitp[2, 2] == 0
    assert crop_cell(img, box, out_h=60).shape[0] == 60
    m = crop_cell(img, box, mark=True)
    assert m.ndim == 3 and tuple(m[0, 0]) == (0, 0, 255)
    assert (crop_cell(img, box) == plain).all()  # 入参不被改


def test_pad_out_of_page_is_white():
    img = _page()
    out = crop_cell(img, _tr(0, 10, 0, 10), pad=5)
    assert out.shape == (20, 20) and out[0, 0] == 255


def _cells():
    def cell(slot, y0, y1):
        x0, x1 = 20.0, 40.0
        return CellRec(slot=slot, pos=slot, y0=y0, y1=y1, x0=x0, x1=x1, kind="char", order=slot,
                       quad_page=[(W - 1 - x1, y0), (W - 1 - x0, y0), (W - 1 - x0, y1), (W - 1 - x1, y1)])
    col = ColumnCells(col=3, ok=True, n_body_slots=3, cells=[cell(1, 10, 30), cell(2, 30, 50), cell(3, 50, 70)])
    return PageCells(page=1, period=20.0, ref_w=20.0, columns=[col])


def test_cell_boxes_and_ctx():
    pc = _cells()
    own, near = cell_boxes(pc, "tbook:1:3:2", ctx=1)
    assert own[1] == 30 and own[3] == 50 and len(near) == 2
    assert cell_boxes(pc, "tbook:1:3:9") == (None, [])
    out = crop_cell(_page(), own, ctx_boxes=near, mark=True)
    assert out.shape[0] == 61                    # 三格并集 y∈[10,70]，框右下端含像素（to_tl +1）


def test_crop_by_key_and_u(tmp_path):
    from helpers import make_book, make_ctx, write_product
    from open_guji_cv.core.spec import page_key
    from open_guji_cv.report.slots import CELLS_KIND, cells_step
    ctx = make_ctx(tmp_path, make_book("tbook"))
    pc = _cells()
    step = cells_step("tbook")
    write_product(ctx, step, 1, **{CELLS_KIND: pc})
    out = crop_cell_by_key("tbook:1:3:1", _page(), store=ctx.store)
    assert out.shape == (21, 21) and (out[:20, :20] == 0).all()    # quad 边界取闭区间，多含一行一列
    assert crop_cell_by_key("tbook:1:3:9", _page(), store=ctx.store) is None
    with pytest.raises(ValueError):
        crop_cell_by_key("乱写", _page(), store=ctx.store)

    import json
    from open_guji_cv.feedback.rulings import UidLedger
    sha = ctx.store.sha("tbook", step, page_key(1))
    (tmp_path / "uid").mkdir()
    (tmp_path / "uid" / "tbook.jsonl").write_text(json.dumps(
        {"v": 1, "book": "tbook", "page": 1, "cells_sha": sha, "map": {"tbook:1:3:2": 77}}) + "\n", encoding="utf-8")
    led = UidLedger(tmp_path)
    assert key_of_u("tbook", 77, store=ctx.store, ledger=led) == "tbook:1:3:2"
    assert key_of_u("tbook", 78, store=ctx.store, ledger=led) is None


def _page_chars():
    from open_guji_cv.products.kinds.chars import CharRec, ColumnChars, PageChars
    def rec(slot, y0, y1):
        # 字框比格框小一圈（x∈[22,38)、y 内缩 2），右上原点
        x0, x1 = 22.0, 38.0
        return CharRec(id=f"tbook:1:3:{slot}", slot=slot, pos=slot, idx=slot - 1, cell_type="char", step3_kind="char",
                       bbox_col=(0.0, 0.0, 1.0, 1.0), bbox_page=(W - 1 - x1, y0 + 2, W - 1 - x0, y1 - 2),
                       ink_ratio=0.5, height=float(y1 - y0 - 4), width=16.0, flags=[], patch_key=None)
    col = ColumnChars(col=3, ok=True, n_instances=3, chars=[rec(1, 10, 30), rec(2, 30, 50), rec(3, 50, 70)])
    return PageChars(page=1, columns=[col])


def test_char_boxes_and_ctx():
    from open_guji_cv.feedback.cell_image import char_boxes
    pc = _page_chars()
    own, near = char_boxes(pc, "tbook:1:3:2", ctx=1)
    assert own[1] == 32 and own[3] == 48 and len(near) == 2
    assert char_boxes(pc, "tbook:1:3:9") == (None, [])


def test_crop_by_key_box_char_vs_cell(tmp_path):
    """box='char' 画字块的 bbox_page（比格框小），box='cell'（缺省）画 quad_page；两者都镜像；box 乱写报错。"""
    from helpers import make_book, make_ctx, write_product
    from open_guji_cv.report.slots import CELLS_KIND, cells_step
    ctx = make_ctx(tmp_path, make_book("tbook"))
    write_product(ctx, cells_step("tbook"), 1, **{CELLS_KIND: _cells()})
    write_product(ctx, "cell_shrink", 1, char_index=_page_chars())
    img = _page()
    cell = crop_cell_by_key("tbook:1:3:1", img, store=ctx.store)
    assert cell.shape == (21, 21) and (cell[:20, :20] == 0).all()
    assert crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="cell").shape == cell.shape   # 缺省＝cell
    ch = crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="char")
    assert ch.shape == (17, 17) and (ch == 0).all()          # 字框 x∈[22,38]、y∈[12,28]，全落在黑块 A 里（镜像对）
    assert crop_cell_by_key("tbook:1:3:9", img, store=ctx.store, box="char") is None
    with pytest.raises(ValueError):
        crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="乱写")


def test_ctx_neighbours_filtered_by_vertical_distance():
    """列尾格后面若追加了别处的框（夹注／备选／列尾追加项），不能当下邻（SJ 12-03：条图被拉成整列）。"""
    from open_guji_cv.feedback.cell_image import char_boxes
    pc = _page_chars()
    base = pc.columns[0].chars[0]
    stray = base.model_copy(update={"id": "tbook:1:3:4", "slot": 4, "pos": 4, "bbox_page": (100.0, 900.0, 140.0, 920.0)})
    far = base.model_copy(update={"id": "tbook:1:3:5", "slot": 5, "pos": 5, "bbox_page": (100.0, 5.0, 140.0, 25.0)})
    pc.columns[0].chars += [stray, far]
    own, near = char_boxes(pc, "tbook:1:3:3", ctx=1)       # 第 3 格 y∈[52,68]；后面追加的两个框一个在 900、一个在页顶
    assert own[1] == 52 and [n[1] for n in near] == [32.0]  # 只剩上邻第 2 格
    own, near = char_boxes(pc, "tbook:1:3:2", ctx=1)
    assert sorted(n[1] for n in near) == [12.0, 52.0]      # 中间格上下邻都在 1 个字高内


def test_crop_by_key_alt_column_reads_alt_grid(tmp_path):
    """这一页 3 列改用备选切法（align_ref／收尾 `alt_cols`）：同号格 `tbook:1:3:1` 取备选格网的框，不是主切法同号格（CV4 12-22）。
    备选那份的字框落在 y∈[60,80)（主切法同号格在 y∈[12,28]）；`alt=False` 仍取主切法。没记 alt_cols 的列照旧取主切法。"""
    from helpers import make_book, make_ctx, write_product
    from open_guji_cv.products.kinds.recog import PageAlignRef
    from open_guji_cv.products.kinds.chars import ColumnChars
    from open_guji_cv.report.slots import CELLS_KIND, cells_step
    ctx = make_ctx(tmp_path, make_book("tbook"))
    pc = _page_chars()
    main_rec = pc.columns[0].chars[0]
    alt_rec = main_rec.model_copy(update={"bbox_page": (W - 1 - 38.0, 60.0, W - 1 - 22.0, 80.0)})
    pc.alt_columns = [ColumnChars(col=3, ok=True, n_instances=1, chars=[alt_rec], alt_id="a1")]
    write_product(ctx, cells_step("tbook"), 1, **{CELLS_KIND: _cells()})
    write_product(ctx, "cell_shrink", 1, char_index=pc)
    img = _page()
    img[60:80, 22:39] = 77                                    # 备选字框处的底色，主切法同号格处是黑块 A
    plain = crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="char")
    assert (plain == 0).all()                                 # 没记 alt_cols：主切法
    write_product(ctx, "align_ref", 1, align_ref=PageAlignRef(page=1, alt_cols=[3]))
    alt = crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="char")
    assert alt.shape == (21, 17) and (alt[:20] == 77).all()   # 记了：备选那份（框 y∈[60,80]，闭区间多含一行）
    main = crop_cell_by_key("tbook:1:3:1", img, store=ctx.store, box="char", alt=False)
    assert (main == 0).all()
    assert crop_cell_by_key("tbook:1:3:2", img, store=ctx.store, box="char") is None   # 备选列只有 1 格，没有同号第 2 格
