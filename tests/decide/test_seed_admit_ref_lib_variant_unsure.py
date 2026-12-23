# -*- coding: utf-8 -*-
"""异体放行库判 unsure 不放（CV4 12-23，全上古文 008／020 换包核对）：ref_lib／context 放库里的异体字、整理本才是刻的字
（霍→靃、眾→衆、壽→夀、隱→隠），放行字≠整理本字、两字同义、库判不是 same → 待审，疑问码 ref_lib_variant_unsure（待审原因同 ref_lib_variant）。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, CoordRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"


def _run(tmp_path, monkeypatch, *, cands, align, verdict, cov, coord=None):
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, seg_impl="wenben"), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict=verdict, cov=cov, wmax=1.5, candidates=cands, guard=None)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align, align_op="replace")],
        coord=[CoordRec(id=CID, col=COL, slot=SLOT, ref_char=coord)] if coord else []))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",),
                                                   "admit_rules": {"ref_only_form": "pass"}})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_unsure_variant_release_goes_review(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("衆", 0.9217), ("眾", 0.90)], align="眾", verdict="unsure", cov=0.9217)
    assert not r.admit and "ref_lib_variant_unsure" in r.doubts


def test_same_variant_release_kept(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("衆", 0.99), ("眾", 0.90)], align="眾", verdict="same", cov=0.99)
    assert "ref_lib_variant_unsure" not in r.doubts     # 库判 same 的异体放行不在这条里，照旧


def test_same_char_as_ref_untouched(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("眾", 0.93), ("衆", 0.90)], align="眾", verdict="unsure", cov=0.93)
    assert r.admit and r.char == "眾" and "ref_lib_variant_unsure" not in r.doubts


def test_coord_ref_equals_char_not_retired(tmp_path, monkeypatch):
    """坐标对位的整理本字＝放行字：整理本有一路支持放行字，不退（CV2 本地重跑：008:129:13:9 歲、020:76:7:25 發 被连带退）。"""
    r = _run(tmp_path, monkeypatch, cands=[("衆", 0.9217), ("眾", 0.90)], align="眾", verdict="unsure", cov=0.9217, coord="衆")
    assert "ref_lib_variant_unsure" not in r.doubts
    r = _run(tmp_path / "x", monkeypatch, cands=[("衆", 0.9217), ("眾", 0.90)], align="眾", verdict="unsure", cov=0.9217, coord="眾")
    assert not r.admit and "ref_lib_variant_unsure" in r.doubts
