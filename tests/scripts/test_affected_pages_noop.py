# -*- coding: utf-8 -*-
"""scripts/affected_pages.py：叠上去参数不变的页级开关不写页行（缺省已开的开关，如 cell_shrink.patch_line_erase）。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import open_guji_cv.steps  # noqa: F401  —— 注册各步
from open_guji_cv.core.step import STEPS
from open_guji_cv.steps.cell_shrink import CellShrinkParams

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("affected_pages_script", ROOT / "scripts" / "affected_pages.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


class _Ctx:
    def __init__(self, params):
        self._p = params

    def params_for(self, step):
        return self._p


def _sw():
    return {"cell_shrink": {"patch_line_erase": [3, 4, 5]}}


def test_default_on_switch_is_noop():
    ctx = _Ctx(CellShrinkParams())
    skip = M.noop_switches(ctx, _sw())
    assert skip == {("cell_shrink", "patch_line_erase")}
    assert M.to_jsonl_lines("1", _sw(), "t", skip) == []


def test_switch_off_by_book_is_kept():
    """书层写 false 关了：页行 `{}` 才是真的在这些页打开，必须照写。"""
    ctx = _Ctx(CellShrinkParams(patch_line_erase=False))
    skip = M.noop_switches(ctx, _sw())
    assert skip == set()
    lines = M.to_jsonl_lines("1", _sw(), "t", skip)
    assert len(lines) == 1 and '"patch_line_erase": {}' in lines[0]


def test_unknown_params_fall_back_to_writing():
    class _Boom:
        def params_for(self, step):
            raise RuntimeError("没有参数")
    assert M.noop_switches(_Boom(), _sw()) == set()
