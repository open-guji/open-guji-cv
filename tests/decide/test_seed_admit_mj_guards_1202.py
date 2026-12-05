# -*- coding: utf-8 -*-
"""`match_ref_nm_gap`（脉经 1:24:11:13 干/千）：match_ref 遇 never_match 护栏且库第二名差距太小时只送审，缺省关。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"


def _run(tmp_path, monkeypatch, *, cands, guard, params=None):
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, seg_impl="wenben"), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict="unsure", cov=cands[0][1], wmax=1.5, candidates=cands, guard=guard)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=cands[0][0], align_op="equal")], coord=[]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",), **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_default_off_keeps_match_ref(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard="never_match")
    assert r.channel == "match_ref" and r.char == "干"


def test_gap_small_goes_review(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard="never_match",
             params={"match_ref_nm_gap": 0.01})
    assert not r.admit and "match_ref_nm_gap" in r.doubts


def test_gap_large_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.95)], guard="never_match",
             params={"match_ref_nm_gap": 0.01})
    assert r.channel == "match_ref"


def test_no_guard_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard=None,
             params={"match_ref_nm_gap": 0.01})
    assert r.channel == "match_ref"


def _run_ctx(tmp_path, monkeypatch, *, cands, align, ctx_char, params=None, guard=None, op="replace"):
    from helpers import page_decision
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, seg_impl="wenben"), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict="unsure", cov=cands[0][1], wmax=9.0, candidates=cands, guard=guard)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align, align_op=op)], coord=[]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, char=ctx_char, margin=0.77, source="context",
                                        ranked=[[ctx_char, 0.89]], used_context=True)]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",), **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_ref_ctx_lib_dissent(tmp_path, monkeypatch):
    c = dict(cands=[("大", 0.990), ("太", 0.927)], align="太", ctx_char="太")
    r0 = _run_ctx(tmp_path, monkeypatch, **c)
    r1 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True})
    assert r0.admit and r0.char == "太"                      # 缺省关＝旧行为
    assert not r1.admit and "ref_ctx_lib_dissent" in r1.doubts


def test_context_gap_book(tmp_path, monkeypatch):
    c = dict(cands=[("冐", 0.9889), ("胃", 0.9625)], align="胃", ctx_char="胃")
    r0 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True})
    r1 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True, "context_lib_dissent_gap_book": 0.02})
    assert r0.admit                                           # 差 .026 < 0.03，旧阈拦不到
    assert not r1.admit


def test_nm_gap_also_blocks_context(tmp_path, monkeypatch):
    c = dict(cands=[("干", 0.9983), ("千", 0.9905)], align="干", ctx_char="干", guard="never_match", op="equal")
    r0 = _run_ctx(tmp_path, monkeypatch, **c)
    r = _run_ctx(tmp_path, monkeypatch, **c, params={"match_ref_nm_gap": 0.01})
    assert r0.admit and not r.admit


def test_pure_pair_review_and_default_off(tmp_path, monkeypatch):
    kw = dict(cands=[("千", 0.998), ("干", 0.99)], guard="never_match")
    assert _run(tmp_path, monkeypatch, **kw).channel == "match_ref"
    r = _run(tmp_path, monkeypatch, params={"pure_meaning_pairs": ("千干",)}, **kw)
    assert not r.admit and "pure_meaning_pair" in r.doubts


def test_pure_pair_other_char_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("大", 0.998), ("干", 0.9)], guard=None,
             params={"pure_meaning_pairs": ("千干",)})
    assert r.channel == "match_ref"
