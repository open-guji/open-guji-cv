# -*- coding: utf-8 -*-
"""cell_shrink `_mark_stain_share`：大印（stain）压着的字格按成块墨占比记空／挂待审（CV2 2026-12-25，CV0／CV1 定线）。自造数据。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.products.kinds.chars import CharRec, ColumnChars
from open_guji_cv.steps.cell_shrink import CellShrinkParams, _mark_stain_share

H, W = 400, 300


def _rec(slot: int, y0: int, y1: int, x0: int = 100, x1: int = 200, ct: str = "char") -> CharRec:
    # bbox_page 右上原点：x 距右缘；这里格居中，x0..x1 在图里左上原点是 W-1-x1..W-1-x0
    return CharRec(id=f"b:1:1:{slot}", slot=slot, pos=slot, idx=slot - 1, cell_type=ct, bbox_col=(0, 0, 1, 1),
                   bbox_page=(float(x0), float(y0), float(x1), float(y1)), flags=["seal_region"], patch_key=f"k{slot}")


def _ctx(gray: np.ndarray, kind: str = "stain"):
    seal = NS(kind=kind, bbox=(0.0, 0.0, float(W), float(H)), score=1.0, source="frame")
    return NS(has_product=lambda k, p: k == "seals", product=lambda k, p: NS(seals=[seal]), raw_page=lambda p: gray)


def _cells(recs):
    xs = [NS(slot=r.slot, sub="", quad_page=[(r.bbox_page[0], r.bbox_page[1]), (r.bbox_page[2], r.bbox_page[1]),
                                              (r.bbox_page[2], r.bbox_page[3]), (r.bbox_page[0], r.bbox_page[3])]) for r in recs]
    return NS(columns=[NS(col=1, cells=xs)])


def _page():
    g = np.full((H, W), 255, np.uint8)
    # 格1 (y 10–90)：一整块实心笔画（成块墨）；格2 (y 110–190)：满是 2×2 墨点（网点，连通块 4px）；
    # 格3 (y 210–290)：一条 10×40 竖笔（400px，成块）＋许多网点，成块占比落在 0.12–0.4
    g[20:80, 130:150] = 0
    for y in range(112, 190, 6):
        for x in range(110, 190, 6):
            g[y:y + 2, W - 1 - x - 1:W - x] = 0
    g[220:260, 130:140] = 0                                    # 400px 竖笔
    for y in range(262, 290, 3):
        for x in range(110, 190, 3):
            g[y:y + 2, W - 1 - x - 1:W - x] = 0
    return g


def _run(recs, gray, p=None, kind="stain"):
    cols = [ColumnChars(col=1, ok=True, n_instances=len(recs), chars=recs)]
    _mark_stain_share(_ctx(gray, kind), 1, _cells(recs), cols, p or CellShrinkParams())
    return recs


def test_blank_dots_review_mid_keep_solid():
    g = _page()
    r1, r2, r3 = _rec(1, 10, 90), _rec(2, 110, 190), _rec(3, 210, 290)
    _run([r1, r2, r3], g)
    assert r1.cell_type == "char" and "seal_blank" not in r1.flags and "seal_share_low" not in r1.flags
    assert r2.cell_type == "empty" and r2.patch_key is None and "seal_blank" in r2.flags
    assert r3.cell_type == "char" and "seal_share_low" in r3.flags and "seal_blank" not in r3.flags


def test_only_stain_and_off():
    g = _page()
    r2 = _rec(2, 110, 190)
    _run([r2], g, kind="crisp")                                # 小印不管
    assert r2.cell_type == "char" and "seal_blank" not in r2.flags
    r2 = _rec(2, 110, 190)
    _run([r2], g, CellShrinkParams(stain_blank_share=0.0))     # 0＝关
    assert r2.cell_type == "char" and "seal_blank" not in r2.flags


def test_cell_outside_seal_and_blank_cell_untouched():
    g = _page()
    out = _rec(2, 110, 190)
    seal = NS(kind="stain", bbox=(0.0, 200.0, float(W), float(H)), score=1.0, source="frame")      # 印只盖下半页
    ctx = NS(has_product=lambda k, p: True, product=lambda k, p: NS(seals=[seal]), raw_page=lambda p: g)
    cols = [ColumnChars(col=1, ok=True, n_instances=1, chars=[out])]
    _mark_stain_share(ctx, 1, _cells([out]), cols, CellShrinkParams())
    assert out.cell_type == "char" and out.flags == ["seal_region"]
    e = _rec(2, 110, 190, ct="empty")
    _run([e], g)
    assert e.cell_type == "empty" and e.flags == ["seal_region"]
