# -*- coding: utf-8 -*-
"""阶段 1 D-P2：`tail_junk_suspect` 留框待审（对齐 `scratch_suspect` 范式，0 新增开关）。

覆盖：
1. 原型 P2 的全部 6 类真「一」形态（标准刻本一、脉经宽一 0.83W、全唐文短列离框一 0.93W、
   偏半格夹注一 0.38W、极细淡一 h=9px、贴底端真一 6px）100% 保活；
2. 离真实版框带 ≥ 0.8×格高 → 直接保留正常 char（不打 `tail_junk_suspect`）；
3. 页级跨列共识版框带（`stroke_owner.page_frame_offsets` / `resolve_frame_bands`，≥3 列一致）内的
   真双边框/版框线正确判空（`blank` / `empty` + `tail_junk`），单列/双列孤横不形成共识、留框待审；
4. 真实 `tests/fixtures/colend` 多列页共识版框带验证；
5. `CharExtractor.extract_page` 与 `CellShrinkStep.run_page` 端到端留框保 `patch_key`、`cell_traits`
   与 `instance_quality` 对 `tail_junk_suspect` 同 `scratch_suspect` 口径接管。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.clustering import cell_traits as CT
from open_guji_cv.clustering.extractor import (
    TAIL_JUNK_SUSPECT_FLAG,
    CharExtractor,
    end_cell_verdict,
    is_end_cell_junk,
)
from open_guji_cv.clustering.instance_quality import SUSPECT_FLAGS
from open_guji_cv.products.kinds.borders import VLineRec
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.columns import ColumnWindowRec, PageWindows
from open_guji_cv.seg.stroke_owner import page_frame_offsets, resolve_frame_bands
from open_guji_cv.steps.cell_shrink import CellShrinkStep


W_COL, H_CELL = 194, 140


def _make_yi_patch(w_frac: float, h_px: int, center_shift: float, broken: bool, y_pos: int,
                   *, w_col: int = W_COL, h_cell: int = H_CELL) -> np.ndarray:
    p = np.full((h_cell, w_col), 255, np.uint8)
    w = int(w_frac * w_col)
    cx = int((0.5 + center_shift) * w_col)
    x0 = max(2, cx - w // 2)
    x1 = min(w_col - 2, x0 + w)
    p[y_pos:y_pos + h_px, x0:x1] = 0
    if broken:
        mid = (x0 + x1) // 2
        p[y_pos:y_pos + h_px, mid - 2:mid + 2] = 255
    return p


def test_p2_all_six_real_yi_morphologies_100pct_alive():
    """原型 P2 全部 6 类真「一」形态 100% 保活，且短列离框一直接留为正常 char。"""
    scenarios = [
        ("标准刻本一(0.60W)", _make_yi_patch(0.60, 18, 0.0, False, 60), float(H_CELL), 10.0, False, {"char", "suspect_keep"}),
        ("脉经宽一(0.83W,4:63:2:20型,h=24)", _make_yi_patch(0.83, 24, 0.02, False, 60), 200.0, 15.0, False, {"char", "suspect_keep"}),
        ("脉经细宽一(0.83W,h=18,旧is_end_cell_junk误杀)", _make_yi_patch(0.83, 18, 0.02, False, 60), 200.0, 15.0, False, {"suspect_keep"}),
        ("全唐文短列宽一(0.93W,002:176:6:6型)", _make_yi_patch(0.93, 14, 0.0, True, 60), float(H_CELL), 400.0, False, {"char"}),
        ("偏半格夹注一(0.38W,无half_gap,QTW型)", _make_yi_patch(0.38, 14, 0.23, True, 60), float(H_CELL), 20.0, False, {"suspect_keep"}),
        ("极细淡一(0.55W,h=9px)", _make_yi_patch(0.55, 9, 0.0, False, 60), float(H_CELL), 18.0, False, {"suspect_keep"}),
        ("贴底端真一(离底6px)", _make_yi_patch(0.62, 16, 0.0, False, H_CELL - 22), float(H_CELL), 25.0, False, {"suspect_keep"}),
    ]
    alive = 0
    old_killed = 0
    for name, patch, ch, dist_fr, is_cons, want in scenarios:
        if is_end_cell_junk(patch, ch, frame_guard=True, one_abs=True):
            old_killed += 1
        v = end_cell_verdict(
            patch, ch,
            frame_guard=True, one_abs=True,
            dist_to_frame=dist_fr, is_consensus_frame=is_cons,
        )
        assert v in want, f"{name}: got {v}, want one of {want}"
        if v != "blank":
            alive += 1
    assert alive == len(scenarios) == 7
    assert old_killed >= 4, f"对照组原 is_end_cell_junk 应误杀 ≥4 例，实测 {old_killed}"


def test_p2_pure_blank_and_micro_speck_still_blank():
    """纯白纸与微尘噪点（<60px＝TAIL_JUNK_MIN_INK 或高 <4px）仍判 blank，不留脏框。"""
    blank = np.full((H_CELL, W_COL), 255, np.uint8)
    assert end_cell_verdict(blank, float(H_CELL)) == "blank"

    speck = np.full((H_CELL, W_COL), 255, np.uint8)
    speck[60:64, 90:95] = 0                      # 4×5 = 20px < 60
    assert end_cell_verdict(speck, float(H_CELL)) == "blank"

    # Real QTW dust specks: 001:50:c9:s1 (30px) and 055:98:c4:s1 (41px, ir=0.0023) -> must be blank.
    speck30 = np.full((H_CELL, W_COL), 255, np.uint8)
    speck30[20:25, 80:86] = 0                    # 5×6 = 30px < 60
    assert end_cell_verdict(speck30, float(H_CELL), dist_to_frame=5.0) == "blank"

    speck41 = np.full((H_CELL, W_COL), 255, np.uint8)
    speck41[120:127, 10:16] = 0                  # 7×6 = 42px < 60
    assert end_cell_verdict(speck41, float(H_CELL), dist_to_frame=10.0) == "blank"

    thin_hair = np.full((H_CELL, W_COL), 255, np.uint8)
    thin_hair[60:63, 20:170] = 0                 # 高 3px < 4
    assert end_cell_verdict(thin_hair, float(H_CELL)) == "blank"


def test_p2_consensus_double_frame_band_rejected_but_single_col_spared():
    """≥3 列页级共识双边框带内横条判 blank；<3 列无共识或框带外真「一」留框待审。"""
    H, W, P = 1000, 180, 115.0

    def make_col(with_double_frame: bool) -> np.ndarray:
        im = np.full((H, W), 255, np.uint8)
        for k in range(6):
            y = 40 + k * int(P)
            im[y + 15:y + 90, 40:140] = 0        # 正文字
        if with_double_frame:
            im[H - 32:H - 24, 4:W - 4] = 0       # 内框线
            im[H - 12:H - 2, 4:W - 4] = 0        # 外框线
        return im

    # 4 列一致双边框 → 形成底端共识版框带
    cols4 = [make_col(True) for _ in range(4)]
    tb, bo = page_frame_offsets(cols4, period=P, content_xs=[(4.0, float(W - 4))] * 4)
    bands = resolve_frame_bands(tb, bo, H)
    assert bands, "4 列一致双边框应形成页级共识版框带"

    # 仅含双边框的端格（位于 [H-115, H)）→ blank
    frame_patch = cols4[0][H - int(P):H, :].copy()
    assert end_cell_verdict(
        frame_patch, P, frame_guard=True, one_abs=True,
        patch_y0=float(H - int(P)), frame_bands=bands, dist_to_frame=0.0,
    ) == "blank"

    # 仅 2 列不形成共识 → frame_bands 为空 → 不硬置空，留 suspect_keep
    tb2, bo2 = page_frame_offsets(cols4[:2], period=P, content_xs=[(4.0, float(W - 4))] * 2)
    assert tb2 == [] and bo2 == []
    assert end_cell_verdict(
        frame_patch, P, frame_guard=True, one_abs=True,
        patch_y0=float(H - int(P)), frame_bands=[], dist_to_frame=0.0,
    ) == "suspect_keep"

    # 共识框带上方 25px 处的极细真「一」（h=9px，旧 is_end_cell_junk 判渣），不在框带内 → suspect_keep
    yi_patch = np.full((int(P), W), 255, np.uint8)
    yi_patch[40:49, 35:145] = 0                  # y_col = H - 115 + 40..49，高于框带
    assert is_end_cell_junk(yi_patch, P, frame_guard=True, one_abs=True) is True
    assert end_cell_verdict(
        yi_patch, P, frame_guard=True, one_abs=True,
        patch_y0=float(H - int(P)), frame_bands=bands, dist_to_frame=25.0,
    ) == "suspect_keep"


def test_p2_real_colend_consensus_pages():
    """真实 tests/fixtures/colend 多列双边框页：共识框带内的端块全部正确判 blank。"""
    colend_dir = Path(__file__).resolve().parents[1] / "fixtures/colend"
    man = json.loads((colend_dir / "manifest.json").read_text(encoding="utf-8"))
    by_page: dict[tuple[str, str], list[tuple[dict, np.ndarray]]] = {}
    for item in man["ends"]:
        if item["label"] not in ("trim", "double"):
            continue
        p = colend_dir / "cols" / f"{item['col_key']}.png"
        if not p.is_file():
            continue
        pg = item["col_key"].rsplit("_", 1)[0]
        im = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if im is not None:
            by_page.setdefault((pg, item["end"]), []).append((item, im))

    period = 115.0
    tested = rejected = 0
    for (_pg, end), items in sorted(by_page.items()):
        if len(items) < 3:
            continue
        imgs = [im for _, im in items]
        tb, bo = page_frame_offsets(imgs, period=period)
        if not tb and not bo:
            continue
        is_bot = end in ("bot", "bottom")
        for _it, im in items:
            H = im.shape[0]
            bands = resolve_frame_bands(tb, bo, H)
            side_bands = [b for b in bands if (0.5 * (b[0] + b[1]) >= 0.5 * H) == is_bot]
            if not side_bands:
                continue
            a, b = side_bands[0]
            y0 = max(0, int(a)) if is_bot else 0
            y1 = H if is_bot else min(H, int(b))
            patch = im[y0:y1, :]
            tested += 1
            if end_cell_verdict(patch, period, frame_guard=True, one_abs=True,
                                patch_y0=float(y0), frame_bands=side_bands, dist_to_frame=0.0) == "blank":
                rejected += 1
    assert tested >= 6 and rejected == tested, f"共识框带端块应全部判空：{rejected}/{tested}"


def test_extractor_short_column_far_from_frame_and_near_frame_suspect():
    """CharExtractor.extract_page 端到端：
    1) 短列尾宽「一」离下框 ≥ 0.8P → 直接正常 char，无 tail_junk_suspect；
    2) 贴框无共识带细「一」 → 留框 char + 打 tail_junk_suspect；
    3) 贴框落入共识带框线 → empty + tail_junk。"""
    W, P, H = 194, 140.0, 1200

    def draw_body(im: np.ndarray, y: int) -> None:
        im[y + 15:y + 27, 36:158] = 0
        im[y + 15:y + 120, 92:102] = 0
        im[y + 108:y + 120, 36:158] = 0

    def mk_grid(cells: list[dict], *, frame_bottom: float | None = float(H - 20),
                page_frame_bands: list[tuple[float, float]] | None = None) -> dict:
        g = {
            "shear": 0.0, "period": float(W), "cell_h": P, "head_raise_rows": 0,
            "frame_top": 0.0, "frame_bottom": frame_bottom,
            "frame_bar_strategy": "side_gap", "tail_one_abs": True,
        }
        if page_frame_bands:
            g["page_frame_bands"] = page_frame_bands
        return {
            "image_size": [W, H], "chars_per_line": len(cells), "grid": g,
            "columns": [{"index": 1, "left_x": 0.0, "right_x": float(W),
                         "cell_left_x": 0.0, "cell_right_x": float(W), "cells": cells}],
        }

    # 1) 短列尾宽「一」（0.93W，y=300..440，离下框 1180 远超 0.8P）
    im1 = np.full((H, W), 255, np.uint8)
    draw_body(im1, 20)
    draw_body(im1, 160)
    im1[360:374, 8:93] = 0
    im1[360:374, 98:186] = 0
    c1 = [{"type": "char", "index": k, "y_top": 20.0 + k * P, "y_bottom": 20.0 + (k + 1) * P,
           "is_punct": False, "seam_top": None, "seam_bottom": None} for k in range(3)]
    res1 = CharExtractor().extract_page(im1, mk_grid(c1), "t", "1")
    t1 = next(i for i, _ in res1 if int(i.idx) == 2)
    assert t1.cell_type == "char" and "tail_junk" not in t1.flags and TAIL_JUNK_SUSPECT_FLAG not in t1.flags

    # 2) 贴底端极细淡「一」（h=9px，位于底格 y=1040..1180，无共识框带）
    im2 = np.full((H, W), 255, np.uint8)
    draw_body(im2, 900)
    im2[1110:1119, 44:150] = 0
    c2 = [
        {"type": "char", "index": 0, "y_top": 900.0, "y_bottom": 1040.0, "is_punct": False, "seam_top": None, "seam_bottom": None},
        {"type": "char", "index": 1, "y_top": 1040.0, "y_bottom": 1180.0, "is_punct": False, "seam_top": None, "seam_bottom": None},
    ]
    res2 = CharExtractor().extract_page(im2, mk_grid(c2), "t", "1")
    t2, p2 = next((i, p) for i, p in res2 if int(i.idx) == 1)
    assert t2.cell_type == "char" and TAIL_JUNK_SUSPECT_FLAG in t2.flags and "tail_junk" not in t2.flags
    assert p2 is not None and p2.size > 0

    # 3) 落入共识版框带内的底端框线 → empty + tail_junk
    im3 = np.full((H, W), 255, np.uint8)
    draw_body(im3, 900)
    im3[1162:1174, 4:W - 4] = 0
    res3 = CharExtractor().extract_page(
        im3, mk_grid(c2, page_frame_bands=[(1155.0, float(H))]), "t", "1")
    t3 = next(i for i, _ in res3 if int(i.idx) == 1)
    assert t3.cell_type == "empty" and "tail_junk" in t3.flags


def test_cell_shrink_step_end_to_end_consensus_and_suspect(tmp_path):
    """CellShrinkStep 端到端（4 列页，0 新增开关）：
    - 4 列底部均有共识双边框线 → stroke_owner 检出页级共识版框带；
    - 第 1 列末格只含共识框线 → empty + tail_junk；
    - 第 2 列末格是共识框带上方的极细淡「一」→ char + tail_junk_suspect，保留完整 patch_key、无 lost_patch；
    - 第 3 列是短列，末格是离框宽「一」→ 正常 char，保留完整 patch_key、无 tail_junk_suspect。"""
    from helpers import make_book, make_ctx, write_product

    W, P, H = 180, 120.0, 900
    book = make_book("tbook")
    raw_page = np.full((H, W * 5), 255, np.uint8)
    ctx = make_ctx(tmp_path, book, raw={1: raw_page})

    def draw_body(im: np.ndarray, y: int) -> None:
        im[y + 15:y + 27, 36:144] = 0
        im[y + 15:y + 100, 86:94] = 0
        im[y + 92:y + 104, 36:144] = 0

    col_cells: list[ColumnCells] = []
    win_cols: list[ColumnWindowRec] = []
    for col_no in range(1, 5):
        im = np.full((H, W), 255, np.uint8)
        # 所有 4 列底端都有同一 y 的共识双边框线（y=868..876 与 884..894）
        im[868:876, 4:W - 4] = 0
        im[884:894, 4:W - 4] = 0
        if col_no == 1:
            # 正常 6 字 + 末格 7 仅含共识底框线
            for k in range(6):
                draw_body(im, 40 + k * int(P))
            n_slots = 7
        elif col_no == 2:
            # 正常 6 字 + 末格 7（y=760..868）为紧贴底框的极细淡「一」（y=810..819，距共识底框带 865..900 仅 46px < 0.8P）
            for k in range(6):
                draw_body(im, 40 + k * int(P))
            im[810:819, 40:140] = 0
            n_slots = 7
        elif col_no == 3:
            # 短列：2 正文字 + 第 3 格宽「一」（y=330..344，离下框 > 500px）
            draw_body(im, 40)
            draw_body(im, 160)
            im[330:344, 10:86] = 0
            im[330:344, 92:170] = 0
            n_slots = 3
        else:
            for k in range(6):
                draw_body(im, 40 + k * int(P))
            n_slots = 6

        ctx.cache.put(book.id, "column_image", f"p0001c{col_no:02d}", im)
        bounds = [40.0 + k * P for k in range(n_slots + 1)]
        if col_no == 1:
            bounds[-1] = float(H)
        elif col_no == 2:
            bounds[-1] = 865.0
        recs = [
            CellRec(order=k + 1, pos=k + 1, slot=k + 1, kind="char", x0=4.0, x1=float(W - 4),
                    y0=bounds[k], y1=bounds[k + 1])
            for k in range(n_slots)
        ]
        col_cells.append(ColumnCells(
            col=col_no, ok=True, period=P, ref_w=float(W - 8), n_body_slots=6,
            border_top=0.0, border_bottom=868.0, content_x=(4.0, float(W - 4)),
            boundaries=bounds, cells=recs,
        ))
        x_base = float((col_no - 1) * W)
        win_cols.append(ColumnWindowRec(
            col=col_no,
            left_line=VLineRec(x_at_top=x_base + W, slope=0.0),
            right_line=VLineRec(x_at_top=x_base, slope=0.0),
            top_y=0.0, bottom_y=float(H),
            border_top_y=0.0, border_bottom_y=868.0,
            border_top_in_column=0.0, border_bottom_in_column=868.0,
            warped_size=(W, H),
            side_floor=0.0,
        ))

    write_product(ctx, "row_segment", 1, cells=PageCells(page=1, period=P, ref_w=float(W - 8), columns=col_cells))
    write_product(ctx, "column_warp", 1, column_windows=PageWindows(page=1, page_size=(W * 5, H), columns=win_cols))

    out = CellShrinkStep().run_page(ctx, 1)["char_index"]
    by_col = {c.col: c for c in out.columns}

    # 列 1 末格（slot 7）：落入页级共识版框带 → empty + tail_junk
    c1_tail = next(r for r in by_col[1].chars if r.slot == 7)
    assert c1_tail.cell_type == "empty" and "tail_junk" in c1_tail.flags and c1_tail.patch_key is None

    # 列 2 末格（slot 7）：极细淡「一」贴框但不在共识带内 → 留框 char + tail_junk_suspect + 有完整 patch_key
    c2_tail = next(r for r in by_col[2].chars if r.slot == 7)
    assert c2_tail.cell_type == "char" and c2_tail.patch_key is not None
    assert TAIL_JUNK_SUSPECT_FLAG in c2_tail.flags and "tail_junk" not in c2_tail.flags
    assert "lost_patch" not in c2_tail.flags
    assert ctx.image("char_patch", c2_tail.patch_key).size > 0

    # 列 3 末格（slot 3）：短列离框宽「一」→ 正常 char，无 tail_junk / tail_junk_suspect
    c3_tail = next(r for r in by_col[3].chars if r.slot == 3)
    assert c3_tail.cell_type == "char" and c3_tail.patch_key is not None
    assert "tail_junk" not in c3_tail.flags and TAIL_JUNK_SUSPECT_FLAG not in c3_tail.flags


def test_cell_traits_and_instance_quality_recognize_tail_junk_suspect():
    """cell_traits 与 instance_quality 按 scratch_suspect 同口径识别 tail_junk_suspect。"""
    p = np.full((40, 40), 255, np.uint8)
    p[16:24, 6:34] = 0
    scores, ev = CT.score_cell(p, CT.patch_shape(p), flags=[TAIL_JUNK_SUSPECT_FLAG])
    assert scores["blank"] == 0.6
    assert ev["blank"]["sub"][f"flag:{TAIL_JUNK_SUSPECT_FLAG}"] == 0.6
    assert TAIL_JUNK_SUSPECT_FLAG in ev["flags"]
    assert TAIL_JUNK_SUSPECT_FLAG in SUSPECT_FLAGS


def test_legacy_is_end_cell_junk_rejects_become_suspect_keep_without_consensus():
    """对照旧 `is_end_cell_junk` 的硬置空边界用例（偏右残段、宽条、贴端条）：
    在 `D-P2` 新契约 `end_cell_verdict` 下，无页级共识版框带时不硬置空（留 `suspect_keep`），
    落入页级共识版框带内才判 `blank`。"""
    # 偏右 0.19W、宽 0.85W（贴近 0.80W 上限）、贴底端 2px
    off_center = _make_yi_patch(0.54, 18, 0.19, False, 100, w_col=340, h_cell=250)
    too_wide = _make_yi_patch(0.85, 16, -0.02, False, 215, w_col=340, h_cell=250)
    touching_edge = _make_yi_patch(0.56, 18, 0.0, False, 230, w_col=340, h_cell=250)
    for p in (off_center, too_wide, touching_edge):
        assert is_end_cell_junk(p, 240.0, frame_guard=True, one_abs=True) is True
        assert end_cell_verdict(p, 240.0, frame_guard=True, one_abs=True, patch_y0=0.0, frame_bands=[]) == "suspect_keep"
    assert end_cell_verdict(
        touching_edge, 240.0, frame_guard=True, one_abs=True, patch_y0=0.0, frame_bands=[(225.0, 250.0)],
    ) == "blank"


def test_edge_border_sliver_flagged_suspect_even_far_from_frame():
    """CV4 核 #2951：贴左右边沿的细竖条残渣（如脉经 5:34:4:17 断框旁 18×42 窄条、5:58:10:19 空白+竖框线）
    即便离上下版框带 ≥0.8×cell_h 或高度 ≥0.35×cell_h，也须返回 suspect_keep，不得裸放为无旗 char。"""
    short_sliver = np.full((H_CELL, W_COL), 255, np.uint8)
    short_sliver[40:82, 0:18] = 0                 # 左沿 18×42 窄条（h=42, w=18）
    tall_border = np.full((H_CELL, W_COL), 255, np.uint8)
    tall_border[10:125, W_COL - 8:W_COL] = 0      # 右沿 8×115 竖框线（h >= 0.35*cell_h）

    for p in (short_sliver, tall_border):
        assert end_cell_verdict(
            p, float(H_CELL), frame_guard=True, one_abs=True, dist_to_frame=400.0,
        ) == "suspect_keep"

    # 短列离框宽「一」仍为正常 char
    wide_yi = _make_yi_patch(0.93, 14, 0.0, True, 60)
    assert end_cell_verdict(
        wide_yi, float(H_CELL), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "char"


def test_scratch_suspect_pass_holds_tail_junk_suspect_and_exempts_user_pin():
    """CV4 核 #2951：_scratch_suspect_pass 必须同样拦下 tail_junk_suspect（如扁横误认成「十」），
    退回待审（doubt 含 seg_defect + tail_junk_suspect，不新增原因码）；用户人裁钉豁免。"""
    from types import SimpleNamespace
    from open_guji_cv.steps.seed_admit_cell_state import _scratch_suspect_pass

    r_hold = SimpleNamespace(id="b:1:1:10", char="十", admit=True, channel="match_ref", provenance="", evidence={}, doubts=[])
    r_pin = SimpleNamespace(id="b:1:1:11", char="十", admit=True, channel="human", provenance="human", evidence={"pin_level": "human"}, doubts=[])
    out = [SimpleNamespace(col=1, chars=[r_hold, r_pin])]
    ci = SimpleNamespace(
        columns=[SimpleNamespace(col=1, chars=[
            SimpleNamespace(id="b:1:1:10", flags=[TAIL_JUNK_SUSPECT_FLAG]),
            SimpleNamespace(id="b:1:1:11", flags=[TAIL_JUNK_SUSPECT_FLAG]),
        ])],
        alt_columns=[],
    )

    class _Ctx:
        def product(self, name, page):
            assert name == "char_index"
            return ci
        def log(self, _msg):
            pass

    n = _scratch_suspect_pass(_Ctx(), 1, out)
    assert n == 1
    assert r_hold.admit is False
    assert "seg_defect" in r_hold.doubts and TAIL_JUNK_SUSPECT_FLAG in r_hold.doubts
    assert r_hold.evidence.get(TAIL_JUNK_SUSPECT_FLAG) is True
    assert r_hold.evidence.get("seg_kind") == "frame_residue"
    assert r_pin.admit is True


def test_corner_l_frame_slivers_flagged_suspect():
    """Round 6-B：贴边空心 L 形内框角线（如全唐文 040:54:c9 列尾左下角虚线竖框＋底横，或相连空心 L 角）
    即便竖向跨度 ≥ 0.35×cell_h 或离共识框带 ≥ 0.8×cell_h，也须返回 suspect_keep，不得裸放为无旗 char。"""
    h_c, w_c = 220, 340
    # 1) 断开的左下角线（复刻 QTW 040:54:c9：左沿虚线竖条 + 底沿横条 + 内部一粒微尘 <60px）
    disconn = np.full((h_c, w_c), 255, np.uint8)
    disconn[25:75, 18:24] = 0          # 竖框断段 1 (6×50=300px)
    disconn[90:145, 18:24] = 0         # 竖框断段 2 (6×55=330px)
    disconn[158:188, 18:24] = 0        # 竖框断段 3 (6×30=180px)
    disconn[198:210, 4:240] = 0        # 底沿横框 (236×12)
    disconn[110:115, 160:166] = 0      # 内部微尘 (30px < 60px)
    assert end_cell_verdict(
        disconn, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "suspect_keep"

    # 2) 断开的右上角线（对称性）
    disconn_tr = np.flipud(np.fliplr(disconn))
    assert end_cell_verdict(
        disconn_tr, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "suspect_keep"

    # 3) 相连的空心 L 角（单连通块，h >= 0.35*cell_h）
    conn_bl = np.full((h_c, w_c), 255, np.uint8)
    conn_bl[40:210, 12:20] = 0
    conn_bl[202:210, 12:280] = 0
    assert end_cell_verdict(
        conn_bl, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "suspect_keep"

    # 4) 右下角相连空心 L 角
    conn_br = np.fliplr(conn_bl)
    assert end_cell_verdict(
        conn_br, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "suspect_keep"


def test_real_glyphs_not_caught_by_corner_l_guard():
    """Round 6-B 负例：真「一」（宽／常／夹注细）、「口」、「匚」、「厂」等绝不被空心角线闸误标为 suspect_keep。"""
    h_c, w_c = 220, 340
    # 宽「一」／普通「一」／细「一」（离框远）
    for w_frac, h_px in ((0.93, 14), (0.60, 20), (0.48, 13)):
        yi = _make_yi_patch(w_frac, h_px, 0.0, True, 95)
        assert end_cell_verdict(
            yi, float(H_CELL), frame_guard=True, one_abs=True, dist_to_frame=400.0,
        ) == "char"

    # 空心四边「口」
    kou = np.full((h_c, w_c), 255, np.uint8)
    kou[40:180, 40:260] = 0
    kou[50:170, 50:250] = 255
    assert end_cell_verdict(
        kou, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "char"

    # 三边「匚」
    fang = np.full((h_c, w_c), 255, np.uint8)
    fang[40:50, 10:280] = 0
    fang[170:180, 10:280] = 0
    fang[40:180, 10:20] = 0
    assert end_cell_verdict(
        fang, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "char"

    # 「厂」（顶横 + 斜撇，不在贴边竖带内）
    chang = np.full((h_c, w_c), 255, np.uint8)
    chang[35:47, 50:270] = 0
    for r in range(47, 190):
        c0 = max(20, 62 - int((r - 47) * 0.3))
        chang[r, c0:c0 + 12] = 0
    assert end_cell_verdict(
        chang, float(h_c), frame_guard=True, one_abs=True, dist_to_frame=400.0,
    ) == "char"


