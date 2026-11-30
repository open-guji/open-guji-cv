# -*- coding: utf-8 -*-
"""框型声明（册配置 frame_layers）与切字剥线拆开：column_warp.top_layers、column_end.strip_layers（CV2 2026-11-29）。"""
from __future__ import annotations

from open_guji_cv.steps.column_end import ColumnEndParams
from open_guji_cv.steps.column_warp import ColumnWarpParams


def test_strip_layers_default_follows_frame_layers():
    p = ColumnEndParams()
    assert p.layers({}) == (1, 1)
    assert p.layers({"top": 2, "bottom": 2}) == (2, 2)
    assert "strip_layers" not in p.model_dump()


def test_strip_layers_overrides_one_side():
    p = ColumnEndParams(strip_layers={"top": 1})
    assert p.layers({"top": 2, "bottom": 2}) == (1, 2)
    assert p.model_dump()["strip_layers"] == {"top": 1}


def test_top_layers_not_dumped_when_unset():
    assert "top_layers" not in ColumnWarpParams().model_dump()
    assert ColumnWarpParams(top_layers=1).model_dump()["top_layers"] == 1
