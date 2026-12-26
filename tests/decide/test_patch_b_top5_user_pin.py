# -*- coding: utf-8 -*-
"""PATCH B 第一批 Top 5 纯退审闸统一改调 `core.ruling_class.is_user_pin(rec)` 的回归测试。

覆盖 5 处判断：
1. `_seg_box_pass`（字框几何闸）
2. `_flat_bar_pass`（单横扁条 `一二三丁`）
3. `_flat_bar_pass`（竖条残段 `十卜`）
4. `_foreign_hold_pass`（字框外来墨高置信闸）
5. `_ring_guard_pass`（圈形守卫；对非 user 级的 human 标记格只退审，不盲改放 ○）
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import seed_admit_cell_state as scs


def _ring(n: int = 60, r: int = 22, t: int = 4) -> np.ndarray:
    yy, xx = np.mgrid[:n, :n]
    d = np.hypot(yy - n / 2, xx - n / 2)
    ink = (d >= r - t / 2) & (d <= r + t / 2)
    return np.where(ink, 0, 255).astype(np.uint8)


def _cell(i: int, y: float, h: float, w: float = 100.0, ink_ratio: float | None = None) -> dict:
    d = {"id": f"b:1:1:{i}", "cell_type": "char", "sub": None,
         "height": float(h), "width": float(w), "bbox_page": [0.0, float(y), float(w), float(y + h)]}
    if ink_ratio is not None:
        d["ink_ratio"] = ink_ratio
    return d


def _rec(cid: str, char: str, *, channel: str = "human", provenance: str = "human",
         evidence: dict | None = None, slot: int = 1) -> AdmitRec:
    return AdmitRec(
        id=cid, slot=slot, admit=True, char=char,
        channel=channel, provenance=provenance,
        doubts=[], evidence=dict(evidence or {}),
    )


def _three_pins(cid_prefix: str, char: str) -> tuple[AdmitRec, AdmitRec, AdmitRec]:
    user = _rec(f"{cid_prefix}:1", char, evidence={"pin_level": "human"}, slot=1)
    ai = _rec(f"{cid_prefix}:2", char, evidence={"pin_level": "ai"}, slot=2)
    unknown = _rec(f"{cid_prefix}:3", char, evidence={}, slot=3)
    return user, ai, unknown


def test_seg_box_pass_user_pin_only():
    user, ai, unknown = _three_pins("b:1:1", "山")
    bad = {r.id: ["frame_line"] for r in (user, ai, unknown)}
    ctx = NS(log=lambda s: None)
    n = scs._seg_box_pass(ctx, 1, [ColumnAdmit(col=1, chars=[user, ai, unknown])], ("frame_line",), bad)
    assert n == 2
    assert user.admit and user.channel == "human" and not user.doubts and "seg_box" not in user.evidence
    for r in (ai, unknown):
        assert not r.admit and r.channel is None and r.provenance == ""
        assert "seg_defect" in r.doubts and r.evidence["seg_box"] == ["frame_line"]
        assert r.evidence["seg_kind"] == "frame_residue"
        assert r.evidence["demoted_from"]["by"] == "seg_box_check"


def test_flat_bar_pass_single_bar_user_pin_only():
    # 8 格主列，前 3 格为极薄横条（h=8 vs 中位数 100 → thin）
    cells = [_cell(i, i * 120.0, 100.0) for i in range(1, 9)]
    for i in (0, 1, 2):
        cells[i] = _cell(i + 1, (i + 1) * 120.0, 8.0, w=70.0)
    user, ai, unknown = _three_pins("b:1:1", "一")
    ctx = NS(product=lambda kind, page: {"columns": [{"col": 1, "chars": cells}]}, log=lambda s: None)
    n = scs._flat_bar_pass(ctx, 1, [ColumnAdmit(col=1, chars=[user, ai, unknown])])
    assert n == 2
    assert user.admit and user.channel == "human" and not user.doubts and "flat_bar" not in user.evidence
    for r in (ai, unknown):
        assert not r.admit and r.channel is None and r.provenance == ""
        assert r.doubts == ["seg_defect", "flat_bar"] and r.evidence["flat_bar"] == ["thin"]
        assert r.evidence["demoted_from"]["by"] == "flat_bar"


def test_flat_bar_pass_thick_bar_checks_non_user_human():
    # 无整理本背书的宽扁浓墨黑条（thick_bar）：AI 钉与未知级别 human 不再豁免，用户亲裁仍豁免
    cells = [_cell(i, i * 120.0, 40.0, w=150.0, ink_ratio=0.5) for i in range(1, 4)]
    user, ai, unknown = _three_pins("b:1:1", "一")

    def prod(kind, page):
        if kind == "align_ref":
            return NS(chars=[], coord=[])
        return {"columns": [{"col": 1, "chars": cells}]}

    ctx = NS(product=prod, log=lambda s: None)
    n = scs._flat_bar_pass(ctx, 1, [ColumnAdmit(col=1, chars=[user, ai, unknown])])
    assert n == 2
    assert user.admit
    for r in (ai, unknown):
        assert not r.admit and r.evidence["flat_bar"] == ["thick_bar"]


def test_flat_bar_pass_vbar_user_pin_only():
    # 竖条残段：十／卜 且宽/高 < 0.3
    cells = [_cell(1, 0, 120.0, w=14.0), _cell(2, 140, 120.0, w=14.0), _cell(3, 280, 120.0, w=14.0)]
    user = _rec("b:1:1:1", "十", evidence={"pin_level": "human"}, slot=1)
    ai = _rec("b:1:1:2", "十", evidence={"pin_level": "ai"}, slot=2)
    unknown = _rec("b:1:1:3", "卜", evidence={}, slot=3)
    ctx = NS(product=lambda kind, page: {"columns": [{"col": 1, "chars": cells}]}, log=lambda s: None)
    n = scs._flat_bar_pass(ctx, 1, [ColumnAdmit(col=1, chars=[user, ai, unknown])])
    assert n == 2
    assert user.admit and user.channel == "human" and not user.doubts and "flat_bar" not in user.evidence
    for r in (ai, unknown):
        assert not r.admit and r.channel is None and r.provenance == ""
        assert r.doubts == ["seg_defect", "flat_bar"] and r.evidence["flat_bar"] == ["vbar"]
        assert r.evidence["demoted_from"]["by"] == "flat_bar"


def test_foreign_hold_pass_user_pin_only():
    user, ai, unknown = _three_pins("b:1:1", "乙")
    holds = {r.id: {"nb": 0.45, "out": 0.0, "hl_rows": 0} for r in (user, ai, unknown)}
    ctx = NS(log=lambda s: None)
    n = scs._foreign_hold_pass(ctx, 1, [ColumnAdmit(col=1, chars=[user, ai, unknown])], holds)
    assert n == 2
    assert user.admit and user.channel == "human" and not user.doubts and "foreign_ink" not in user.evidence
    for r in (ai, unknown):
        assert not r.admit and r.channel is None and r.provenance == ""
        assert r.doubts == ["seg_defect"] and r.evidence["seg_kind"] == "bleed"
        assert r.evidence["demoted_from"]["by"] == "foreign_hold"


@pytest.mark.parametrize("ref_char", ["宋", "○", None])
def test_ring_guard_pass_user_pin_exempt_and_non_user_only_demotes(monkeypatch, ref_char):
    """圈形守卫：用户亲裁豁免；AI 钉与未知级别 human 退回待审且不盲改放 ○（保留原 rec.char）。"""
    ring = _ring()
    user, ai, unknown = _three_pins("b:1:1", "宋")
    machine = _rec("b:1:1:4", "宋", channel="match_ref", provenance="match", evidence={}, slot=4)
    monkeypatch.setattr("open_guji_cv.steps.seed_admit_common._page_patch",
                        lambda ctx, page, col, slot, sub: ring)
    amap = {r.id: (ref_char, "equal") for r in (user, ai, unknown, machine)} if ref_char else {}
    n_new, n_back = scs._ring_guard_pass(
        NS(), 1, NS(patch_missing="raise"),
        [ColumnAdmit(col=1, chars=[user, ai, unknown, machine])],
        amap, {}, {}, {},
    )
    assert n_new == 0
    assert user.admit and user.channel == "human" and user.char == "宋" and "ring_guard" not in user.evidence
    for r in (ai, unknown):
        assert not r.admit and r.channel is None and r.provenance == ""
        assert r.char == "宋" and "symbol" in r.doubts
        assert r.evidence["ring_guard"]["via"] == "hold"
        assert r.evidence["demoted_from"]["by"] == "ring_guard"
    if ref_char in ("○", None):
        assert n_back == 2
        assert machine.admit and machine.channel == "symbol_shape" and machine.char == "○"
    else:
        assert n_back == 3
        assert not machine.admit and machine.char == "宋" and "symbol" in machine.doubts
