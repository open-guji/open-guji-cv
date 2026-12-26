"""alt_cells_first 缺省开（2026-12-26，CV0 定、CV4 复核）：从冻结原图起跑 Step1–4（border_detect → cell_shrink）的端到端用例，两种版式各一册。

- `keben`：四庫全書簡明目錄真页（八列二十一字、正文单字列，`fixture_page`）；
- `jiazhu_sgz05_41`：三国志 05 第 41 页真页（文渊阁本，八列、夹注列多；2026-12-26 新增冻结，见 fixtures/README.md）。

「模型备选表」行取自这一页自己跑出来的主切法格、下半列整体挪一截（模拟第五版切字模型与主切法不一致的列），列图高取本次跑出来的，保证表能套上。
断言：①没有备选表：开关开／关逐字节相同（没有表的册不变）；②有表：缺省（不写开关）这一列多出一份模型备选
（`alt_cells` 旗、origin=model），第四步出了它的字块，主切法与别的列不动；③这两页上本列没有别的算法备选，所以写 false 与缺省结果相同
（开关只在「表行与算法备选同列」时分出胜负，这一分支由 `products/test_alt_cut.py` 的单元用例守，原图上没有带格位先验的真页可跑）。
"""
from __future__ import annotations

import dataclasses
import json

import cv2
import pytest

from helpers import FIXTURE_RAW, make_book, run_keben_from_raw

pytestmark = pytest.mark.e2e     # 从冻结原图真跑，慢；快测 -m "not e2e" 不选

FIX = FIXTURE_RAW.parent.parent                 # tests/fixtures
SHIFT = 20
LAYOUTS = {
    "keben": (FIXTURE_RAW / "keben" / "1.png", 8),
    "jiazhu_sgz05_41": (FIX / "jiazhu_sgz05" / "05_41.png", 8),
}


def _page(name):
    path, n = LAYOUTS[name]
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    assert img is not None, path
    return img, n


def _run(tmp, monkeypatch, name, params):
    gray, n = _page(name)
    book = make_book(f"e2e_{name}", expected_cols=n, chars_per_line=21, params=params)
    return run_keben_from_raw(tmp, monkeypatch, book=book, gray=gray, through="cell_shrink")


def _table(path, book_id, ctx, cells_out):
    """用本次主切法的格造「模型备选」行（每个够长的正文列一行）：下半列整体挪 SHIFT px（不超出列图），与主切法不同；col_h 取本次列图高。"""
    from open_guji_cv.core.spec import column_key
    rows = {}
    for col in (c for c in cells_out["cells"].columns if c.ok and len(c.cells) >= 12):
        h = ctx.image("column_image", column_key(1, col.col)).shape[0]
        half = len(col.cells) // 2
        cells = [{"slot": c.slot, "sub": c.sub, "kind": "char" if c.kind in ("char", "body") else c.kind,
                  "x0": c.x0, "x1": c.x1, "y0": min(c.y0 + (SHIFT if i >= half else 0), h - 30),
                  "y1": min(c.y1 + (SHIFT if i >= half - 1 else 0), h)} for i, c in enumerate(col.cells)]
        rows[col.col] = {"vol": book_id, "page": 1, "col": col.col, "col_h": h, "src": "model:g5", "cells": cells}
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
    return rows


def _dump(prods):
    return {k: repr(prods[k]) for k in ("cells", "char_index") if k in prods}


@pytest.mark.parametrize("name", list(LAYOUTS))
def test_alt_cells_first_default_on_from_raw(name, monkeypatch, tmp_path):
    from open_guji_cv.steps.row_segment import ALT_CELLS_FLAG
    # ① 没有备选表：开关开（缺省）／关逐字节相同，也没有任何备选列
    ctx0, base = _run(tmp_path / "base", monkeypatch, name, {})
    _, off = _run(tmp_path / "off", monkeypatch, name, {"row_segment": {"alt_cells_first": False}})
    assert _dump(base) == _dump(off) and not base["cells"].alt_columns
    # ② 有表：缺省多出套上表的那些列的模型备选，主切法不动
    tab = tmp_path / "alt_cells.jsonl"
    rows = _table(tab, f"e2e_{name}", ctx0, base)
    prm = {"row_segment": {"alt_cuts": str(tab)}}
    _ctx, on = _run(tmp_path / "on", monkeypatch, name, prm)
    alts = {a.col: a for a in on["cells"].alt_columns}
    assert alts and set(alts) <= set(rows)                                      # 至少一列套上了表，没有表的列不出备选
    for col, a in alts.items():
        assert ALT_CELLS_FLAG in a.flags and a.origin == "model" and len(a.cells) == len(rows[col]["cells"])
    assert [c.cells for c in on["cells"].columns] == [c.cells for c in base["cells"].columns]
    ci = on["char_index"]
    assert {c.col for c in ci.alt_columns} == set(alts)                         # 第四步出了备选字块
    assert all(len(c.chars) == len(alts[c.col].cells) for c in ci.alt_columns)
    # ③ 本列没有别的算法备选：写 false 与缺省结果相同
    _ctx, forced = _run(tmp_path / "forced", monkeypatch, name,
                        {"row_segment": {"alt_cuts": str(tab), "alt_cells_first": False}})
    assert _dump(forced) == _dump(on)
