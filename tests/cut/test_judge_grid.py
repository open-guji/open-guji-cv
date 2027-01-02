"""判官排线（`seg/judge_grid`）：格数不变，把错开半格的几条线一起排回字缝。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.seg import arbiter as arb
from open_guji_cv.seg import judge_grid as jg

P = 100


def _col(chars, width=100):
    """`chars`：[(上, 下, 分成几块)]；块间留 8 行白缝（字内白缝）。"""
    g = np.full((chars[-1][1] + 10, width), 255, np.uint8)
    for a, b, k in chars:
        e = np.linspace(a, b, k + 1)
        for t, u in zip(e, e[1:]):
            g[int(t) + (4 if t != a else 0):int(u) - (4 if u != b else 0), 15:85] = 0
    return g


def _cells(lines, sub=()):
    out = []
    for i, (a, b) in enumerate(zip(lines, lines[1:])):
        for s, x0, x1 in ((("a", 50, 100), ("b", 0, 50)) if i in sub else ((None, 0, 100),)):
            out.append(SimpleNamespace(slot=i + 1, kind="jiazhu" if s else "char", y0=float(a), y1=float(b), x0=x0, x1=x1, sub=s))
    return out


CHARS = [(5, 95, 1), (105, 195, 1), (205, 335, 2), (345, 415, 1), (425, 510, 1)]     # 第 3 个字高，中间有白缝
TRUE = [0, 100, 200, 340, 420, 520]


def _judge(ys):
    return [1.0 if min(abs(y - t) for t in TRUE) <= 8 else 0.0 for y in ys]


def test_tall_char_cut_at_its_inner_gap_is_put_back():
    wrong = [0.0, 100.0, 200.0, 270.0, 420.0, 520.0]
    out = jg.propose(arb.Ink(_col(CHARS), P, judge=_judge), wrong, _cells(wrong), _judge)
    assert len(out) == len(wrong) and max(abs(a - b) for a, b in zip(out, TRUE)) <= 8


def test_right_grid_stays():
    lines = [float(y) for y in TRUE]
    assert jg.propose(arb.Ink(_col(CHARS), P, judge=_judge), lines, _cells(lines), _judge) is None


def test_line_between_blank_cells_does_not_move():
    lines = [0.0, 100.0, 200.0, 270.0, 420.0, 520.0]
    cells = _cells(lines)
    for c in cells[2:4]:
        c.kind = "blank"
    out = jg.propose(arb.Ink(_col(CHARS), P, judge=_judge), lines, cells, _judge)
    assert out is None or out[3] == lines[3]


def test_note_slots_counted_against_the_table():
    lines = [float(y) for y in TRUE]
    ink = arb.Ink(_col(CHARS), P)
    assert arb.cost(ink, _cells(lines, sub={0, 1}), {1, 2, 3, 4, 5}, 1)[1]["notes"] == 1
    assert arb.cost(ink, _cells(lines, sub={0}), {1, 2, 3, 4, 5}, 1)[1]["notes"] == 0


def test_big_char_read_as_a_note_pair_costs():
    lines = [float(y) for y in TRUE]
    ink = arb.Ink(_col(CHARS), P)
    assert arb.measure(ink, _cells(lines, sub={0}))["split"] >= 0.5
    assert arb.measure(ink, _cells(lines))["split"] == 0


def test_flat_char_is_not_a_short_cell():
    """「一」只有一道横，格矮是对的，不能逼着它和邻字并成一格。"""
    lines = [0.0, 100.0, 145.0, 245.0]
    ink = arb.Ink(_col([(5, 95, 1), (115, 130, 1), (150, 240, 1)]), P)
    f = arb.measure(ink, _cells(lines))
    assert f["short"] == f["dev"] == 0
    assert arb.measure(arb.Ink(_col([(5, 95, 1), (102, 143, 1), (150, 240, 1)]), P), _cells(lines))["short"] == 1


def test_note_with_only_one_half_counts_the_dropped_char():
    """夹注只认了右半，左半那个字没有格：算丢字。"""
    img = np.full((100, 100), 255, np.uint8)
    img[20:80, 60:90] = 0
    a = [SimpleNamespace(y0=0.0, y1=100.0, x0=50, x1=100, kind="jiazhu_a", sub="a", slot=1)]
    assert arb.measure(arb.Ink(img, P), a)["lost"] == 0
    img[20:80, 12:42] = 0
    assert arb.measure(arb.Ink(img, P), a)["lost"] == 1
    b = SimpleNamespace(y0=-60.0, y1=70.0, x0=0, x1=50, kind="jiazhu_b", sub="b", slot=0)
    assert arb.measure(arb.Ink(img, P), a + [b])["lost"] == 0       # 左行错开半格，这个字在左行自己的格里


def test_spaced_out_title_chars_are_left_alone():
    """职名列「翰　林　院　臣某某」：字间隔着空位的各排各的，不拿空位当字距去劈字（殿本總目 01:129、史記 01:45 曾整列切坏）。"""
    chars = [(0, 90, 2), (300, 390, 2), (600, 690, 2), (900, 990, 2), (1000, 1090, 1), (1100, 1190, 1)]
    g = np.full((1200, 100), 255, np.uint8)
    for a, b, k in chars:
        e = np.linspace(a, b, k + 1)
        for t, u in zip(e, e[1:]):
            g[int(t) + 3:int(u) - 3, 15:85] = 0
    items = [SimpleNamespace(kind="char", y0=a, y1=b, x0=15, x1=85) for a, b, _ in chars]
    before = [(i.y0, i.y1) for i in items]
    for judge in (None, lambda ys: [0.0] * len(ys)):
        jg.reline_items(items, g, lambda per: judge)
        assert [(i.y0, i.y1) for i in items] == before


def test_split_run_next_to_a_gap_is_still_repaired():
    """空位后面连着的一段里劈一字、并两字，照样排回来。"""
    true = [(600, 695), (705, 795), (805, 895), (905, 995)]
    g = np.full((1000, 100), 255, np.uint8)
    for a, b in [(0, 90), *true]:
        g[a:b, 15:85] = 0
    wrong = [(0, 90), (600, 650), (650, 695), (705, 895), (905, 995)]
    items = [SimpleNamespace(kind="char", y0=a, y1=b, x0=15, x1=85) for a, b in wrong]
    assert jg.reline_items(items, g, lambda per: None)
    assert [(i.y0, i.y1) for i in items] == [(0, 90), *true]
