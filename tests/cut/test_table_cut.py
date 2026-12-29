"""表格页格内切字（impl/table/table_cut.py）：合成页单测。"""
from __future__ import annotations

import cv2
import numpy as np

from open_guji_cv.impl.table.table_cut import TableCutParams, cut_table_page

W, H = 1788, 1200


def _page():
    g = np.full((H, W), 255, np.uint8)
    return g


def _glyph(g, x, y, s=70):
    """一个「田」字样的粗笔画字（左上角 x,y）。"""
    cv2.rectangle(g, (x, y), (x + s, y + s), 0, 8)
    cv2.line(g, (x + s // 2, y), (x + s // 2, y + s), 0, 8)
    cv2.line(g, (x, y + s // 2), (x + s, y + s // 2), 0, 8)


def _grid(cells):
    """cells：[(x0,y0,x1,y1)] 左上原点 → table_grid（右上原点 quad）。"""
    out = []
    for r, (x0, y0, x1, y1) in enumerate(cells):
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        out.append({"kind": "cell", "r": r, "quad": [[W - 1 - x, y] for x, y in pts], "weak": False})
    return {"v": 1, "strips": [{"i": 0, "kind": "table", "cells": out}]}


def test_empty_cell_no_chars_and_rule_not_char():
    g = _page()
    cells = [(1000, 100, 1500, 400), (1000, 400, 1500, 700)]
    for x0, y0, x1, y1 in cells:
        cv2.rectangle(g, (x0, y0), (x1, y1), 0, 3)           # 表格线
    _glyph(g, 1200, 200)                                       # 只第一格有字
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 1 and (res[0].tab, res[0].row, res[0].tier) == (1, 1, 1)
    assert res[1].chars == [] and res[1].tier == 2              # 空格无字，格线不成「一」；空格也占号


def test_reading_order_columns_right_to_left():
    g = _page()
    cells = [(1000, 100, 1500, 500)]
    _glyph(g, 1350, 150)          # 右列 上
    _glyph(g, 1350, 300)          # 右列 下
    _glyph(g, 1100, 150)          # 左列
    res = cut_table_page(g, _grid(cells))
    ch = res[0].chars
    assert [c.key for c in ch] == ["t1.1.1-1.1", "t1.1.1-1.2", "t1.1.1-2.1"]
    assert ch[0].box[1] < ch[1].box[1]
    assert [(c.col_id, c.slot_id) for c in ch] == [(1010101, 1), (1010101, 2), (1010102, 1)]
    assert ch[0].box[0] < ch[2].box[0]                          # 右上原点：x 越小越靠右


def test_box_origin_is_top_right():
    g = _page()
    cells = [(1000, 100, 1500, 400)]
    _glyph(g, 1200, 200, 70)
    res = cut_table_page(g, _grid(cells))
    x0, y0, x1, y1 = res[0].chars[0].box
    # 左上原点字框约 [1196,1278)；右上原点 = W - x
    assert abs(x0 - (W - 1278)) <= 8 and abs(x1 - (W - 1196)) <= 8
    assert 190 <= y0 <= 205


def test_long_rule_inside_cell_removed():
    g = _page()
    cells = [(1000, 100, 1600, 500)]
    cv2.line(g, (1020, 300), (1580, 300), 0, 3)                 # 漏检的横线
    _glyph(g, 1100, 150)
    _glyph(g, 1400, 350)
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 2


def test_cross_line_character_rejoined():
    g = _page()
    cells = [(1000, 100, 1500, 300), (1000, 300, 1500, 500)]
    _glyph(g, 1200, 245, 110)                                    # 字压在格线 y=300 上
    for x0, y0, x1, y1 in cells:
        cv2.rectangle(g, (x0, y0), (x1, y1), 0, 3)
    res = cut_table_page(g, _grid(cells))
    n = sum(len(c.chars) for c in res)
    assert n == 1


def test_params_scale_with_width():
    """半宽页：同样的字（半尺寸）也能切出（像素阈值随宽缩放）。"""
    g = np.full((H // 2, W // 2), 255, np.uint8)
    cv2.rectangle(g, (600, 100), (635, 135), 0, 4)
    cv2.line(g, (617, 100), (617, 135), 0, 4)
    cells = [(500, 50, 750, 250)]
    out = []
    for x0, y0, x1, y1 in cells:
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        out.append({"kind": "cell", "r": 0, "quad": [[W // 2 - 1 - x, y] for x, y in pts], "weak": False})
    grid = {"v": 1, "strips": [{"i": 0, "kind": "table", "cells": out}]}
    res = cut_table_page(g, grid, TableCutParams())
    assert len(res[0].chars) == 1


def test_dashed_rule_segments_are_not_chars():
    g = _page()
    cells = [(1000, 100, 1700, 500)]
    for x in range(1020, 1680, 90):                              # 虚线：一段 55px、厚 4px、间隔 35px
        cv2.line(g, (x, 300), (x + 55, 300), 0, 4)
    _glyph(g, 1300, 150)
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 1


def _bar(g, x, y, w=80, t=11):
    cv2.rectangle(g, (x, y), (x + w, y + t), 0, -1)


def test_numeral_bars_kept_and_merged():
    """年数「一」「二」「三」：横画厚 11、宽 80，不当虚线删；叠在一起的并成一字。"""
    g = _page()
    cells = [(1000, 100, 1500, 700)]
    _bar(g, 1100, 150)                                   # 一
    _bar(g, 1100, 300); _bar(g, 1100, 336)               # 二
    _bar(g, 1100, 450); _bar(g, 1100, 486); _bar(g, 1100, 522)   # 三
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 3
    assert not res[0].dropped
    hs = sorted(c.box[3] - c.box[1] for c in res[0].chars)
    assert hs[0] <= 14 and hs[1] >= 40 and hs[2] >= 70   # 一、二、三 各一个字框，高度递增


def test_thin_last_stroke_of_san_is_kept():
    """「三」的末笔薄得像虚线、又贴着下边：不在版框边上、只有一段，留着；末一栏下边的内框线照去。"""
    def page(y):
        g = _page()
        _glyph(g, 1300, y - 200)
        for d, t in ((44, 11), (24, 11), (0, 5)):
            _bar(g, 1100, y - d, t=t)
        return g
    cells = [(1000, 100, 1500, 500), (1000, 500, 1500, 900)]
    chars = cut_table_page(page(480), _grid(cells), TableCutParams())[0]
    assert not chars.dropped and max(c.box[3] for c in chars.chars) >= 484
    last = cut_table_page(page(880), _grid(cells), TableCutParams())[1]
    assert len(last.dropped) == 1


def test_dash_drop_recorded():
    g = _page()
    cells = [(1000, 100, 1700, 500)]
    for x in range(1020, 1680, 90):
        cv2.line(g, (x, 300), (x + 55, 300), 0, 4)
    _glyph(g, 1300, 150)
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 1 and len(res[0].dropped) >= 3


def test_missed_vline_stubs_dropped():
    """CV1 漏检的竖线（厚 12、断成几段）切成一串细竖条：不当字。"""
    g = _page()
    cells = [(1000, 100, 1700, 800)]
    for y in range(150, 700, 90):
        cv2.line(g, (1350, y), (1350, y + 60), 0, 12)
    _glyph(g, 1100, 300)
    _glyph(g, 1500, 300)
    res = cut_table_page(g, _grid(cells))
    assert len(res[0].chars) == 2
    assert any(w == "vline" for w, _ in res[0].dropped)


def test_half_signals_present_and_readonly():
    """sig 只读：开关不改框；孤零零一个字 gap／hr 为 None，四边无墨。"""
    g = _page()
    _glyph(g, 300, 300)
    res_on = cut_table_page(g, _grid([(200, 200, 600, 600)]), TableCutParams(signals=True))
    res_off = cut_table_page(g, _grid([(200, 200, 600, 600)]), TableCutParams(signals=False))
    assert [c.box for c in res_on[0].chars] == [c.box for c in res_off[0].chars]
    sig = res_on[0].chars[0].sig
    assert sig["gap_h"] is None and sig["gap_v"] is None and sig["hr_row"] is None
    assert sig["out"] == 0.0 and len(sig["edge"]) == 4
    assert res_off[0].chars[0].sig is None


def test_fp_is_page_normalized_top_right():
    """fp＝字块中心相对整页的归一化坐标，右上原点（x_tr 小＝靠页面右侧）。"""
    import numpy as np
    from open_guji_cv.impl.table.table_cut import cut_table_page
    W, H = 1788, 400
    g = np.full((H, W), 255, np.uint8)
    g[100:160, 1600:1660] = 0                      # 靠页面右侧一块墨（左上原点 x≈1630）
    quad = [[W - 1 - 1700, 50], [W - 1 - 1500, 50], [W - 1 - 1500, 250], [W - 1 - 1700, 250]]
    grid = {"strips": [{"i": 0, "kind": "table", "cells": [{"kind": "cell", "r": 0, "quad": quad}]}]}
    chs = [ch for c in cut_table_page(g, grid) for ch in c.chars]
    assert len(chs) == 1
    fx, fy = chs[0].fp
    assert abs(fx - ((W - 1660 + W - 1600) / 2) / W) < 1e-3 and fx < 0.1     # 靠右 → x_tr 小
    assert abs(fy - 130 / H) < 0.01


def test_erase_hl_skips_interp():
    import numpy as np
    from open_guji_cv.impl.table.table_cut import TableCutParams, _erase_hl
    W = 1788
    ink = np.zeros((200, W), bool)
    ink[100:104, 200:1500] = True
    st = {"hl": [{"a": 101.0, "b": 0.0, "xc": 0.0, "xr": [W - 1500, W - 200], "w": 4, "occ": [], "interp": True}]}
    assert _erase_hl(ink, st, W, TableCutParams()) == 0 and ink.any()
    st["hl"][0]["interp"] = False
    st["hl"][0]["weak"] = True                      # CV1 降级的弱线（可能是字的笔画）也不抹
    assert _erase_hl(ink, st, W, TableCutParams()) == 0 and ink.any()
    st["hl"][0]["weak"] = False
    assert _erase_hl(ink, st, W, TableCutParams()) == 1 and not ink.any()


def test_hl_dense_strip_not_erased():
    """band 带里 hl 间距中位数小于一个字身（密排字列里的假横线）整带不抹；间距够大的真行线照抹；hl_min_gap=0 回到旧行为。"""
    from open_guji_cv.impl.table.table_cut import _hl_dense
    W = 1788

    def strip(step):
        return {"kind": "band", "hl": [{"a": 100.0 + step * i, "b": 0.0, "xr": [0, 500]} for i in range(8)]}
    assert _hl_dense(strip(20), W, TableCutParams())
    assert not _hl_dense(strip(100), W, TableCutParams())
    assert not _hl_dense(strip(20), W, TableCutParams(hl_min_gap=0))
    assert not _hl_dense({"hl": strip(20)["hl"][:3]}, W, TableCutParams())      # 线太少不判


def test_merged_height_signal_for_stacked_halves():
    """mh：与同列上／下紧邻框合并后的高÷同列中位高。上下两个扁块合起来≈整字高。"""
    g = _page()
    for y in (300, 372, 460, 540):                  # 一列四个同大小的田
        _glyph(g, 300, y, s=60)
    res = cut_table_page(g, _grid([(250, 250, 420, 640)]), TableCutParams())
    chs = res[0].chars
    top = min(chs, key=lambda c: c.box[1]).sig
    assert top["mh"][0] is None and top["mh"][1] is not None and top["mw"] == [None, None]
    assert all("mh" in c.sig and "mw" in c.sig for c in chs)


def test_table_cells_of_reads_grid_and_skips_when_absent():
    """table_cells_of：读 border_detect_gate 的 table_grid 出页级 table_cells；没有／线检失败就返回 None（整页跳过，不静默出 0 字）。"""
    import numpy as np
    from open_guji_cv.impl.table.table_cut import table_cells_of
    W, H = 1788, 400
    g = np.full((H, W), 255, np.uint8)
    g[100:160, 1600:1660] = 0
    quad = [[W - 1 - 1700, 50], [W - 1 - 1500, 50], [W - 1 - 1500, 250], [W - 1 - 1700, 250]]
    grid = {"strips": [{"i": 0, "kind": "table", "cells": [{"kind": "cell", "r": 0, "quad": quad}]}]}
    t = table_cells_of(g, grid)
    assert t["v"] == 1 and t["image_size"] == [W, H]
    ch = t["cells"][0]["chars"]
    assert len(ch) == 1 and ch[0]["key"] == "t1.1.1-1.1" and ch[0]["col_id"] == 1010101 and ch[0]["slot_id"] == 1
    assert table_cells_of(g, None) is None
    assert table_cells_of(g, {"error": "no_grid", "strips": []}) is None


def test_strip_band_measures_thickness_on_whole_ink():
    """格下边的带只盖住末笔的一截：粗细按整笔量，不当线；真的细线照去。"""
    from open_guji_cv.impl.table.table_cut import _strip_band
    ink, poly = np.zeros((120, 300), bool), np.ones((120, 300), np.uint8)
    poly[:4] = poly[-4:] = 0
    ink[98:112, 60:180] = True                  # 末笔 14 厚，带（离下边 14）里只有 10
    ink[112:115, 200:290] = True                # 细线
    out = _strip_band(ink, poly, 14, 21, 11)
    assert out[98:112, 60:180].all() and not out[112:115, 200:290].any()


def test_strip_band_ignores_the_frame_outside_the_cell():
    """粗版框探进格里的一点边：格外的墨不算笔画，这点边照样当线去掉。"""
    from open_guji_cv.impl.table.table_cut import _strip_band
    ink, poly = np.zeros((120, 300), bool), np.ones((120, 300), np.uint8)
    poly[-10:] = 0
    ink[104:120, 40:260] = True                 # 版框 16 厚，只有上面 6 在格里
    ink[40:80, 100:140] = True
    out = _strip_band(ink, poly, 14, 21, 11)
    assert not out[104:110].any() and out[40:80, 100:140].all()


def test_strip_band_keeps_an_uneven_last_stroke():
    """「三」的末横贴着格子下边、粗细不匀，没有一处够厚：按整横的平均厚度量，留下；薄的线照去，太长的也照去。"""
    from open_guji_cv.impl.table.table_cut import _strip_band
    ink, poly = np.zeros((120, 400), bool), np.ones((120, 400), np.uint8)
    poly[:4] = poly[-4:] = 0
    for x in range(20, 130):
        ink[106 + (x // 8) % 2:114, x] = True   # 末横，厚 7–8，长 110
    ink[108:112, 180:290] = True                # 线，厚 4
    out = _strip_band(ink, poly, 14, 21, 9, 150)
    assert out[107:114, 20:130].all() and not out[:, 180:290].any()
    ink[106:114, 20:290] = True                 # 一样厚，长过 `longest`
    assert not _strip_band(ink, poly, 14, 21, 9, 150)[106:114, 30:280].any()


def test_strip_band_drops_a_dash_of_a_broken_rule():
    """虚线、断线的一段够厚也够长，可是同一高度左右不远还有别的段：是线，照去。"""
    from open_guji_cv.impl.table.table_cut import _strip_band
    ink, poly = np.zeros((120, 400), bool), np.ones((120, 400), np.uint8)
    poly[:4] = poly[-4:] = 0
    ink[106:114, 150:240] = True
    assert _strip_band(ink, poly, 14, 21, 9, 150)[106:114, 160:230].all()      # 单独一段是末横
    ink[106:113, 100:135] = ink[107:114, 255:290] = True
    assert not _strip_band(ink, poly, 14, 21, 9, 150)[106:114, 160:230].any()


def test_small_writing_is_recut_at_its_own_size(monkeypatch):
    """字比全页小一截的格照自己的字身重切；切出来不更像字的，还用原来的。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.impl.table import table_cut as tc

    def cell(size, n=6):
        return NS(rec=NS(chars=[NS(box=(0, 0, size, size - 5))] * n), ci="原来的", sub=None)
    big, low, few, note = cell(80), cell(60), cell(60, 5), cell(35)
    assert [w is low for w in tc._smaller([big, low, few, note], 80.0)] == [True]
    one, two = cell(60), cell(60)
    scores = iter([[0.5, 0.7], [0.8, 0.6]])
    monkeypatch.setattr(tc, "_looks", lambda ws, name: next(scores))

    def cut(ws, em, p, W):
        for w in ws:
            w.rec.chars, w.ci = ["新的"], "新的"
    monkeypatch.setattr(tc, "_cut_lines", cut)
    tc._recut_small([one, two], 60.0, NS(reader="x"), 1786)
    assert one.ci == "新的" and two.ci == "原来的" and len(two.rec.chars) == 6
