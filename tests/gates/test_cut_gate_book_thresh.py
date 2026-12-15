"""cut_gate 写本书级旗档阈值（touching_min／improvable_min／short_cell_ratio，2026-11-29 CV2）：缺省不进参数 dump，开了只动旗不动拦。"""
from open_guji_cv.gates.cut_gate import CutGateParams, book_flag_thresholds
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn, RowSegmentGateManifest


def _col(col, heights, period=100.0, flags=()):
    y, cells = 0.0, []
    for i, h in enumerate(heights, start=1):
        cells.append(CellRec(slot=i, pos=i, y0=y, y1=y + h, x0=0, x1=50, kind="char", order=i))
        y += h
    return ColumnCells(col=col, ok=True, n_body_slots=len(heights), period=period, cells=cells, flags=list(flags))


def _man():
    return RowSegmentGateManifest(page=1, admitted=True, columns=[
        RowSegmentGateColumn(col=1, admitted=True, n_r2=1, n_r2s=2,
                             flags=["cut_improvable：1 条格线可改善（R2），未修", "cut_touching：2 条格线真粘连（R2s），图像极限，flag 不算错"]),
        RowSegmentGateColumn(col=2, admitted=True, n_r2s=5, flags=["cut_touching：5 条格线真粘连（R2s），图像极限，flag 不算错"]),
        RowSegmentGateColumn(col=3, admitted=False, reject=["slot_count：…"]),
    ])


def test_defaults_not_in_dump():
    d = CutGateParams().model_dump()
    assert not {"touching_min", "improvable_min", "short_cell_ratio"} & set(d)
    assert CutGateParams(touching_min=3).model_dump()["touching_min"] == 3


def test_thresholds_only_touch_flags():
    cells = PageCells(page=1, ref_w=50.0, period=100.0, columns=[_col(1, [100, 100, 60]), _col(2, [100, 100, 90]), _col(3, [30, 100])])
    man = _man()
    book_flag_thresholds(man, cells, CutGateParams(touching_min=3, improvable_min=2, short_cell_ratio=0.65))
    c1, c2, c3 = man.columns
    assert c1.flags == [c1.flags[0]] and c1.flags[0].startswith("cell_short：最矮字格 slot 3")   # 两条旧旗都低于阈值被摘
    assert c2.flags == ["cut_touching：5 条格线真粘连（R2s），图像极限，flag 不算错"]             # 5 ≥ 3 留着；不矮不加
    assert c3.flags == [] and not c3.admitted                                                     # 被拦的列不加旗、拦不动


def test_roster_and_sub_cells_skipped():
    col = _col(1, [100, 40, 100], flags=["roster"])
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True)])
    book_flag_thresholds(man, PageCells(page=1, ref_w=50.0, period=100.0, columns=[col]), CutGateParams(short_cell_ratio=0.65))
    assert man.columns[0].flags == []


def test_judge_flag(monkeypatch):
    import numpy as np
    from open_guji_cv.impl.keben import boundary_net as bnet
    seen = {}

    def fake_score(name, gcol, ys, period):
        seen["ys"] = list(ys)
        return np.array([0.9, 0.005][:len(ys)])
    monkeypatch.setattr(bnet, "score", fake_score)
    cells = PageCells(page=1, ref_w=50.0, period=100.0, columns=[_col(1, [100, 100, 100])])
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True)])
    book_flag_thresholds(man, cells, CutGateParams(judge_net="x", judge_min=0.02), lambda col: np.full((300, 50), 255, np.uint8))
    assert seen["ys"] == [100, 200]
    assert man.columns[0].flags[0].startswith("cut_judge_low：slot 3")
    assert "judge_net" not in CutGateParams().model_dump() and "judge_min" not in CutGateParams().model_dump()


def test_tall_and_lone_jiazhu():
    """cell_tall／jiazhu_lone（2026-11-29 CV2，全唐文漏检补判据）：缺省不进 dump；开了只加旗。"""
    import numpy as np
    d = CutGateParams().model_dump()
    assert not {"tall_cell_ratio", "jiazhu_lone", "split_pair_ratio"} & set(d)
    cells = PageCells(page=1, ref_w=50.0, period=100.0, columns=[_col(1, [100, 140, 100]), _col(2, [100, 100, 100])])
    img = np.full((300, 50), 255, np.uint8)
    img[220:280, 2:20] = 0          # col 2 第 3 格：左右两列小字、中缝 10px
    img[220:280, 30:48] = 0
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True),
                                                                 RowSegmentGateColumn(col=2, admitted=True)])
    book_flag_thresholds(man, cells, CutGateParams(tall_cell_ratio=1.25, jiazhu_lone=True),
                         lambda col: img if col == 2 else np.full((340, 50), 255, np.uint8))
    assert man.columns[0].flags == [man.columns[0].flags[0]] and man.columns[0].flags[0].startswith("cell_tall：最高字格 slot 2")
    assert man.columns[1].flags[0].startswith("jiazhu_lone：正文字格 slot 3")


def test_split_pair():
    cells = PageCells(page=1, ref_w=50.0, period=100.0, columns=[_col(1, [100, 50, 45, 100]), _col(2, [100, 30, 100, 30])])
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True),
                                                                 RowSegmentGateColumn(col=2, admitted=True)])
    book_flag_thresholds(man, cells, CutGateParams(split_pair_ratio=0.6))
    assert man.columns[0].flags[0].startswith("cell_split_pair：slot 3")
    assert man.columns[1].flags == []                                                            # 矮格不相邻不旗


def test_end_ink_rows_flag():
    """cell_end_missing（2026-12-01 CV2 Q9，全唐文均分格首末字漏切）：末格以下离框线 25 行外有整字的墨才旗；缺省不进 dump。"""
    import numpy as np
    assert "end_ink_rows" not in CutGateParams().model_dump()                      # 缺省 60（开），开着不进 dump
    assert CutGateParams(end_ink_rows=0).model_dump()["end_ink_rows"] == 0         # 写 0 关
    c1, c2 = _col(1, [100, 100, 100]), _col(2, [100, 100, 100])
    for c in (c1, c2):
        c.border_top, c.border_bottom, c.content_x = 0.0, 500.0, (0.0, 50.0)
    img1 = np.full((500, 50), 255, np.uint8)
    img1[310:400, 5:45] = 0            # col 1：末格（到 300）以下一个整字
    img2 = np.full((500, 50), 255, np.uint8)
    img2[480:500, :] = 0               # col 2：只有框线（离框线 25 行以内）
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True),
                                                                 RowSegmentGateColumn(col=2, admitted=True)])
    book_flag_thresholds(man, PageCells(page=1, ref_w=50.0, period=100.0, columns=[c1, c2]),
                         CutGateParams(end_ink_rows=60), lambda col: img1 if col == 1 else img2)
    assert man.columns[0].flags[0].startswith("cell_end_missing：末格之外还有 90 行墨")
    assert man.columns[1].flags == []


def test_grid_end_regrow_param_and_ink_rows():
    """row_segment.grid_end_regrow（缺省关，不进 dump）与列端墨行数量法。"""
    import numpy as np
    from open_guji_cv.seg.end_ink import end_ink_rows as _end_ink_rows
    from open_guji_cv.steps.row_segment import RowSegmentParams
    assert "grid_end_regrow" not in RowSegmentParams().model_dump()                # 缺省 60（开），开着不进 dump
    assert RowSegmentParams(grid_end_regrow=0).model_dump()["grid_end_regrow"] == 0
    img = np.full((500, 50), 255, np.uint8)
    img[300:390, 5:45] = 0
    assert _end_ink_rows(img, (0.0, 50.0), 290, 475, 128) == 90
    assert _end_ink_rows(img, (0.0, 50.0), 400, 475, 128) == 0


def test_cell_overlap_flag():
    """cell_overlap：同道相邻两格上下重叠超过 0.1×格距报列旗（人定切分逐格给框才会出）；共用切线、夹注左右半格并排都不报；写 0 关。"""
    from open_guji_cv.gates.cut_gate import overlap_slots

    def rec(slot, y0, y1, kind="char", sub=None):
        return CellRec(slot=slot, pos=slot, y0=y0, y1=y1, x0=0, x1=50, kind=kind, sub=sub, order=slot)
    ok = [rec(1, 0, 100), rec(2, 100, 200), rec(3, 200, 300, "jiazhu_a", "a"), rec(3, 200, 300, "jiazhu_b", "b"),
          rec(4, 300, 400, "jiazhu_a", "a"), rec(4, 303, 400, "jiazhu_b", "b"), rec(5, 400, 500)]
    assert overlap_slots(ok, 100.0, 0.1) == []
    bad = [rec(1, 0, 123), rec(2, 100, 200), rec(3, 200, 300, "jiazhu_a", "a"), rec(3, 200, 330, "jiazhu_b", "b"),
           rec(4, 300, 400, "jiazhu_a", "a"), rec(4, 300, 400, "jiazhu_b", "b"), rec(5, 396, 500)]
    assert [(t, round(r, 2)) for t, r in overlap_slots(bad, 100.0, 0.1)] == [("1", 0.23), ("3b", 0.3)]
    col = ColumnCells(col=1, ok=True, n_body_slots=5, period=100.0, cells=bad)
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True)])
    book_flag_thresholds(man, PageCells(page=1, ref_w=50.0, period=100.0, columns=[col]), CutGateParams(end_ink_rows=0))
    assert len(man.columns[0].flags) == 1 and man.columns[0].flags[0].startswith("cell_overlap：slot 1（0.23）、3b（0.30）")
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True)])
    book_flag_thresholds(man, PageCells(page=1, ref_w=50.0, period=100.0, columns=[col]), CutGateParams(end_ink_rows=0, overlap_ratio=0))
    assert man.columns[0].flags == []


def test_height_dev_and_seam_off():
    """cell_height_dev／jiazhu_seam_off（2026-12-15 CV2，Sheldon 经 WYG）：缺省不进 dump；开了只加旗。"""
    d = CutGateParams().model_dump()
    assert not {"jiazhu_seam_off", "height_dev_lo", "height_dev_hi", "height_dev_min_n"} & set(d)
    c1, c2, c3 = _col(1, [100, 100, 60, 100, 100]), _col(2, [100, 100, 100, 100, 100]), _col(3, [100, 100, 100])
    for c in (c1, c2, c3):
        c.content_x = (0.0, 50.0)
    c3.cells[0].sub, c3.cells[0].gap_center = "a", 40.0      # 中缝偏离 15/50=0.30
    c3.cells[1].sub, c3.cells[1].gap_center = "a", 38.0
    c3.cells[2].sub, c3.cells[2].gap_center = "a", 26.0
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=i, admitted=True) for i in (1, 2, 3)])
    book_flag_thresholds(man, PageCells(page=1, ref_w=50.0, period=100.0, columns=[c1, c2, c3]),
                         CutGateParams(height_dev_lo=0.75, height_dev_hi=1.33, jiazhu_seam_off=0.08))
    assert man.columns[0].flags[0].startswith("cell_height_dev：slot 3")
    assert man.columns[1].flags == []
    assert man.columns[2].flags[0].startswith("jiazhu_seam_off") and all(not f.startswith("cell_height_dev") for f in man.columns[2].flags)
