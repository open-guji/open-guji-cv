"""统一裁判（`seg/arbiter`）：各项毛病量得对不对；开关关着不进参数 dump。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.seg import arbiter as arb
from open_guji_cv.steps.row_segment_params import RowSegmentParams

P = 100


def _img(n=5, gap=20):
    """n 个字、每字一个实心方块（高 P-gap），上下居中在各自的格里。"""
    g = np.full((n * P, 100), 255, np.uint8)
    for i in range(n):
        g[i * P + gap // 2:(i + 1) * P - gap // 2, 15:85] = 0
    return g


def _cells(bounds, blank=()):
    return [SimpleNamespace(slot=i + 1, kind="blank" if i + 1 in blank else "char", y0=float(a), y1=float(b), sub=None)
            for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]


def _ink(**k):
    return arb.Ink(_img(**k), P)


def test_right_grid_costs_nothing():
    c, f = arb.cost(_ink(), _cells([0, 100, 200, 300, 400, 500]), {1, 2, 3, 4, 5})
    assert c == 0 and not any(f.values())


def test_cut_through_a_char_is_split():
    f = arb.measure(_ink(), _cells([0, 100, 200, 250, 400, 500]))
    assert f["split"] > 0.3 and f["merge"] == 0


def test_two_chars_in_one_cell_is_merge_and_tall():
    f = arb.measure(_ink(), _cells([0, 100, 200, 400, 500]))
    assert f["merge"] == 1 and f["tall"] == 1 and f["split"] == 0


def test_ink_in_blank_cell_is_lost():
    cells = _cells([0, 100, 200, 300, 400, 500], blank={5})
    assert arb.measure(_ink(), cells)["lost"] == 1
    c, f = arb.cost(_ink(), cells, {1, 2, 3, 4, 5})
    assert f["miss"] == f["count"] == 1 and c > 0


def test_lost_ignored_when_table_says_column_is_empty():
    cells = _cells([0, 100, 200, 300, 400, 500], blank={1, 2, 3, 4, 5})
    assert arb.cost(_ink(), cells, set()) == (0.0, dict.fromkeys(arb.WEIGHTS, 0.0))


def test_empty_char_cell():
    g = _img()
    g[400:] = 255
    assert arb.measure(arb.Ink(g, P), _cells([0, 100, 200, 300, 400, 500]))["empty"] == 1


def test_right_grid_beats_wrong_ones():
    ink, occ = _ink(), {1, 2, 3, 4, 5}
    right = arb.cost(ink, _cells([0, 100, 200, 300, 400, 500]), occ)[0]
    for wrong in ([0, 125, 250, 375, 500], [0, 83, 166, 250, 333, 416, 500], [50, 150, 250, 350, 450, 500]):
        assert arb.cost(ink, _cells(wrong), occ)[0] > right


def test_on_by_default_and_rev_in_dump():
    """缺省开，不用各书写；判据修订号总在 dump 里（一改各书就判过期）；写 false 的重建后还是关。"""
    a, off = RowSegmentParams(), RowSegmentParams(arbiter=False)
    assert a.arbiter and a.model_dump()["arbiter_rev"] == arb.ARBITER_REV
    assert a.model_dump() == RowSegmentParams(arbiter=True).model_dump()
    assert "arbiter_rev" not in off.model_dump() and RowSegmentParams(**off.model_dump()).arbiter is False


def test_trace_file_is_per_page(tmp_path):
    arb.write_trace(str(tmp_path), "b01", 7, [{"col": 1}, {"col": 2}])
    arb.write_trace(str(tmp_path), "b01", 7, [{"col": 3}])
    assert (tmp_path / "b01" / "p0007.jsonl").read_text(encoding="utf-8") == '{"col": 3}\n'


def test_last_char_sticking_out_of_last_cell_is_split():
    g = np.full((560, 100), 255, np.uint8)
    g[:500] = _img()
    f = arb.measure(arb.Ink(g, P), _cells([0, 100, 200, 300, 400, 460]))
    assert f["split"] >= 0.4


def test_judge_tells_a_foot_over_the_line_from_a_cut_char():
    """连通块看着一样深的两刀，判官说是字间的不算。"""
    ink = arb.Ink(_img(), P, judge=lambda ys: [0.0 if y == 260 else 1.0 for y in ys])
    assert arb.measure(ink, _cells([0, 100, 200, 250, 400, 500]))["split"] == 0
    assert arb.measure(ink, _cells([0, 100, 200, 260, 400, 500]))["split"] == 0.5


def _grid(b, **k):
    return [float(y) for y in b], _cells(b, **k)


def test_stitch_takes_the_better_side_of_each_joint():
    occ = {1, 2, 3, 4, 5}
    a, b = _grid([0, 150, 200, 300, 400, 500]), _grid([0, 100, 200, 300, 350, 500])
    assert arb.stitch(_ink(), a, b, occ) == arb.stitch(_ink(), b, a, occ) == [0, 100, 200, 300, 400, 500]


def test_stitch_gives_up_when_nothing_to_mix():
    occ = {1, 2, 3, 4, 5}
    good, one, four = _grid([0, 100, 200, 300, 400, 500]), _grid([0, 150, 200, 300, 350, 500]), _grid([0, 125, 250, 375, 500])
    assert arb.stitch(_ink(), good, one, occ) is None          # 全是一边的好
    assert arb.stitch(_ink(), good, four, occ) is None         # 格数不同


def test_frame_bar_is_not_a_char():
    """列尾的版框横线：格外的不算丢字，框进一格的算空字格。"""
    g = np.full((600, 100), 255, np.uint8)
    g[:500] = _img()
    g[530:565] = 0
    ink = arb.Ink(g, P)
    assert arb.measure(ink, _cells([0, 100, 200, 300, 400, 500]))["lost"] == 0
    assert arb.measure(ink, _cells([0, 100, 200, 300, 400, 500, 600]))["empty"] == 1
