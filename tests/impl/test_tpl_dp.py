# -*- coding: utf-8 -*-
"""卷首页题列字形模板 DP（WYG P0-D）：`impl/wenben/tpl_dp` 的单元测试，全自造数据。"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from open_guji_cv.impl.wenben import tpl_dp


def _glyph(ch: str, size: int = 96) -> np.ndarray:
    """用 PIL 默认字体画一个「字」（只要笔画形状彼此不同，不依赖 CJK 字体）。"""
    rng = np.random.default_rng(ord(ch))
    m = np.zeros((size, size), bool)
    for _ in range(5):                      # 随机几道粗笔画，每个字不同
        y0, x0 = rng.integers(8, size - 8, 2)
        y1, x1 = rng.integers(8, size - 8, 2)
        n = max(abs(y1 - y0), abs(x1 - x0)) + 1
        for t in np.linspace(0, 1, n):
            y, x = int(y0 + (y1 - y0) * t), int(x0 + (x1 - x0) * t)
            m[max(0, y - 3):y + 4, max(0, x - 3):x + 4] = True
    return m


def _column(chars: str, pitch: int = 110, size: int = 96, top: int = 40, h: int | None = None):
    h = h or top + pitch * len(chars) + 60
    ink = np.zeros((h, size + 20), bool)
    for i, ch in enumerate(chars):
        y = top + i * pitch
        ink[y:y + size, 10:10 + size] = _glyph(ch, size)
    return ink


def _bank(chars: str) -> dict:
    out = {}
    for ch in set(chars):
        r = tpl_dp.norm_crop(_glyph(ch))
        out[ch] = [r]
    return out


def test_norm_crop_small_ink_none():
    assert tpl_dp.norm_crop(np.zeros((10, 10), bool)) is None


def test_dp_finds_windows_in_order():
    chars = "甲乙丙丁戊"
    ink = _column(chars)
    got = tpl_dp.dp_column(ink, chars, em=110.0, bank=_bank(chars))
    assert got is not None
    cuts, avg, cell_cost = got
    assert len(cuts) == len(chars)
    cells = tpl_dp.windows_to_cells(ink, cuts, 110.0, ink.shape[0])
    for i, (a, b) in enumerate(cells):
        top = 40 + i * 110
        assert a <= top + 20 and b >= top + 76, (i, a, b)      # 格盖住字身（窗内墨紧框外延、取相邻窗中点）
        assert i == 0 or a == cells[i - 1][1]                  # 格线相接、不乱序
    assert avg < 0.3 and tpl_dp.accept(avg, cell_cost)


def test_dp_ignores_stain_in_gap():
    """字间一小块印泥斑点：窗不该把它吞进某字的窗里撑高。"""
    chars = "甲乙丙丁"
    ink = _column(chars)
    ink[40 + 96 + 3:40 + 96 + 9, 30:44] = True          # 甲乙之间一小块斑
    cuts, avg, cell_cost = tpl_dp.dp_column(ink, chars, 110.0, _bank(chars))
    cells = tpl_dp.windows_to_cells(ink, cuts, 110.0, ink.shape[0])
    assert len(cells) == 4
    assert all(0.5 * 110 <= b - a <= 1.4 * 110 + 1 for a, b in cells)


def test_wrong_chars_rejected_by_cost_gate():
    """参校字串与墨对不上（每字的模板都不像）：代价闸不通过。"""
    ink = _column("甲乙丙丁")
    got = tpl_dp.dp_column(ink, "戊己庚辛", 110.0, _bank("戊己庚辛"))
    assert got is not None
    cuts, avg, cell_cost = got
    assert not tpl_dp.accept(avg, cell_cost, max_cost=0.5)


def test_head_tail_cap():
    """首尾格高不超过 head_cap×em（首尾外延不被远处斑点撑高）。"""
    ink = _column("甲乙丙丁", top=300)
    ink[5:15, 20:60] = True                             # 列顶远处一块斑
    cuts = [(300 + i * 110, 300 + i * 110 + 96) for i in range(4)]
    cells = tpl_dp.windows_to_cells(ink, cuts, 110.0, ink.shape[0], head_cap=1.4)
    assert cells[0][1] - cells[0][0] <= 1.4 * 110 + 1
    assert cells[-1][1] - cells[-1][0] <= 1.4 * 110 + 1


def test_windows_pitch_sparse_vs_dense():
    dense = _column("甲乙丙丁", pitch=100)
    sparse = _column("甲乙丙丁", pitch=200)
    cd = [(40 + i * 100, 40 + i * 100 + 96) for i in range(4)]
    cs = [(40 + i * 200, 40 + i * 200 + 96) for i in range(4)]
    assert tpl_dp.windows_pitch(dense, cd) < 1.3 * 110 < tpl_dp.windows_pitch(sparse, cs)


def test_load_bank_without_db_is_empty(tmp_path):
    bank = tpl_dp.load_bank(tmp_path / "none.db", "fp", {"甲"})
    assert bank == {"甲": []}


def test_empty_window_and_outside_ink_guards():
    """参校字串比真字多：多出的字被摆进无墨区（空窗），或窗整体下移漏掉列首真字（窗外笔画块），两种都要能识别。"""
    ink = _column("甲乙丙", top=40, h=900)
    ink[600:604, 40:44] = True                           # 无墨区里一点碎墨（不是笔画块）
    full = [(40 + i * 110, 40 + i * 110 + 100) for i in range(3)]
    assert tpl_dp.empty_windows(ink, full, 110.0) == []
    assert tpl_dp.outside_frac(ink, full, 110.0) < 0.01
    more = full + [(500 + i * 110, 600 + i * 110) for i in range(2)]      # 多出的两个窗落在空白处
    assert tpl_dp.empty_windows(ink, more, 110.0) == [3, 4]
    shifted = [(150, 250), (260, 360), (370, 470)]                        # 窗整体下移，漏了第一个真字
    assert tpl_dp.outside_frac(ink, shifted, 110.0) > 0.25
    assert tpl_dp.outside_frac(ink, full, 110.0) < 0.01
