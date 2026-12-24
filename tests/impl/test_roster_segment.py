# -*- coding: utf-8 -*-
"""职名页分支（overview#450，S4）：`impl/keben/roster_segment` + `row_segment.roster_pages` +
闸3 豁免 + Step4 逐框裁。合成数据，不读任何真书。

合成字照 cv-debug-method §七：**用笔画画，不画实心块**——几条 5～8px 的横竖笔，
上下结构的字（思、吉）中间留白，这样「并碎块」那一步才真被测到。
"""

from __future__ import annotations

import pytest
import numpy as np

import open_guji_cv.steps  # noqa: F401  —— 注册 Step / 产物种类
from helpers import make_book, run_keben_chain
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.impl.keben.roster_segment import (RosterItem, grid_slots, prepare, segment_roster_column,
                                               segment_roster_page)

W = 180          # 列图宽
EM = 110         # 大字字身


def _glyph(img, y, x, size, *, split=False, stroke=7):
    """在 (y, x) 画一个 size×size 的笔画字：外框两竖 + 三横；split=True 时上下两半中间留白。"""
    s = size
    if split:                                   # 上下结构：上半「十」、下半「口」，中间 12% 留白
        h1 = int(0.44 * s)
        img[y:y + stroke, x:x + s] = 0
        img[y:y + h1, x + s // 2 - stroke // 2:x + s // 2 + stroke // 2 + 1] = 0
        y2 = y + int(0.56 * s)
        img[y2:y + s, x:x + stroke] = 0
        img[y2:y + s, x + s - stroke:x + s] = 0
        img[y2:y2 + stroke, x:x + s] = 0
        img[y + s - stroke:y + s, x:x + s] = 0
        return
    img[y:y + s, x:x + stroke] = 0
    img[y:y + s, x + s - stroke:x + s] = 0
    for t in (0, s // 2, s - stroke):
        img[y + t:y + t + stroke, x:x + s] = 0


def _column(h=2400):
    return np.full((h, W), 255, np.uint8)


def _roster_column():
    """官衔 4 字匀开（第 3 字上下结构）+ 偏右小「臣」+ 两字人名贴底。返回 (图, 读序里每字的 y)。"""
    g = _column()
    ys = [100, 560, 1020, 1480]
    for i, y in enumerate(ys):
        _glyph(g, y, 35, EM, split=(i == 2))
    _glyph(g, 1610, 110, 50, stroke=5)          # 臣：小、偏右、紧贴官衔末字下方
    _glyph(g, 1700, 35, EM)
    _glyph(g, 2150, 35, EM)
    return g, ys + [1610, 1700, 2150]


def _seg_one(g):
    ink, width = prepare(g, (10.0, W - 10.0))
    return segment_roster_column(ink, EM)


def test_spread_title_small_chen_and_name_counted_one_per_glyph():
    g, ys = _roster_column()
    rc = _seg_one(g)
    assert [it.kind for it in rc.items] == ["char"] * 7
    assert [it.y0 for it in rc.items] == ys                 # 读序 = 自上而下，上下结构字没被拆成两个
    chen = rc.items[4]
    assert chen.x0 > W / 2 and chen.x1 - chen.x0 < EM / 2   # 「臣」偏右的小框
    assert "roster_dense_guess" not in rc.flags


def test_double_line_small_text_reads_right_line_then_left_line():
    g = _column()
    _glyph(g, 100, 35, EM)                                  # 一个大字起头
    for k in range(4):                                      # 雙行：右行 4 字、左行 3 字，相位错开半字
        _glyph(g, 300 + k * 60, 100, 50, stroke=5)
    for k in range(3):
        _glyph(g, 330 + k * 60, 25, 50, stroke=5)
    _glyph(g, 700, 35, EM)
    rc = _seg_one(g)
    kinds = [it.kind for it in rc.items]
    assert kinds == ["char"] + ["jiazhu_a"] * 4 + ["jiazhu_b"] * 3 + ["char"]
    a = [it for it in rc.items if it.kind == "jiazhu_a"]
    b = [it for it in rc.items if it.kind == "jiazhu_b"]
    assert all(it.x0 > W / 2 - 10 for it in a) and all(it.x1 < W / 2 + 10 for it in b)
    assert [it.y0 for it in a] == sorted(it.y0 for it in a)
    assert "roster_jiazhu" in rc.flags


def test_compressed_run_keeps_flat_glyphs_apart():
    """压扁密排：8 个扁字（高 ≈ 0.55 宽）各隔 4px——不许两两并成「方字」。"""
    g = _column()
    y = 100
    for _ in range(8):
        g[y:y + 6, 35:145] = 0                              # 扁字：两横一竖
        g[y + 54:y + 60, 35:145] = 0
        g[y:y + 60, 87:94] = 0
        y += 64
    rc = _seg_one(g)
    assert len(rc.items) == 8


def test_touching_full_size_glyphs_are_split_without_guess_flag():
    g = _column()
    _glyph(g, 100, 35, EM)
    _glyph(g, 100 + EM, 35, EM)                              # 两个正常字号的方字物理粘连（两字人名常见）
    rc = _seg_one(g)
    assert len(rc.items) == 2
    assert "roster_dense_guess" not in rc.flags


def test_touching_flat_glyphs_are_flagged_as_guess():
    g = _column()
    _glyph(g, 100, 35, EM)                                   # 先有孤立大字，em 才量得准
    _glyph(g, 400, 35, EM)
    y = 700
    for _ in range(3):                                       # 三个压扁字（高 ≈ 0.55 宽）上下粘连，无墨谷
        g[y:y + 7, 35:145] = 0
        g[y + 28:y + 34, 35:145] = 0
        g[y:y + 60, 35:42] = 0
        g[y:y + 60, 138:145] = 0
        y += 60
    rc = _seg_one(g)
    assert "roster_dense_guess" in rc.flags


def test_page_level_em_from_isolated_big_glyphs():
    g, _ = _roster_column()
    out = segment_roster_page([(g, (10.0, W - 10.0)), (g.copy(), (10.0, W - 10.0))])
    assert len(out) == 2 and all(len(rc.items) == 7 for rc in out)
    assert abs(out[0].em - EM) < 0.1 * EM


# ── Step3 分支 / 闸3 / Step4 ──────────────────────────────────────────────

def _chain(tmp_path, monkeypatch, roster: bool, through: str, grid: bool = False):
    params = {"row_segment": {"roster_pages": ["1"], **({"roster_grid_slots": True} if grid else {})}} if roster else {}
    book = make_book(expected_cols=4, chars_per_line=21, params=params)
    # synth_page 的 col_n_chars 按界行 x 从左往右数；Step2 起列号从右往左（1 = 最右）
    return run_keben_chain(tmp_path, monkeypatch, book=book, through=through, h=2000,
                           n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_roster_branch_off_by_default_keeps_fixed_slot_dp(tmp_path, monkeypatch):
    _, out = _chain(tmp_path, monkeypatch, roster=False, through="row_segment")
    assert all("roster" not in cc.flags for cc in out["cells"].columns)
    assert {cc.n_body_slots for cc in out["cells"].columns if cc.ok} <= {20, 21}


def test_roster_branch_counts_actual_glyphs_and_gate_does_not_reject(tmp_path, monkeypatch):
    _, out = _chain(tmp_path, monkeypatch, roster=True, through="row_segment_gate")
    cols = {cc.col: cc for cc in out["cells"].columns}
    assert {c: cc.n_body_slots for c, cc in cols.items()} == {1: 3, 2: 7, 3: 12, 4: 5}  # 合成块无墨谷之外的结构，一块一字
    assert all(cc.ok and "roster" in cc.flags and cc.boundaries == [] for cc in cols.values())
    assert all([c.pos for c in cc.cells] == list(range(1, cc.n_body_slots + 1))
               for cc in cols.values())
    gm = out["row_segment_gate_manifest"]
    assert gm.admitted and all(c.admitted and not c.reject for c in gm.columns)


def test_roster_cells_are_cropped_by_their_own_box_in_step4(tmp_path, monkeypatch):
    _, out = _chain(tmp_path, monkeypatch, roster=True, through="cell_shrink")
    cells = {cc.col: cc for cc in out["cells"].columns}
    for col in out["char_index"].columns:
        cc = cells[col.col]
        assert col.n_instances == cc.n_body_slots
        for ch, cell in zip(sorted(col.chars, key=lambda c: c.pos), sorted(cc.cells, key=lambda c: c.pos)):
            x0, y0, x1, y1 = ch.bbox_col
            assert x0 <= cell.x0 and x1 >= cell.x1 and y0 <= cell.y0 and y1 >= cell.y1
            assert (y1 - y0) < 1.5 * (cell.y1 - cell.y0) + 10   # 没被扩成满格/邻字
            assert ch.patch_key and "lost_patch" not in ch.flags


def test_gate_flags_dense_guess_and_skips_slot_count_for_roster_columns(tmp_path):
    from helpers import make_ctx, make_gate1
    ctx = make_ctx(tmp_path, make_book(expected_cols=2))
    ctx.store.write(ctx.book.id, "border_detect_gate", "p0001",
                    {"border_detect_gate_manifest": make_gate1(1, n_cols=2, expected_cols=2)})
    cell = CellRec(slot=1, pos=1, y0=0, y1=50, x0=0, x1=50, kind="char", order=0)
    cells = PageCells(page=1, period=60.0, ref_w=100.0, columns=[
        ColumnCells(col=1, ok=True, n_body_slots=1, cells=[cell], flags=["roster"]),
        ColumnCells(col=2, ok=True, n_body_slots=1, cells=[cell],
                    flags=["roster", "roster_dense_guess"]),
    ])
    ctx.store.write(ctx.book.id, "row_segment", "p0001", {"cells": cells})
    gm = STEPS["row_segment_gate"].run_page(ctx, 1)["row_segment_gate_manifest"]
    assert all(c.admitted for c in gm.columns)
    assert not gm.columns[0].flags
    assert any(f.startswith("roster_dense_guess") for f in gm.columns[1].flags)


def test_gate_flags_layout_cuts_stale_columns_without_blocking(tmp_path):
    """格位表配了 cuts 却没套上（layout_cuts_stale）：闸给列旗待人核，但不拦（12-22 全唐文 001 p51:5 丢「聖」后加）。"""
    from helpers import make_ctx, make_gate1
    ctx = make_ctx(tmp_path, make_book(expected_cols=2))
    ctx.store.write(ctx.book.id, "border_detect_gate", "p0001",
                    {"border_detect_gate_manifest": make_gate1(1, n_cols=2, expected_cols=2)})
    cell = [CellRec(slot=k, pos=k, y0=60 * k, y1=60 * k + 50, x0=0, x1=50, kind="char", order=k) for k in range(1, 22)]
    cells = PageCells(page=1, period=60.0, ref_w=100.0, columns=[
        ColumnCells(col=1, ok=True, n_body_slots=21, cells=cell, flags=["layout_cuts：格线按表"]),
        ColumnCells(col=2, ok=True, n_body_slots=21, cells=cell,
                    flags=["layout_cuts_stale：表的格线与列图高或格号对不上，没套"]),
    ])
    ctx.store.write(ctx.book.id, "row_segment", "p0001", {"cells": cells})
    gm = STEPS["row_segment_gate"].run_page(ctx, 1)["row_segment_gate_manifest"]
    assert all(c.admitted for c in gm.columns)
    assert not gm.columns[0].flags
    assert any(f.startswith("layout_cuts_stale") for f in gm.columns[1].flags)


def test_isolated_speck_between_spread_glyphs_is_dropped_but_chen_is_kept():
    g, ys = _roster_column()
    g[1300:1312, 70:110] = 0                                # 两字之间一条孤立短划（40×12）
    rc = _seg_one(g)
    assert [it.y0 for it in rc.items] == ys                 # 短划丢了，「臣」还在


def test_phase_aligned_double_line_rows_become_jiazhu_pairs():
    """雙行两行逐行对齐（vol01 p89）：每条横带里左右各一个小方字，带不比一字高。"""
    g = _column()
    _glyph(g, 100, 35, EM)
    for k in range(5):
        _glyph(g, 300 + k * 70, 100, 52, stroke=5)
        _glyph(g, 300 + k * 70, 25, 52, stroke=5)
    _glyph(g, 750, 35, EM)
    rc = _seg_one(g)
    assert [it.kind for it in rc.items] == ["char"] + ["jiazhu_a"] * 5 + ["jiazhu_b"] * 5 + ["char"]


def test_lone_pair_row_between_split_tall_bands_joins_double_line():
    """大字雙行两行相位错开（vol01 p87 c9「士武」「文英」）：高带之间夹一条左右各一字的矮带，整段一起分栏，
    不把这两字切成一格。"""
    g = _column()
    for y in (300, 365):                                     # 高带：右行两字、左行错开半字
        _glyph(g, y, 100, 60, stroke=5)
        _glyph(g, y + 30, 25, 60, stroke=5)
    _glyph(g, 470, 100, 60, stroke=5)                        # 矮带：左右各一字、逐行对齐
    _glyph(g, 470, 25, 60, stroke=5)
    for y in (545, 610):
        _glyph(g, y, 100, 60, stroke=5)
        _glyph(g, y + 30, 25, 60, stroke=5)
    rc = _seg_one(g)
    assert [it.kind for it in rc.items] == ["jiazhu_a"] * 5 + ["jiazhu_b"] * 5
    assert all(it.x1 - it.x0 < 80 for it in rc.items)       # 没有横跨两行的框


def test_lone_right_char_before_double_line_is_jiazhu_a():
    """雙行段开头右行单独一个字（左行晚半个字起，vol01 p88 c5/c6/c1 的「太」「太」「經」）：窄、靠右、下面紧接雙行，
    就是右行第一字（jiazhu_a），不是正文。占满列宽的正文字不动。"""
    g = _column()
    _glyph(g, 100, 100, 52, stroke=5)                        # 右行单字，左边空
    for k in range(1, 4):
        _glyph(g, 100 + k * 65, 100, 52, stroke=5)
    for k in range(3):
        _glyph(g, 195 + k * 65, 25, 52, stroke=5)
    rc = _seg_one(g)
    assert [it.kind for it in rc.items] == ["jiazhu_a"] * 4 + ["jiazhu_b"] * 3
    g2 = _column()
    _glyph(g2, 100, 35, EM)                                  # 满宽正文字起头：仍是正文
    for k in range(4):
        _glyph(g2, 300 + k * 60, 100, 50, stroke=5)
    for k in range(3):
        _glyph(g2, 330 + k * 60, 25, 50, stroke=5)
    assert _seg_one(g2).items[0].kind == "char"


def test_whole_run_split_rejected_when_it_cracks_glyphs_into_flat_halves(monkeypatch):
    """整段雙行分栏把侧栏里的字劈成扁块（全唐文 001 p35 c6 左行 28 字切成 46 格）时，整段不认，回逐带处理。"""
    from open_guji_cv.impl.keben import roster_segment as rs
    g = _column()
    _glyph(g, 100, 100, 52, stroke=5)
    for k in range(1, 4):
        _glyph(g, 100 + k * 65, 100, 52, stroke=5)
    for k in range(3):
        _glyph(g, 195 + k * 65, 25, 52, stroke=5)
    ink, _w = prepare(g, (10.0, W - 10.0))
    flat = [rs.RosterItem(100 + 30 * i, 20, 100 + 30 * i + 25, 90) for i in range(6)]   # 高 25 < 0.6×宽 70
    assert rs._flat_count(flat) == 6
    assert rs._lr_items(ink, 90, 700, EM, None) is not None            # 真实分栏：认
    real = rs._lr_sides
    monkeypatch.setattr(rs, "_lr_sides", lambda m, y0, y1, *a, **k:
                        (list(flat), list(flat)) if (y0, y1) == (90, 700) else real(m, y0, y1, *a, **k))
    assert rs._lr_items(ink, 90, 700, EM, None) is None                 # 全是扁块：不认


def test_single_left_right_radical_glyph_is_not_taken_as_double_line():
    g = _column()
    for k in range(4):                                       # 四个「林」式左右结构字，各自窄偏旁、字间拉开
        y = 100 + k * 300
        for x in (35, 95):
            g[y:y + EM, x:x + 7] = 0
            g[y + 20:y + 27, x - 15:x + 30] = 0
    rc = _seg_one(g)
    assert len(rc.items) == 4 and all(it.kind == "char" for it in rc.items)


# ── 字形库参与切分（impl/keben/roster_glyph，2026-10-07）─────────────────────────

def _shape(kind: str, size: int = 100, stroke: int = 8) -> np.ndarray:
    """两种区分度高的笔画字：A =「目」型（框 + 三横），B =「十」叉型（一竖一横 + 两斜撇）。"""
    g = np.zeros((size, size), bool)
    if kind == "A":
        g[:, :stroke] = g[:, -stroke:] = True
        for t in (0, size // 3, 2 * size // 3, size - stroke):
            g[t:t + stroke, :] = True
    else:
        g[:, size // 2 - stroke // 2:size // 2 + stroke // 2] = True
        g[size // 3:size // 3 + stroke, :] = True
        for k in range(size):
            g[k, max(0, k - stroke // 2):k + stroke // 2] = True
            g[k, max(0, size - 1 - k - stroke // 2):size - 1 - k + stroke // 2] = True
    return g


def _scorer():
    import io
    from PIL import Image as _I
    from open_guji_cv.impl.keben.roster_glyph import GlyphScorer
    rows = []
    for ch in "AB":
        for k in range(3):
            im = np.full((256, 256), 255, np.uint8)
            m = _shape(ch, 150 + 10 * k)
            im[40:40 + m.shape[0], 40:40 + m.shape[1]][m] = 0
            buf = io.BytesIO()
            _I.fromarray(im).save(buf, format="PNG")
            rows.append((ch, buf.getvalue()))
    return GlyphScorer.from_rows(rows)


def _squash(m: np.ndarray, h: int) -> np.ndarray:
    from PIL import Image as _I
    return np.asarray(_I.fromarray(m.astype(np.uint8) * 255).resize((m.shape[1], h))) > 127


def test_glyph_dp_splits_two_squashed_touching_glyphs():
    from open_guji_cv.impl.keben.roster_glyph import glyph_dp
    ink = np.zeros((400, 120), bool)
    a, b = _squash(_shape("A"), 55), _squash(_shape("B"), 55)
    ink[100:155, 10:110] = a                                  # 两个压扁字上下紧贴（没有白行）
    ink[155:210, 10:110] |= b
    segs = glyph_dp(ink, 100, 210, 10, 110, _scorer())
    assert [s[2] for s in segs] == ["A", "B"]
    assert abs(segs[0][1] - 155) <= 6


def test_page_glyph_refine_only_touches_merged_compressed_runs():
    """一页两列：第 1 列官衔是 4 对压扁合字（几何会当成 4 个字），第 2 列正常字号拉开。
    给了字形库才把第 1 列拆成 8 字；第 2 列不动。「臣」行在两列同一高度。"""
    def col(merged: bool) -> np.ndarray:
        g = np.full((1600, W), 255, np.uint8)
        y = 60
        for _ in range(4):
            if merged:
                g[y:y + 60, 35:145][_squash(_shape("A", 110), 60)] = 0
                g[y + 60:y + 120, 35:145][_squash(_shape("B", 110), 60)] = 0
                y += 130
            else:
                g[y:y + 110, 35:145][_shape("A", 110)] = 0
                y += 160
        _glyph(g, 1180, 110, 50, stroke=5)                     # 臣
        _glyph(g, 1300, 35, EM)                                # 人名
        return g
    cols = [(col(True), (10.0, W - 10.0)), (col(False), (10.0, W - 10.0)),
            (col(False), (10.0, W - 10.0))]
    plain = segment_roster_page(cols)
    refined = segment_roster_page(cols, scorer=_scorer())
    assert len(refined[0].items) == len(plain[0].items) + 4
    assert "roster_glyph_refined" in refined[0].flags
    assert [len(r.items) for r in refined[1:]] == [len(r.items) for r in plain[1:]]
    assert [it.glyph for it in refined[0].items[:8]] == list("AB" * 4)


def test_roster_glyph_switch_off_keeps_params_unchanged():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    off = RowSegmentParams(cut_judge="rule")
    assert off.roster_glyph_db == "" and off.roster_glyph_fingerprint == ""
    on = RowSegmentParams(cut_judge="rule", roster_glyph_refine=True, roster_glyph_db="/no/such.db")
    assert on.roster_glyph_fingerprint == "nodb"


def _xieben_column(chen_y):
    """写本职名列：官衔 3 字 + 偏右小「臣」（上缘在 chen_y）+ 两字人名；「臣」上贴官衔末字、下贴人名首字。"""
    g = _column()
    for y in (100, 560, chen_y - 90):
        _glyph(g, y, 20, 100)
    _glyph(g, chen_y, 124, 44, stroke=5)        # 偏右，与官衔末字 y 重叠 10px，离人名首字 4px
    _glyph(g, chen_y + 48, 20, 100)
    _glyph(g, chen_y + 400, 20, 100)
    return g


def test_xieben_chen_stuck_to_neighbours_split_by_page_chen_row():
    """写本（史記文淵閣本）「臣」斜贴邻字：一带里粘着官衔末字和人名首字，按全页臣行拆成三字。"""
    cols = [(_roster_column()[0], (10.0, W - 10.0)) for _ in range(2)]   # 两列「臣」自成一带，量出臣行 1610
    cols.append((_xieben_column(1620), (10.0, W - 10.0)))
    rc = segment_roster_page(cols)[2]
    assert len(rc.items) == 6 and all(it.kind == "char" for it in rc.items)
    chen = rc.items[3]
    assert chen.y0 == 1620 and chen.x0 > W / 2


def test_xieben_chen_not_split_without_page_chen_row():
    """单列（量不出全页臣行）不拆：偏右小字只在臣行附近才认，免得把雙行右行、「阝」这类当「臣」。"""
    rc = _seg_one(_xieben_column(1620))
    assert len(rc.items) < 6


def test_frame_bar_residue_at_column_end_dropped():
    """列端扁块（写本框线断续残段，整行横跨判不出）不当字；列中间的「一」照留。"""
    g, ys = _roster_column()
    g[3:15, 40:110] = 0                         # 列首残段：12px 高、70px 宽
    g[1300:1308, 40:140] = 0                    # 列中「一」
    rc = _seg_one(g)
    assert len(rc.items) == 8 and rc.items[0].y0 == ys[0]


# ── 按列的职名列 roster_cols（2026-11-19，《脉经》卷端「臣林億等類次」列）────────────────

def test_page_kinds_roster_cols_loads_maps_and_validates():
    import pytest
    from open_guji_cv.core import page_kinds as PK
    pk = PK.load_page_kinds({"roster_cols": {37: [2], "11": "2"}})
    assert pk == {"roster_cols": {11: [2], 37: [2]}}
    b = make_book(page_kinds={"roster_cols": {11: [2]}})
    assert b.params["row_segment"]["roster_cols"] == {11: [2]}
    assert PK.table_cols_from_params(b.params, PK.ROSTER_COLS) == {11: [2]}
    assert PK.kinds_from_params(b.params) == {}
    with pytest.raises(ValueError, match="二者选一"):
        PK.load_page_kinds({"roster": ["10-12"], "roster_cols": {11: [2]}})
    with pytest.raises(ValueError, match="一列只能是一种"):
        PK.load_page_kinds({"table_cols": {11: [1, 2]}, "roster_cols": {11: [2]}})
    PK.load_page_kinds({"table_cols": {11: [1]}, "roster_cols": {11: [2]}})        # 同页不同列可以
    with pytest.raises(ValueError, match="roster_cols.*从 1 起"):
        PK.load_page_kinds({"roster_cols": {11: [0]}})
    with pytest.raises(ValueError, match="两处都写了"):
        make_book(page_kinds={"roster_cols": {11: [2]}}, params={"row_segment": {"roster_cols": {11: [3]}}})


def test_roster_cols_off_keeps_params_dump_unchanged():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    assert "roster_cols" not in RowSegmentParams(cut_judge="rule").model_dump()


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_roster_cols_only_named_column_takes_roster_branch(tmp_path, monkeypatch):
    book = make_book(expected_cols=4, chars_per_line=21, page_kinds={"roster_cols": {1: [2]}})
    _, out = run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment_gate", h=2000,
                             n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})
    cols = {cc.col: cc for cc in out["cells"].columns}
    assert "roster" in cols[2].flags and cols[2].n_body_slots == 7 and cols[2].boundaries == []
    assert [c.pos for c in cols[2].cells] == list(range(1, 8))
    assert all("roster" not in cols[c].flags and cols[c].n_body_slots in (20, 21) for c in (1, 3, 4))
    gm = out["row_segment_gate_manifest"]
    assert {c.col for c in gm.columns if c.admitted} >= {2}


def test_chen_fallback_refines_lone_column_without_chen_row():
    """单列职名、量不出「臣」行（没有偏右小字）：缺省不按字形库重切；chen_fallback 把整列当官衔区重切。"""
    g = np.full((1600, W), 255, np.uint8)
    y = 60
    for _ in range(3):
        g[y:y + 60, 35:145][_squash(_shape("A", 110), 60)] = 0
        g[y + 60:y + 120, 35:145][_squash(_shape("B", 110), 60)] = 0
        y += 130
    for _ in range(6):
        g[y:y + 110, 35:145][_shape("A", 110)] = 0
        y += 160
    cols = [(g, (10.0, W - 10.0))]
    plain = segment_roster_page(cols, scorer=_scorer())
    fb = segment_roster_page(cols, scorer=_scorer(), chen_fallback=True)
    assert "roster_glyph_refined" not in plain[0].flags
    assert "roster_glyph_refined" in fb[0].flags
    assert len(fb[0].items) == len(plain[0].items) + 3
    assert [it.glyph for it in fb[0].items[:6]] == list("AB" * 3)


# ── 按格网位置编号（roster_grid_slots，Sheldon 2026-11-19）────────────────────

def _it(y0, y1, kind="char"):
    x0, x1 = {"char": (10, 90), "jiazhu_a": (50, 90), "jiazhu_b": (10, 48)}[kind]
    return RosterItem(y0, x0, y1, x1, kind)


def test_grid_slots_spread_title_counts_leading_and_inner_blanks():
    # 21 格、格高 100：字距拉开的官衔（字心 250、650、1050）＋臣＋两字人名贴底
    items = [_it(210, 290), _it(610, 690), _it(1010, 1090), _it(1810, 1880), _it(1910, 1990), _it(2010, 2090)]
    assert grid_slots(items, 0, 2100, 21) == ([3, 7, 11, 19, 20, 21], False)


def test_grid_slots_crowded_cell_shifts_down_and_stays_inside_grid():
    # 两字挤进同一格往后顺延；挤到列尾超出 21 格的从尾往回收空号
    items = [_it(10, 60), _it(60, 95), _it(1910, 1960), _it(1960, 2000), _it(2040, 2080), _it(2080, 2099)]
    slots, over = grid_slots(items, 0, 2100, 21)
    assert not over and slots == [1, 2, 18, 19, 20, 21]


def test_grid_slots_more_glyphs_than_cells_overflow():
    items = [_it(20 + 70 * k, 80 + 70 * k) for k in range(30)]
    slots, over = grid_slots(items, 0, 2100, 21)
    assert over and slots == list(range(1, 31))


def test_grid_slots_dense_double_line_uses_run_pitch_and_left_line_offset():
    # 雙行小字字距 70（比格高 100 密）：右行 8 字、空一字、再 2 字；左行比右行低一字起
    a = [_it(120 + 70 * k, 180 + 70 * k, "jiazhu_a") for k in list(range(8)) + [9, 10]]
    b = [_it(190 + 70 * k, 250 + 70 * k, "jiazhu_b") for k in range(9)]
    items = a + b + [_it(1300, 1390)]
    slots, over = grid_slots(items, 0, 2100, 21)
    assert slots[:10] == [2, 3, 4, 5, 6, 7, 8, 9, 11, 12]        # 段首字心 150 在第 2 格；空一字距加 2
    assert slots[10:19] == list(range(3, 12))                     # 左行从 3 起（比右行低一字）
    assert slots[19] == 14 and not over                           # 大字字心 1345 在第 14 格，不与雙行段共号


def test_grid_slots_one_per_cell_double_line_follows_grid_and_interleaved_order():
    # 一格一字的雙行（字距≈格高）按格网；人裁整列格 a/b 交错排也一样
    a = [_it(110 + 100 * k, 190 + 100 * k, "jiazhu_a") for k in range(4)]
    b = [_it(210 + 100 * k, 290 + 100 * k, "jiazhu_b") for k in range(4)]
    seq = grid_slots(a + b, 0, 2100, 21)[0]
    inter = [x for pair in zip(a, b) for x in pair]
    assert seq == [2, 3, 4, 5, 3, 4, 5, 6]
    assert grid_slots(inter, 0, 2100, 21)[0] == [2, 3, 3, 4, 4, 5, 5, 6]


def test_roster_grid_slots_param_numbers_by_grid(tmp_path, monkeypatch):
    _, off = _chain(tmp_path / "off", monkeypatch, roster=True, through="row_segment")
    _, on = _chain(tmp_path / "on", monkeypatch, roster=True, through="row_segment", grid=True)
    for a, b in zip(off["cells"].columns, on["cells"].columns):
        assert [(c.y0, c.y1) for c in a.cells] == [(c.y0, c.y1) for c in b.cells]   # 切法不变，只改号
        assert [c.pos for c in b.cells] == sorted({c.pos for c in b.cells}) and b.n_body_slots == 21
        assert all(c.slot == c.pos for c in b.cells)
    assert any([c.pos for c in a.cells] != [c.pos for c in b.cells]
               for a, b in zip(off["cells"].columns, on["cells"].columns))


def test_grid_slots_double_line_common_gap_inside_run_is_closed():
    # 一段雙行里两行在同一处都隔一字距（vol01 p87 c9 保／士 与 武／文）：段内不留两行同空的号，读序才不会在那里断段
    a = [_it(120 + 70 * k, 180 + 70 * k, "jiazhu_a") for k in [0, 1, 2, 4, 5]]
    b = [_it(190 + 70 * k, 250 + 70 * k, "jiazhu_b") for k in [0, 1, 3, 4]]
    slots, _ = grid_slots(a + b, 0, 2100, 21)
    sa, sb = slots[:5], slots[5:]
    span = set(range(min(slots), max(slots) + 1))
    assert span == set(sa) | set(sb)                             # 没有两行同空的号
    assert sa == [2, 3, 4, 5, 6] and sb == [3, 4, 5, 6]


def test_grid_slots_second_dense_run_keeps_gap_after_first():
    # Step3 分成两段的密雙行（a…b…a…b，vol01 p88 c2）：两段之间空一字距，第二段从隔一个号起
    a1 = [_it(120 + 70 * k, 180 + 70 * k, "jiazhu_a") for k in range(4)]
    b1 = [_it(190 + 70 * k, 250 + 70 * k, "jiazhu_b") for k in range(3)]
    a2 = [_it(470 + 70 * k, 530 + 70 * k, "jiazhu_a") for k in range(3)]
    b2 = [_it(470 + 70 * k, 530 + 70 * k, "jiazhu_b") for k in range(3)]
    slots, _ = grid_slots(a1 + b1 + a2 + b2, 0, 2100, 21)
    assert slots[:7] == [2, 3, 4, 5, 3, 4, 5]
    assert slots[7:] == [7, 8, 9, 7, 8, 9]                       # 第 6 号两行都空＝两段之间


# ── 「二」「三」的横画不拆成多格（全上古文目录页「西漢文紀二十四卷」，2026-12-23）────────────
def _bar(g, y, w=90, h=9, x=45):
    g[y:y + h, x:x + w] = 0


def _col_with_bars(bars, glyph_ys=(100, 900)):
    g = _column()
    for y in glyph_ys:
        _glyph(g, y, 35, EM)
    for y in bars:
        _bar(g, y)
    return g


def test_two_bars_with_wide_gap_are_one_char_er():
    """二：两横间空 0.45em（> RUN_GAP 0.35em）仍是一个字。"""
    g = _col_with_bars([400, 400 + 9 + 50])
    rc = _seg_one(g)
    assert len(rc.items) == 3
    er = rc.items[1]
    assert er.y0 == 400 and er.y1 == 400 + 9 + 50 + 9


def test_three_bars_are_one_char_san():
    g = _col_with_bars([400, 400 + 9 + 35, 400 + 2 * (9 + 35)])
    rc = _seg_one(g)
    assert len(rc.items) == 3
    assert rc.items[1].y1 - rc.items[1].y0 >= 2 * 44


def test_yi_then_er_stay_separate_chars():
    """一＋二 相邻（字距 ≈ 一字高）：横与横的间隙 ≥ 0.6em 或并后总高 > 1em，不并成「三」。"""
    y = 400
    g = _col_with_bars([y, y + 120, y + 120 + 59])            # 一 | 二（两横间空 50）
    rc = _seg_one(g)
    assert len(rc.items) == 4


def test_yi_yi_adjacent_stay_separate():
    g = _col_with_bars([400, 400 + 130])
    rc = _seg_one(g)
    assert len(rc.items) == 4
