# -*- coding: utf-8 -*-
"""`ref_error_table`（CV4 2026-12-02）：整理本系统性错字（全唐文 矒→髠，髠 U+9AE0）按书层字表拦，只拦表里的字。摆法同 test_seed_admit_ref_simplified_lib。"""
from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"
TAB = {"矒": "髠"}


def _run(tmp_path, monkeypatch, *, cands, align_char, params=None, verdict="unsure", op="replace", book_kw=None):
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, **(book_kw or {})), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict=verdict, cov=cands[0][1], wmax=19.3, candidates=cands)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align_char, align_op=op)], coord=[]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",), **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


#: 刻本一册（全唐文式，缺省版式）与写本一册（脉经／史記式，seg_impl=wenben）：同一份字表在两种版式上行为一致
BOOKS = [pytest.param({}, id="keben"), pytest.param({"seg_impl": "wenben"}, id="wenben")]


@pytest.mark.parametrize("bk", BOOKS)
def test_default_off_keeps_ref_char(tmp_path, monkeypatch, bk):
    r = _run(tmp_path, monkeypatch, cands=[("矒", 0.97), ("別", 0.90)], align_char="矒", book_kw=bk)
    assert r.admit and r.char == "矒"                       # 缺省空表：照整理本放（旧行为）
    assert "ref_error_table" not in r.evidence


@pytest.mark.parametrize("bk", BOOKS)
def test_hit_without_image_proof_goes_to_review(tmp_path, monkeypatch, bk):
    """整理本 矒 在表里、库不认 髠 → 不放、送审（端到端，match_replace 本要放 矒）。"""
    r = _run(tmp_path, monkeypatch, cands=[("矒", 0.97), ("別", 0.90)], align_char="矒", params={"ref_error_table": TAB}, book_kw=bk)
    assert not r.admit and r.channel is None
    assert "ref_error_table" in r.doubts
    assert r.evidence["ref_error_table"] == {"wrong": "矒", "true": "髠", "lib_top": "矒", "via": "none"}
    assert r.evidence["demoted_from"]["by"] == "ref_error_table"
    # autofix 开着、库首位不是真字：同样只送审
    r = _run(tmp_path, monkeypatch, cands=[("矒", 0.97), ("別", 0.90)], align_char="矒",
             params={"ref_error_table": TAB, "ref_error_table_autofix": True}, book_kw=bk)
    assert not r.admit and "ref_error_table" in r.doubts


def _rec(char="矒", **kw):
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
    return [ColumnAdmit(col=1, chars=[AdmitRec(id=CID, slot=SLOT, admit=True, channel="witness3", char=char,
                                               provenance="align", **kw)])]


def _m(verdict, cands):
    from open_guji_cv.products.kinds.recog import MatchRec
    return {CID: MatchRec(id=CID, slot=SLOT, verdict=verdict, cov=cands[0][1], candidates=cands)}


def test_pass_lib_top_true_char_only_review_by_default():
    """子开关 autofix 缺省关：库首位就是真字也只送审，不自动改字。"""
    from open_guji_cv.steps.seed_admit_lanes import _ref_error_pass
    out = _rec()
    p = SeedAdmitParams(ref_error_table=TAB)
    assert _ref_error_pass(p, out, _m("unsure", [("髠", 0.97)]), {CID: ("矒", "replace")}, {}) == 1
    r = out[0].chars[0]
    assert not r.admit and r.char == "矒" and "ref_error_table" in r.doubts
    assert r.evidence["ref_error_table"] == {"wrong": "矒", "true": "髠", "lib_top": "髠", "via": "none"}


def test_pass_lib_top_true_char_admits_true_when_autofix_on():
    from open_guji_cv.steps.seed_admit_lanes import _ref_error_pass
    out = _rec()
    p = SeedAdmitParams(ref_error_table=TAB, ref_error_table_autofix=True)
    assert _ref_error_pass(p, out, _m("unsure", [("髠", 0.97)]), {CID: ("矒", "replace")}, {}) == 0
    r = out[0].chars[0]
    assert r.admit and r.char == "髠" and r.channel == "witness3"
    assert r.evidence["ref_error_table"]["via"] == "lib"


def test_pass_demotes_when_lib_has_other_char_or_coord_ref():
    from open_guji_cv.steps.seed_admit_lanes import _ref_error_pass
    p = SeedAdmitParams(ref_error_table=TAB)
    out = _rec()
    assert _ref_error_pass(p, out, _m("diff", [("髧", 0.5)]), {}, {CID: "矒"}) == 1     # 只有坐标对位也算整理本来源
    r = out[0].chars[0]
    assert not r.admit and r.channel is None and "ref_error_table" in r.doubts
    assert r.evidence["ref_error_table"]["lib_top"] == "髧"


def test_pass_skips_human_and_non_ref_sourced():
    from open_guji_cv.steps.seed_admit_lanes import _ref_error_pass
    p = SeedAdmitParams(ref_error_table=TAB)
    out = _rec(); out[0].chars[0].provenance = "human"
    assert _ref_error_pass(p, out, _m("unsure", [("髧", 0.9)]), {CID: ("矒", "replace")}, {}) == 0 and out[0].chars[0].admit
    out = _rec()          # 放行字 矒 不是整理本给的（整理本是别的字）→ 不碰
    assert _ref_error_pass(p, out, _m("unsure", [("髧", 0.9)]), {CID: ("蒙", "replace")}, {}) == 0 and out[0].chars[0].admit


@pytest.mark.parametrize("bk", BOOKS)
def test_only_listed_chars_touched(tmp_path, monkeypatch, bk):
    r = _run(tmp_path, monkeypatch, cands=[("蒙", 0.97), ("別", 0.90)], align_char="蒙", params={"ref_error_table": TAB}, book_kw=bk)
    assert r.admit and r.char == "蒙" and "ref_error_table" not in r.evidence
    # 整理本原有的 髡 U+9AE1 不是表里的字
    r = _run(tmp_path, monkeypatch, cands=[("髡", 0.97), ("別", 0.90)], align_char="髡", params={"ref_error_table": TAB}, book_kw=bk)
    assert r.admit and r.char == "髡" and "ref_error_table" not in r.evidence


@pytest.mark.parametrize("bk", BOOKS)
def test_lib_same_on_wrong_char_is_image_proof(tmp_path, monkeypatch, bk):
    """库 same 且首位就是 矒（图证认它）：表不拦。"""
    r = _run(tmp_path, monkeypatch, cands=[("矒", 0.995), ("別", 0.80)], align_char="矒", verdict="same",
             params={"ref_error_table": TAB}, op="equal", book_kw=bk)
    assert r.admit and r.char == "矒" and "ref_error_table" not in r.evidence


def test_param_hash_neutral_and_validation():
    assert "ref_error_table" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert SeedAdmitParams(ref_error_table=TAB).model_dump()["ref_error_table"] == TAB
    assert "ref_error_table" in SeedAdmitParams(ref_error_table=TAB).model_dump(mode="json", context={"hash": True})
    assert "ref_error_table_autofix" not in SeedAdmitParams(ref_error_table=TAB).model_dump(mode="json", context={"hash": True})
    assert SeedAdmitParams(ref_error_table=TAB, ref_error_table_autofix=True).model_dump(
        mode="json", context={"hash": True})["ref_error_table_autofix"] is True
    assert "髠" == "髠" and "髡" == "髡"
    for bad in ({"矒矒": "髠"}, {"矒": "矒"}, {"矒": ""}):
        with pytest.raises(ValueError):
            SeedAdmitParams(ref_error_table=bad)
