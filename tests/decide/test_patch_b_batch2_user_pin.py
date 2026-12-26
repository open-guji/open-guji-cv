# -*- coding: utf-8 -*-
"""PATCH B 第二批 7 处剩余 A 类闸（灰度开关 `GUJI_PIN_STRICT_BATCH2=1`）回归测试。

覆盖 7 处函数：
1. `_jiazhu_uneven_pass`（雙行小注分法不均闸）
2. `_symbol_review_pass`（特殊符号送审）
3. `_seal_blank_flip`（盖章空栏判空；开开关时非 user 级 human 只退审、不清字、不标 coord_blank）
4. `_symbol_shape_pass`（符号圈通道；开开关时非 user 级 human 只退审、不改放 ○）
5. `table_hold_pass`（表格页退审闸）
6. `alt_noref_pass`（备选列无对位字闸；修死保护，开开关后 `channel="human"` 非 user 级也入检）
7. `_ink_mark_pass`（格级墨迹记号；拆分支保护，开开关时非 user 级 human 只退审、不判 seal/blank_ink 非字、不清字）
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import seed_admit_cell_state as scs
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _ring(n: int = 60, r: int = 22, t: int = 4) -> np.ndarray:
    yy, xx = np.mgrid[:n, :n]
    d = np.hypot(yy - n / 2, xx - n / 2)
    ink = (d >= r - t / 2) & (d <= r + t / 2)
    return np.where(ink, 0, 255).astype(np.uint8)


def _rec(cid: str, char: str | None, *, channel: str = "human", provenance: str = "human",
         evidence: dict | None = None, doubts: list[str] | None = None,
         slot: int = 1, sub: str | None = None, admit: bool = True) -> AdmitRec:
    return AdmitRec(
        id=cid, slot=slot, sub=sub, admit=admit, char=char,
        channel=channel, provenance=provenance,
        doubts=list(doubts or []), evidence=dict(evidence or {}),
    )


def _three_pins(cid_prefix: str, char: str, *, sub: str | None = None) -> tuple[AdmitRec, AdmitRec, AdmitRec]:
    suf = sub or ""
    user = _rec(f"{cid_prefix}:1{suf}", char, evidence={"pin_level": "human"}, slot=1, sub=sub)
    ai = _rec(f"{cid_prefix}:2{suf}", char, evidence={"pin_level": "ai"}, slot=2, sub=sub)
    lib = _rec(f"{cid_prefix}:3{suf}", char, evidence={"pin_level": "library"}, slot=3, sub=sub)
    return user, ai, lib


def _set_flag(monkeypatch, on: bool) -> None:
    if on:
        monkeypatch.delenv("GUJI_PIN_STRICT_BATCH2", raising=False)
        monkeypatch.delenv("GUJI_PIN_LEVELS", raising=False)
    else:
        monkeypatch.setenv("GUJI_PIN_STRICT_BATCH2", "0")


def test_batch2_auto_disabled_when_pin_levels_off(monkeypatch):
    monkeypatch.delenv("GUJI_PIN_STRICT_BATCH2", raising=False)
    monkeypatch.delenv("GUJI_PIN_LEVELS", raising=False)
    assert scs._pin_strict_batch2_on() is True
    monkeypatch.setenv("GUJI_PIN_LEVELS", "0")
    assert scs._pin_strict_batch2_on() is False
    monkeypatch.delenv("GUJI_PIN_LEVELS", raising=False)
    monkeypatch.setenv("GUJI_PIN_STRICT_BATCH2", "0")
    assert scs._pin_strict_batch2_on() is False


# ── 1. _jiazhu_uneven_pass ────────────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_jiazhu_uneven_pass(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:4", "甲", sub="a")
    n = scs._jiazhu_uneven_pass(
        None, 5, [ColumnAdmit(col=4, chars=[user, ai, lib])],
        mmap={}, amap={}, coord={}, spans={4: [(1, 3)]},
    )
    assert user.admit and user.channel == "human" and not user.doubts
    if not strict:
        assert n == 0
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and not r.doubts
    else:
        assert n == 2
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "甲" and "jiazhu_uneven" in r.doubts
            assert r.evidence["seg_kind"] == "jiazhu_uneven"
            assert r.evidence["demoted_from"]["by"] == "jiazhu_uneven"


# ── 2. _symbol_review_pass ────────────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_symbol_review_pass(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    monkeypatch.setattr("open_guji_cv.steps.align_ref.topk_src_map", lambda *a, **kw: {})
    user, ai, lib = _three_pins("b:1:1", "○")
    ctx = NS(log=lambda s: None)
    n = scs._symbol_review_pass(ctx, 1, SeedAdmitParams(), [ColumnAdmit(col=1, chars=[user, ai, lib])], {}, {})
    assert user.admit and user.channel == "human" and not user.doubts
    if not strict:
        assert n == 0
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and not r.doubts
    else:
        assert n == 2
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "○" and "symbol" in r.doubts
            assert r.evidence["symbol"] == "○"
            assert r.evidence["demoted_from"]["by"] == "symbol_review"


# ── 3. _seal_blank_flip ───────────────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_seal_blank_flip_guardrail(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:1", "一")
    machine = _rec("b:1:1:4", "一", channel="context", provenance="context", evidence={}, slot=4)
    seal = {(1, i, ""): {"seal_score": 0.9, "overlap": 0.8} for i in (1, 2, 3, 4)}
    n = scs._seal_blank_flip([ColumnAdmit(col=1, chars=[user, ai, lib, machine])], seal, coord={})
    assert user.admit and user.channel == "human" and user.char == "一" and not user.doubts
    # 机器格照旧清字 + coord_blank
    assert not machine.admit and machine.char is None and "occluded" in machine.doubts
    assert machine.evidence["occluded"]["via"] == "coord_blank"
    assert machine.evidence["occluded"]["ref_blank"] is True
    if not strict:
        assert n == 1
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and r.char == "一" and not r.doubts
    else:
        assert n == 3
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "一"                                # 不清字
            assert "occluded" in r.doubts
            assert r.evidence["occluded"]["via"] == "none"       # 不标 coord_blank 判非字
            assert "ref_blank" not in r.evidence["occluded"]
            assert r.evidence["demoted_from"]["by"] == "seal_blank_flip"


# ── 4. _symbol_shape_pass ─────────────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_symbol_shape_pass_guardrail(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    ring = _ring()
    monkeypatch.setattr("open_guji_cv.steps.seed_admit_common._page_patch",
                        lambda ctx, page, col, slot, sub: ring)
    user, ai, lib = _three_pins("b:1:1", "口")
    machine = _rec("b:1:1:4", "口", channel="match_ref", provenance="match", evidence={}, slot=4)
    p = SeedAdmitParams()
    n = scs._symbol_shape_pass(
        NS(), 1, p, [ColumnAdmit(col=1, chars=[user, ai, lib, machine])],
        amap={r.id: ("○", "equal") for r in (user, ai, lib, machine)}, coord={}, patch_missing={},
    )
    assert n == 0
    assert user.admit and user.channel == "human" and user.char == "口" and "symbol_shape" not in user.evidence
    # 机器格照旧改放 ○
    assert machine.admit and machine.channel == "symbol_shape" and machine.char == "○"
    if not strict:
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and r.char == "口" and "symbol_shape" not in r.evidence
    else:
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "口"                                # 不改放 ○
            assert "symbol" in r.doubts
            assert r.evidence["symbol_shape"]["via"] == "hold"
            assert r.evidence["demoted_from"]["by"] == "symbol_shape"


# ── 5. table_hold_pass ────────────────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_table_hold_pass(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:100001", "甲")
    res = NS(columns=[ColumnAdmit(col=100001, chars=[user, ai, lib])])
    n = scs.table_hold_pass(NS(log=lambda s: None), 1, res)
    assert user.admit and user.channel == "human" and "table_hold" not in user.evidence
    if not strict:
        assert n == 0
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and "table_hold" not in r.evidence
    else:
        assert n == 2
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "甲" and r.evidence["table_hold"] == "human"
            assert r.evidence["demoted_from"]["by"] == "table_hold"


# ── 6. alt_noref_pass（死保护修正）────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
def test_alt_noref_pass_dead_guard_fixed(monkeypatch, strict):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:3", "土")
    match_ref = _rec("b:1:3:4", "文", channel="match_ref", provenance="match", evidence={}, slot=4)
    iron = _rec("b:1:3:5", "卜", channel="iron", provenance="iron", evidence={}, slot=5)
    res = NS(columns=[ColumnAdmit(col=3, chars=[user, ai, lib, match_ref, iron])], alt_cols=(3,))
    ref = NS(ref_kind="char", chars=[NS(id="b:1:3:9", align_char="有")], coord=[])
    n = scs.alt_noref_pass(NS(log=lambda s: None), 1, res, ref)
    assert user.admit and user.channel == "human" and not user.doubts
    assert match_ref.admit and match_ref.channel == "match_ref"   # 非 ALT_NOREF_CHANNELS 的机器通道仍不动
    assert not iron.admit and iron.evidence["alt_noref"] == "iron" and "seg_defect" in iron.doubts
    if not strict:
        assert n == 1
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and not r.doubts
    else:
        assert n == 3
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "土" and "seg_defect" in r.doubts
            assert r.evidence["alt_noref"] == "human"
            assert r.evidence["seg_kind"] == "alt_noref"
            assert r.evidence["demoted_from"]["by"] == "alt_noref"


# ── 7. _ink_mark_pass（拆分支保护）────────────────────────────────────────────

@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("mark", ["ink_seal", "ink_speck"])
def test_ink_mark_pass_noref_demote_only_for_non_user_human(monkeypatch, strict, mark):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:1", "朱")
    machine = _rec("b:1:1:4", "朱", channel="match_ref", provenance="match", evidence={}, slot=4)
    facts = ({r.id: {mark} for r in (user, ai, lib, machine)}, set())
    n = scs._ink_mark_pass(NS(log=lambda s: None), 1, [ColumnAdmit(col=1, chars=[user, ai, lib, machine])], amap={}, facts=facts)
    assert user.admit and user.channel == "human" and user.char == "朱" and not user.doubts
    # 机器格照旧判 seal / blank_ink 非字
    want_lane = "seal" if mark == "ink_seal" else "blank_ink"
    assert machine.admit and machine.channel == want_lane and machine.char is None
    if not strict:
        assert n == 0
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and r.char == "朱" and not r.doubts
    else:
        assert n == -2
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "朱"                                # 不清字、不改非字
            assert r.evidence["demoted_from"]["by"] == "ink_marks"
            assert "lane" not in r.evidence
            if mark == "ink_seal":
                assert "occluded" in r.doubts
                assert r.evidence["occluded"]["via"] == "ink_seal"
            else:
                assert "seg_defect" in r.doubts
                assert "ink_speck" in r.evidence["seg_box"]


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("mark", ["ink_seal", "ink_speck"])
def test_ink_mark_pass_with_ref_demotes_non_user_human(monkeypatch, strict, mark):
    _set_flag(monkeypatch, strict)
    user, ai, lib = _three_pins("b:1:1", "朱")
    machine = _rec("b:1:1:4", "朱", channel="match_ref", provenance="match", evidence={}, slot=4)
    facts = ({r.id: {mark} for r in (user, ai, lib, machine)}, set())
    amap = {r.id: ("甲", "equal") for r in (user, ai, lib, machine)}
    n = scs._ink_mark_pass(NS(log=lambda s: None), 1, [ColumnAdmit(col=1, chars=[user, ai, lib, machine])], amap=amap, facts=facts)
    assert user.admit and user.channel == "human" and user.char == "朱" and not user.doubts
    assert not machine.admit
    if mark == "ink_seal":
        assert machine.char == "甲" and "occluded" in machine.doubts
    else:
        assert machine.char == "朱" and "seg_defect" in machine.doubts
    if not strict:
        assert n == -1
        for r in (ai, lib):
            assert r.admit and r.channel == "human" and r.char == "朱" and not r.doubts
    else:
        assert n == -3
        for r in (ai, lib):
            assert not r.admit and r.channel is None and r.provenance == ""
            assert r.char == "朱"                                # 非 user 级 human 退审保留原字
            assert r.evidence["demoted_from"]["by"] == "ink_marks"
            if mark == "ink_seal":
                assert "occluded" in r.doubts
            else:
                assert "seg_defect" in r.doubts
