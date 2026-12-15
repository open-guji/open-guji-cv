# -*- coding: utf-8 -*-
"""`row_segment._step_guard`（2026-12-14，汉书 12:4:8、15:26:1）：整理本说夹注而图上不是夹注行时，
`jiazhu_step.apply` 把几格压进一两格高里切出碎条，整列后面的格号全错位；开了 `forced_jz_net_veto` 的书碰到碎条就退回切前。"""
from __future__ import annotations

from dataclasses import dataclass, field

from open_guji_cv.steps.row_segment import STEP_SLIVER, _step_guard


@dataclass
class C:
    slot: int
    y0: float
    y1: float
    kind: str = "jiazhu_a"


@dataclass
class R:
    cells: list = field(default_factory=list)


def _rows(heights, kind="jiazhu_a"):
    y, out = 0.0, []
    for i, h in enumerate(heights, start=1):
        out.append(C(i, y, y + h, kind))
        y += h
    return R(out)


def test_sliver_falls_back():
    r0 = _rows([115, 115, 115, 115, 115])
    r1 = _rows([40, 36, 27, 30, 28, 115])           # 12:4:8：5 格压进 176px
    got, fl = _step_guard(r0, r1, ["jiazhu_step：按整理本分法逐步切"], 115.0)
    assert got is r0 and "jiazhu_step_sliver" in fl[0]


def test_normal_step_kept():
    r0 = _rows([120, 120, 120, 120])
    r1 = _rows([112, 118, 116, 114])
    got, fl = _step_guard(r0, r1, ["jiazhu_step：按整理本分法逐步切"], 115.0)
    assert got is r1 and fl == ["jiazhu_step：按整理本分法逐步切"]


def test_sliver_already_in_pre_step_is_not_blamed():
    r0 = _rows([115, 115, 50])                      # 列尾本来就短（切前就有）
    r1 = _rows([112, 118, 50])
    got, _ = _step_guard(r0, r1, [], 115.0)
    assert got is r1


def test_unchanged_or_no_period():
    r0 = _rows([115, 30])
    assert _step_guard(r0, r0, ["x"], 115.0) == (r0, ["x"])
    r1 = _rows([30, 30])
    assert _step_guard(r0, r1, ["x"], None) == (r1, ["x"])


def test_threshold_constant():
    assert 0.5 <= STEP_SLIVER <= 0.7
