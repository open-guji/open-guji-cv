"""列首／列尾框外连续墨吸收（P0-B，seg.end_absorb）。合成列图：白底、版框带＝整行黑，字＝实心块。"""
import numpy as np

from open_guji_cv.products.kinds.cells import CellRec
from open_guji_cv.seg import end_absorb as ea

W, H = 200, 800


def _cell(slot, y0, y1, kind="char", sub=None):
    return CellRec(slot=slot, pos=slot, y0=y0, y1=y1, x0=20, x1=180, kind=kind, sub=sub, order=slot)


def _img(blocks, frame=(20, 780)):
    g = np.full((H, W), 255, np.uint8)
    for y in frame:
        g[y:y + 4, :] = 0                                  # 版框带
    for y0, y1 in blocks:
        g[int(y0):int(y1), 70:130] = 0                       # 字墨：行占比 60/112=0.54 < 版框带 0.6
    return g


def _body(n=8, top=60, per=100, gap=10):
    return [_cell(i + 1, top + i * (per + gap), top + i * (per + gap) + per) for i in range(n)]


def test_tail_short_cell_absorbs():
    """末格框短（80 高），字底多出框外 40 行（e=40 ≥ 0.4×80）→ 吸收，延 e+3。"""
    cells = _body(6)
    last = cells[-1]
    cells[-1] = _cell(6, last.y0, last.y0 + 80)
    blocks = [(c.y0, c.y1) for c in cells[:-1]] + [(cells[-1].y0 + 5, cells[-1].y0 + 120)]
    plan = ea.plan_column(_img(blocks), cells, 100.0)
    assert [(i, end, act) for i, end, act, e in plan] == [(5, "tail", "absorb")]
    assert abs(plan[0][3] - 40) <= 2


def test_head_whole_char_above_is_overrun_not_absorbed():
    """首格上方整字（漏格）：延框会超 1.25 个字距，只报 overrun，不延框。"""
    cells = _body(6, top=170)
    blocks = [(c.y0, c.y1) for c in cells] + [(65, 168)]          # 首格上方紧邻 100 高整字（漏格）
    plan = ea.plan_column(_img(blocks), cells, 100.0)
    assert [(i, end, act) for i, end, act, e in plan if end == "head"] == [(0, "head", "overrun")]


def test_frame_band_stops_scan_and_small_edge_ignored():
    """框外只有版框带（整行黑）不算墨；框外零星 10 行（< 0.4×格高）不动。"""
    cells = _body(6)
    blocks = [(c.y0, c.y1) for c in cells] + [(cells[-1].y1, cells[-1].y1 + 10)]
    assert ea.plan_column(_img(blocks), cells, 100.0) == []
    assert ea.plan_column(_img([(c.y0, c.y1) for c in cells]), cells, 100.0) == []


def test_jiazhu_head_not_touched_and_short_columns_skipped():
    cells = _body(6)
    cells[0] = _cell(1, cells[0].y0, cells[0].y1, kind="jiazhu_a", sub="a")
    blocks = [(c.y0, c.y1) for c in cells] + [(cells[0].y0 - 60, cells[0].y0)]
    assert [x for x in ea.plan_column(_img(blocks), cells, 100.0) if x[1] == "head"] == []
    assert ea.plan_column(_img([]), _body(3), 100.0) == []         # 不到 MIN_CELLS 格量不出字距


def test_jiazhu_tail_halves_use_jiazhu_period():
    """夹注末格 a／b 各自量各自延；上限按夹注格高中位×1.25，不是正文字距。"""
    cells = [_cell(i + 1, 60 + i * 110, 160 + i * 110) for i in range(5)]
    base = cells[-1].y1 + 10
    for j in range(3):                                           # 三对夹注，每格 50 高
        y0 = base + j * 55
        cells += [_cell(6 + j, y0, y0 + 50, "jiazhu_a", "a"), _cell(6 + j, y0, y0 + 50, "jiazhu_b", "b")]
    last_y1 = cells[-1].y1
    cells[-2] = _cell(8, cells[-2].y0, last_y1 - 10, "jiazhu_a", "a")
    cells[-1] = _cell(8, cells[-1].y0, last_y1 - 10, "jiazhu_b", "b")
    blocks = [(c.y0, c.y1) for c in cells[:5]] + [(cells[-1].y0 + 3, last_y1 + 8)]
    plan = ea.plan_column(_img(blocks, frame=(20, 790)), cells, 100.0)
    assert sorted((i, act) for i, end, act, e in plan if end == "tail") == [(len(cells) - 2, "absorb"), (len(cells) - 1, "absorb")]


def test_head_skipped_when_raised_cells_above():
    """列里有抬头格：首个非抬头格上边外的墨是抬头字（已是格），不报 overrun（后汉书 30:91:2 的假旗）。"""
    cells = _body(6, top=170)
    cells = [cells[0].model_copy(update=dict(raised=True)), *cells[1:]]
    blocks = [(c.y0, c.y1) for c in cells]
    blocks.append((20, 150))                                # 首格之上还有墨
    assert [x for x in ea.plan_column(_img(blocks), cells, 100.0) if x[1] == "head"] == []
