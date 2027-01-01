"""夹注格列端剥框线只认贴着版框的线（cell_shrink.jiazhu_strip_rules，写本；SJ r5，2026-11-03）。"""
import numpy as np

from open_guji_cv.clustering.extractor import FRAME_LINE_JZ_REACH, strip_frame_line

CELL_H = 120.0


def _two_rows(line: bool):
    p = np.full((140, 180), 255, np.uint8)
    if line:
        p[0:4, 6:80] = 0              # 版框横线（中缝处断开），贴着版框 y=0
        p[0:4, 100:174] = 0
    p[40:110, 40:50] = 0              # 两个小字
    p[40:110, 130:140] = 0
    p[26:30, 10:84] = 0               # 两行小字的顶横并排，连起来够满宽，离框 26 行
    p[26:30, 96:170] = 0
    return p


def _strip(p, reach):
    return strip_frame_line(p, 10, 130, 0, 180, bottom=False, frame_reach=(0.0, reach * CELL_H))


def test_jz_reach_strips_line_at_frame():
    p = _two_rows(line=True)
    out = _strip(p, FRAME_LINE_JZ_REACH)
    assert (out[:5] == 255).all()
    assert (out[26:110] == p[26:110]).all()


def test_jz_reach_keeps_paired_strokes_off_the_frame():
    p = _two_rows(line=False)
    assert (_strip(p, 0.35) != p).any()            # 写本全书的 0.35：并排顶横被当线剥掉
    assert (_strip(p, FRAME_LINE_JZ_REACH) == p).all()


def test_long_rule_through_ignores_ink_edges_and_spares_radical_beside_line():
    """夹注半格：贯穿的竖线就算落在字缘以内也剥；跟线并成一段的「氵」点不跟着抹。"""
    from open_guji_cv.clustering.extractor import strip_long_rule
    cell = 80
    ink = np.zeros((5 * cell, 120), dtype=bool)
    for k in range(5):
        ink[k * cell + 10:k * cell + 70, 40:100] = True      # 字
    ink[:, 5:9] = True                                        # 贯穿的界行
    ink[2 * cell + 20:2 * cell + 30, 10:16] = True            # 「氵」两点：离线 1px，与线并成一段
    ink[2 * cell + 45:2 * cell + 55, 10:16] = True
    patch = np.where(ink[2 * cell:3 * cell], 0, 255).astype(np.uint8)
    edges = (6.0, 100.0)                                      # 半格小字贴着列缘，字缘量进了线里
    assert (strip_long_rule(patch, ink, 2 * cell, 2 * cell, 3 * cell, ink_edges=edges) == patch).all()
    out = strip_long_rule(patch, ink, 2 * cell, 2 * cell, 3 * cell, ink_edges=edges, through=True)
    assert (out[:, 5:9] == 255).all()
    assert (out[20:30, 10:16] == 0).all() and (out[45:55, 10:16] == 0).all()
    assert (out[10:70, 40:100] == 0).all()


# ── 半格框线（SJ r6，2026-11-03）：内框细线离框约 0.2 格、在两行之间断开 ─────────────
def _half(line_y=None, top_stroke=False):
    p = np.full((140, 80), 255, np.uint8)
    p[50:110, 30:44] = 0                      # 小字
    if line_y is not None:
        p[line_y:line_y + 4, 2:78] = 0        # 框线横贯半格
    if top_stroke:
        p[30:34, 4:76] = 0                    # 小字的长顶横，跟字隔着白
    return p


def test_half_line_on_page_line_position_is_stripped():
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = _half(line_y=24)
    out = strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((26.0, 4.0),))
    assert (out[:30] == 255).all() and (out[50:110] == p[50:110]).all()
    flip = strip_jiazhu_half_line(p[::-1], 140.0, CELL_H, bottom=True, line_ys=((140 - 26.0, 4.0),))
    assert (flip[::-1][:30] == 255).all()


def test_half_line_needs_page_line_position():
    """并排小字的长顶横离框也这么近：不在全页线位上（或这页没有线位）不剥。"""
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = _half(top_stroke=True)
    assert (strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False) == p).all()
    assert (strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((12.0, 4.0),)) == p).all()


def test_half_line_keeps_lone_stroke_char():
    """线下没字（只有一横的「一」）不剥。"""
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = np.full((140, 80), 255, np.uint8)
    p[24:28, 2:78] = 0
    assert (strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((26.0, 4.0),)) == p).all()


def test_half_line_keeps_brush_top_stroke():
    """「百」「而」的顶横横贯半格、又对上线位：与字身重叠、宽度相当、有粗度，不剥。"""
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = np.full((140, 80), 255, np.uint8)
    p[50:110, 18:62] = 0
    p[24:28, 8:72] = 0
    p[20:30, 58:72] = 0
    assert strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((26.0, 4.0),)) is p


def test_long_rule_through_strips_frame_touching_stroke():
    """外侧竖框跟字的捺脚碰上、连成一段太宽（02:32:1:3a「誕」）：只抹贴外沿的线列。"""
    from open_guji_cv.clustering.extractor import strip_long_rule
    p = np.full((120, 100), 255, np.uint8)
    p[20:100, 4:12] = 0                      # 字的左偏旁（言）
    p[20:100, 20:30] = 0                     # 字的右半
    p[90:94, 20:96] = 0                      # 捺脚一直伸到线上
    strip = np.zeros((400, 100), dtype=bool)
    strip[:, 94:97] = True                   # 竖框贯穿整列
    p[:, 94:97] = 0
    strip[140:220] |= p[20:100] < 128
    out = strip_long_rule(p, strip, 120, 140.0, 240.0, through=True)
    assert (out[:, 94:97] == 255).all()
    assert (out[20:100, 20:30] == 0).all()


def test_half_line_strips_thick_even_pieces_with_gap():
    """稍粗的框线磨断成两截、粗细匀、离字身有一段白（后汉书 22:112 列首）：最宽一截也有大半字宽，仍是框线，照剥。"""
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = np.full((140, 80), 255, np.uint8)
    p[50:110, 18:62] = 0
    p[22:28, 4:52] = 0
    p[22:28, 56:78] = 0
    out = strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((25.0, 6.0),))
    assert (out[:30] == 255).all() and (out[50:110] == p[50:110]).all()


def test_half_line_keeps_even_stroke_joined_to_char():
    """粗细匀的顶横有竖笔穿过、接着字身（全上古文 020:49:6「百」）：字的一笔，不剥。"""
    from open_guji_cv.clustering.extractor import strip_jiazhu_half_line
    p = np.full((140, 80), 255, np.uint8)
    p[50:110, 18:62] = 0
    p[24:28, 2:78] = 0
    p[14:50, 30:46] = 0
    assert (strip_jiazhu_half_line(p, 0.0, CELL_H, bottom=False, line_ys=((26.0, 4.0),)) == p).all()


def test_half_line_compares_with_own_side_of_wide_gutter():
    """没按半格分开的双行小字「一兩」（康熙 03:14:7）：「兩」的顶横只跟「兩」比，不跟左边的「一」合起来比。"""
    from open_guji_cv.clustering.extractor import _line_is_stroke
    ink = np.zeros((100, 190), bool)
    line = np.zeros_like(ink)
    line[14:18, 114:180] = True
    line[10:18, 168:178] = True               # 收笔鼓包
    ink[24:80, 119:176] = True                # 「兩」的字身
    ink[40:46, 6:90] = True                   # 「一」
    ink |= line
    assert _line_is_stroke(ink, line, 92.0)


# ── Step3 认下的夹注格、图块上量不出中缝（康熙 05 末行，2026-12-31）─────────────
def _kx_tail_column(jz: bool):
    """24 格列的末格：右「玉」左「之」，底横离版框约 0.4 格、并起来够满宽。返回末格 a 半（或整格）的下沿。"""
    from open_guji_cv.clustering.extractor import CharExtractor
    from open_guji_cv.steps.cell_shrink_params import STRATEGY
    n, ch, w = 6, 100, 200
    img = np.full((n * ch + 20, w), 255, np.uint8)
    for k in range(n):
        y = k * ch
        for x in (15, 110):                              # 两行小字：竖笔＋上中下三横
            img[y + 12:y + 46, x + 32:x + 40] = 0
            for d in (12, 32, 60):
                img[y + d:y + d + 5, x:x + 80] = 0
    cells = []
    for k in range(n):
        d = {"index": k, "y_top": k * ch, "y_bottom": (k + 1) * ch, "type": "char", "is_punct": False}
        if jz:
            d.update(jiazhu_cx=100.0, jiazhu_subs=["a", "b"], jiazhu_tail_a=False)
        cells.append(d)
    grid = {"image_size": [w, img.shape[0]], "chars_per_line": n,
            "grid": {"shear": 0.0, "period": w, "cell_h": ch, "head_raise_rows": 0, "frame_top": 0, "frame_bottom": n * ch,
                     "jiazhu_authority": "step3", "frame_bar_strategy": "side_gap", "end_dash_row": True, "frame_band_dense": True,
                     "frame_line_tail_all": True, "tail_one_abs": True},
            "columns": [{"index": 1, "left_x": 0, "right_x": w, "cell_left_x": 0, "cell_right_x": w, "cells": cells}]}
    got = [i for i, _ in CharExtractor(padding_ratio=0.08, strategy=STRATEGY, frame_guard=True).extract_page(img, grid, "t", "1") if i.idx == n - 1]
    return max(i.bbox[3] for i in got), (n - 1) * ch


def test_step3_jiazhu_tail_keeps_bottom_strokes_far_from_frame(monkeypatch):
    from open_guji_cv.clustering import extractor as E
    monkeypatch.setattr(E, "_jiazhu_gap_center", lambda *_a, **_k: None)      # 图块上量不出中缝
    bottom, top = _kx_tail_column(jz=True)
    assert bottom >= top + 64                            # 底横（行 60–64）还在
    monkeypatch.setattr(E, "FRAME_LINE_JZ_STEP3_REACH", 1e9)
    assert _kx_tail_column(jz=True)[0] < top + 60        # 不限远近时底横被当框线剥掉（本条要防的事）
