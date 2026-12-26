# -*- coding: utf-8 -*-
"""`ref_hint_dissent`（2026-12-15 CV3，汉书整册重标查退步）：正文格有 `align_ref.ref_hint`（coord_dp 配出、没字形证据所以不进 coord 的整理本字），
参校类通道放的字与它语义不同 → 不放，记 doubt `ref_hint_dissent`。汉书 28:104:3:15 跼→躅（库里同页邻格的 躅 刻例把 跼 顶成 躅，现役 ngram 对位
取最左 equal）、29:96:8:15 筐 篋 互换。摆法同 `test_seed_admit_ref_lib_coord_dissent.py`。自造数据。
"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _LANE_HARD

BOOK, PAGE, COL = "tbook", 1, 1


def _run(tmp_path, monkeypatch, *, slot="15", hint=None, params=None, cands=None):
    cid = f"{BOOK}:{PAGE}:{COL}:{slot}"
    cands = cands or [("躅", 0.9547), ("蹻", 0.938)]
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False), monkeypatch=monkeypatch)
    sl = int(slot.rstrip("ab"))
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=sl, sub=(slot[-1] if slot[-1] in "ab" else None), verdict="unsure",
                                        cov=cands[0][1], wmax=22.1, candidates=cands)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=cid, col=COL, slot=sl, sub=(slot[-1] if slot[-1] in "ab" else None),
                        align_char="躅", align_op="equal")],
        ref_hint={cid: hint} if hint else {}))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_hint_dissent_blocks(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, hint="跼")
    assert not r.admit and "ref_hint_dissent" in r.doubts, (r.channel, r.char, r.doubts)
    assert "ref_hint_dissent" in _LANE_HARD


def test_off_or_no_hint_or_same_hint_admits(tmp_path, monkeypatch):
    import pytest
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(ref_hint_dissent=False)
    for kw in (dict(hint=None), dict(hint="躅")):
        r = _run(tmp_path, monkeypatch, **kw)
        assert r.admit and r.char == "躅", kw


def test_half_cell_hint_ignored(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, slot="15b", hint="跼")
    assert "ref_hint_dissent" not in r.doubts


def test_param_not_in_hash_when_default():
    from open_guji_cv.core.engine import params_hash
    assert params_hash(SeedAdmitParams()) == params_hash(SeedAdmitParams(ref_hint_dissent=True))
    d = SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "ref_hint_dissent" not in d
