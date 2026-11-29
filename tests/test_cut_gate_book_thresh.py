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
    assert not {"tall_cell_ratio", "jiazhu_lone", "roster_short_ratio"} & set(d)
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


def test_roster_short():
    cells = PageCells(page=1, ref_w=50.0, period=100.0, columns=[_col(1, [100, 30, 100], flags=["roster"]), _col(2, [100, 30, 100])])
    man = RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True),
                                                                 RowSegmentGateColumn(col=2, admitted=True)])
    book_flag_thresholds(man, cells, CutGateParams(roster_short_ratio=0.5))
    assert man.columns[0].flags[0].startswith("roster_cell_short：职名列最矮字格 slot 2")
    assert man.columns[1].flags == []                                                            # 非职名列不看
