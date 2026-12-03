# -*- coding: utf-8 -*-
"""雙行小注密排分行（`jiazhu_split.dense_rows`，`row_segment.jiazhu_dense_rows`）：先判与大字同距，再谈另切。自己造行。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as js

P = 100.0          # 大字格距
W = 40             # 一行的宽


def _row(blocks: list[tuple[int, int]], height: int = 460, top: int = 30) -> np.ndarray:
    """一行布尔墨图：`blocks`＝各字墨的 (y0, y1)，相对段顶。"""
    ink = np.zeros((height, W), bool)
    for y0, y1 in blocks:
        ink[top + y0:top + y1, 6:W - 6] = True
    return ink


def _even(n: int, length: int = 400, fill: float = 0.8) -> list[tuple[int, int]]:
    """段里等距排 n 个字，每字占字距的 `fill`。"""
    p = length / n
    return [(int(i * p + p * (1 - fill) / 2), int(i * p + p * (1 + fill) / 2)) for i in range(n)]


def _counts(got):
    return {s: len(c) - 1 for s, c in got.items()}


def test_same_pitch_rows_are_left_alone():
    """小字与大字同距（每格一字）：不另切。"""
    inks = {"a": _row(_even(4)), "b": _row(_even(4))}
    assert js.dense_rows(inks, 30, 430, 4, P) is None


def test_same_pitch_with_inner_gaps_is_left_alone():
    """「三」「二」这类自己带横白缝的字：按大字格数切得规整就不另切（脉经 1:54:6「三」曾被原钩子劈开）。"""
    three = [(105, 125), (140, 160), (175, 195)]            # 第 2 格是「三」：三横、两道白缝
    inks = {"a": _row([(10, 90)] + three + [(210, 290), (310, 390)]), "b": _row(_even(4))}
    assert js.dense_rows(inks, 30, 430, 4, P) is None


def test_dense_rows_get_their_own_count():
    """4 个大字格里每行排了 6 个小字：两行都按 6 字切，切线落在字缝里。"""
    inks = {"a": _row(_even(6)), "b": _row(_even(6))}
    got = js.dense_rows(inks, 30, 430, 4, P)
    assert got is not None and _counts(got) == {"a": 6, "b": 6}
    for cuts in got.values():
        assert cuts[0] == 30.0 and cuts[-1] == 430.0 and cuts == sorted(cuts)
        rows = inks["a"].sum(axis=1)
        assert all(rows[int(round(y))] == 0 for y in cuts[1:-1])


def test_partner_row_follows_the_dense_row():
    """一行密排（6 字），另一行「一曰」并着看像同距（4 块）：另一行也按密排切，字数在 ±1 里挑。"""
    yi_yue = [(4, 14), (22, 96)]                              # 「一」贴着「曰」，合起来正好一个大字格
    b = yi_yue + [(104, 196), (204, 296), (304, 396)]
    assert js.dense_rows({"b": _row(b)}, 30, 430, 4, P) is None          # 单看这一行：同距
    got = js.dense_rows({"a": _row(_even(6)), "b": _row(b)}, 30, 430, 4, P)
    assert got is not None and _counts(got)["a"] == 6 and _counts(got)["b"] in (5, 6, 7)


def test_short_tail_row_gets_blank_cells():
    """密排段里字少的那一行（行尾空着）：照密排字距切，空的那截成空格。"""
    got = js.dense_rows({"a": _row(_even(6)), "b": _row(_even(6)[:4])}, 30, 430, 4, P)
    assert got is not None and _counts(got)["a"] == 6 and _counts(got)["b"] in (5, 6, 7)
    assert "b" in got


def test_single_grid_group_and_empty_rows():
    """只占 1 个大字格的段看不出字距，不接；没墨的行不在返回里。"""
    assert js.dense_rows({"a": _row(_even(2, 110), top=30)}, 30, 140, 1, P) is None
    got = js.dense_rows({"a": _row(_even(6)), "b": np.zeros((460, W), bool)}, 30, 430, 4, P)
    assert got is not None and set(got) == {"a"}


def test_pitch_outside_dense_range_is_left_alone():
    """不规整但字距仍接近大字格距（多 1 字也超出密排字距上限）：不另切（脉经 2:6:9 整列小注 20 格多切成 21 的那种）。"""
    blocks = [(int(i * 100 + 8 + (12 if i % 2 else -6)), int(i * 100 + 88 + (12 if i % 2 else -6))) for i in range(10)]
    ink = _row(blocks, height=1060)
    assert js.dense_rows({"a": ink}, 30, 1030, 10, P) is None
