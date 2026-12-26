# -*- coding: utf-8 -*-
"""`context_hint_dissent`（2026-12-22 CV4，全上古文 001）：文意（context）通道放的字与 `align_ref.ref_hint`（gap_hint 按位置给的参校字）语义不同 → 不放，
记 doubt `ref_hint_dissent`（001 夹注格 又／反、立／泣、竹／財 等 10 格放错）。含夹注半格。自造数据。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_decision, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _LANE_HARD

BOOK, PAGE, COL = "tbook", 1, 1


def _run(tmp_path, monkeypatch, *, slot="10b", hint=None, params=None):
    cid = f"{BOOK}:{PAGE}:{COL}:{slot.rstrip('ab')}"      # 自造产物的格号不带 a/b 后缀
    sl = int(slot.rstrip("ab"))
    sub = slot[-1] if slot[-1] in "ab" else None
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False), monkeypatch=monkeypatch)
    # 第 99 格是本页读序最后一格（context_page_end 只拦它），被测格排在它前面
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=sl, sub=sub, verdict="unsure", cov=0.5, wmax=0.0, candidates=[]),
                                   dict(slot=99, verdict="unsure", cov=0.5, wmax=0.0, candidates=[])]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=sl, sub=sub, char="又", margin=0.9, source="context")]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True, ref_hint={cid: hint} if hint else {}))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "context_garble_guard": False, **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    return next(r for r in col.chars if r.slot == sl)


def test_context_admit_dissenting_hint_is_blocked_even_for_half_cell(tmp_path, monkeypatch):
    for slot in ("1", "1b"):
        r = _run(tmp_path, monkeypatch, slot=slot, hint="反")
        assert not r.admit and "ref_hint_dissent" in r.doubts, (slot, r.channel, r.doubts)
    assert "ref_hint_dissent" in _LANE_HARD


def test_off_no_hint_or_same_hint_admits(tmp_path, monkeypatch):
    import pytest
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(context_hint_dissent=False)
    for kw in (dict(hint=None), dict(hint="又")):
        r = _run(tmp_path, monkeypatch, **kw)
        assert r.admit and r.channel == "context" and r.char == "又", (kw, r.doubts)


def test_param_not_in_hash_when_default():
    from open_guji_cv.core.engine import params_hash
    assert params_hash(SeedAdmitParams()) == params_hash(SeedAdmitParams(context_hint_dissent=True))
    assert "context_hint_dissent" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})
