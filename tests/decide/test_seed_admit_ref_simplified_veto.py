# -*- coding: utf-8 -*-
"""`ref_simplified_veto`（CV4 2026-12-17，缺省开）：已放行、非人裁、放行字就是整理本字且是简体（纯简体清单，或库首位是它的繁体）→ 退回待审、不改字。
起因：脉经 2:29:2:13a／4:36:11:4b 现文本「实」（人裁「實」）。摆法照抄 test_seed_admit_ref_simplified_lib。"""
from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"


def _run(tmp_path, monkeypatch, *, cands, align_char, params=None, verdict="unsure", book_kw=None):
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, **(book_kw or {})), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict=verdict, cov=cands[0][1], wmax=19.3, candidates=cands)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align_char, align_op="replace")], coord=[]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",), "admit_rules": {"ref_only_form": "pass"}, **(params or {})})   # 只量通道本身；二期「整理本不能单独证明字形」另见 test_admit_score
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


#: 刻本一册（全唐文式，缺省版式）与写本一册（脉经／史記式，seg_impl=wenben）：同一份字表在两种版式上行为一致
BOOKS = [pytest.param({}, id="keben"), pytest.param({"seg_impl": "wenben"}, id="wenben")]


@pytest.mark.parametrize("bk", BOOKS)
def test_swap_to_library_traditional_e2e(tmp_path, monkeypatch, bk):
    """库首位「數」、整理本「数」（match_margin 照录简体）：关＝旧行为放简体，缺省开＝换成库首位繁体、保持放行。"""
    kw = dict(cands=[("數", 0.9465)], align_char="数", book_kw=bk)
    old = _run(tmp_path, monkeypatch, **kw, params={"ref_simplified_veto": False, "variant_tie_gap": 0.003})
    assert old.admit and old.char == "数"                           # 前提：关着时确实放简体（否则这条测试没意义）
    r = _run(tmp_path, monkeypatch, **kw)
    assert r.admit and r.char == "數" and r.channel == old.channel
    assert r.evidence["ref_simplified"] == {"char": "数", "to": "數", "via": "lib_swap"}


@pytest.mark.parametrize("bk", BOOKS)
def test_swap_all_channels_other_listed_chars(tmp_path, monkeypatch, bk):
    for simp, trad in (("蛰", "蟄"), ("装", "裝")):
        r = _run(tmp_path, monkeypatch, cands=[(trad, 0.9465)], align_char=simp, book_kw=bk)
        assert r.admit and r.char == trad, (simp, r.admit, r.char)


def _rec(char, cid="b:1:1:1"):
    from types import SimpleNamespace as NS
    return NS(id=cid, admit=True, char=char, provenance="match", channel="match_ref", doubts=[], evidence={})


def _m(cands, verdict="unsure"):
    from types import SimpleNamespace as NS
    return NS(candidates=cands, verdict=verdict, char=cands[0][0] if cands else None)


def _pass(rec, m, ref, **kw):
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _ref_simplified_pass
    p = SeedAdmitParams(**kw)
    out = [NS(chars=[rec])]
    n = _ref_simplified_pass(p, out, {rec.id: m} if m is not None else {}, {rec.id: (ref, "replace")}, {}, VariantMap.load())
    return n


def test_demote_when_lib_top_is_not_the_traditional():
    """清单字、库首位不是它的繁体（库里没有繁体候选）→ 退回待审，不改字。"""
    rec = _rec("装")
    n = _pass(rec, _m([("別", 0.97)]), "装")
    assert n == 1 and not rec.admit and rec.channel is None and rec.char == "装"
    assert rec.doubts == ["ref_simplified"]
    assert rec.evidence["ref_simplified"] == {"char": "装", "lib_top": "別", "via": "list"}
    assert rec.evidence["demoted_from"] == {"channel": "match_ref", "by": "ref_simplified"}


def test_demote_non_list_char_with_traditional_top_but_lib_diff():
    """强简体字（实）：库首位是繁体「實」但库判 diff → 不换字、退回待审。"""
    rec = _rec("实")
    n = _pass(rec, _m([("實", 0.6)], verdict="diff"), "实")
    assert n == 1 and not rec.admit and rec.evidence["ref_simplified"]["via"] == "lib_diff"


def test_lib_same_top_is_the_char_still_goes_to_review():
    """库判 same 且首位就是这个字本身：字形库被回填污染时 same 靠不住（汉书 17:118:6:8a 奂、35:45:5:1 惨 局部重算没拦），
    所以不豁免、一律送审；刻形本就是简俗写的格（脉经 4:8:2:1 粮、4:72:6:17 热）也送审让人看图认，不强换繁体。"""
    rec = _rec("粮")
    assert _pass(rec, _m([("粮", 0.99), ("糧", 0.9)], verdict="same"), "粮") == 1 and not rec.admit and rec.char == "粮"
    assert rec.evidence["ref_simplified"] == {"char": "粮", "lib_top": "粮", "via": "list"}
    rec = _rec("奂")                                               # 库 unsure、首位是自己（污染）：同样送审
    assert _pass(rec, _m([("奂", 0.9666)], verdict="unsure"), "奂") == 1 and not rec.admit


def test_human_and_non_ref_chars_untouched():
    rec = _rec("两"); rec.provenance = "human"; rec.channel = "human"
    assert _pass(rec, _m([("別", 0.97)]), "两") == 0 and rec.admit
    rec = _rec("两")                                                 # 放行字不是整理本字（整理本是別的字）
    assert _pass(rec, _m([("別", 0.97)]), "別") == 0 and rec.admit
    rec = _rec("實")                                                 # 繁体整理本字
    assert _pass(rec, _m([("實", 0.97)]), "實") == 0 and rec.admit


def test_switch_off_is_noop():
    rec = _rec("两")
    assert _pass(rec, _m([("別", 0.97)]), "两", ref_simplified_veto=False) == 0 and rec.admit


def test_default_on_and_not_in_dump():
    assert SeedAdmitParams().ref_simplified_veto is True
    d = SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "ref_simplified_veto" not in d                           # 缺省开不进 dump（同 edge_pair_follow_ref）
    assert SeedAdmitParams(ref_simplified_veto=False).model_dump()["ref_simplified_veto"] is False


def test_not_strong_list_untouched():
    """不在强简体字清单的字（黄 来 况 强：刻本通行或各书正文大量出现）→ 一律不动，哪怕库首位是别的字。"""
    for ch in "黄来况强":
        rec = _rec(ch)
        assert _pass(rec, _m([("別", 0.97)]), ch) == 0 and rec.admit and rec.char == ch, ch


@pytest.mark.parametrize("bk", BOOKS)
def test_demote_e2e_when_library_has_no_traditional(tmp_path, monkeypatch, bk):
    """强简体字「装」、库首位也是它自己（字形库被回填污染，verdict=unsure）、match_margin 本要放行：缺省开＝退回待审，doubt／evidence 带上简体字与库首位。"""
    kw = dict(cands=[("装", 0.9465)], align_char="装", book_kw=bk)
    old = _run(tmp_path, monkeypatch, **kw, params={"ref_simplified_veto": False, "variant_tie_gap": 0.003})
    assert old.admit and old.char == "装"
    r = _run(tmp_path, monkeypatch, **kw)
    assert not r.admit and r.channel is None and r.char == "装"
    assert "ref_simplified" in r.doubts
    assert r.evidence["ref_simplified"] == {"char": "装", "lib_top": "装", "via": "list"}
    assert r.pending_reason == "ref_simplified" and r.pending_reason_detail == "装/装"      # R05：待审原因与 detail（简体字/库首位）


def test_book_codepoints_fold_first():
    """书层 codepoints 先折叠（CV3／ZM 12-17，殿本 删→刪）：放行字被码位表统一、或与库首位经码位表同码 → 闸不动、不退审。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _ref_simplified_pass
    canon = {"删": "刪"}.get
    for top in ("刪",):                                       # 库首位繁体：码位表把 删 统一到 刪
        rec = _rec("删")
        n = _ref_simplified_pass(SeedAdmitParams(), [NS(chars=[rec])], {rec.id: _m([(top, 0.95)])}, {rec.id: ("删", "replace")}, {},
                                 VariantMap.load(), lambda c: canon(c, c))
        assert n == 0 and rec.admit and rec.char == "删" and "ref_simplified" not in rec.evidence, top   # 留给收尾落码位改成刪
    rec = _rec("删")                                           # 没配码位表：照旧拦
    assert _pass(rec, _m([("别", 0.95)]), "删") == 1 and not rec.admit


def test_codepoints_without_the_pair_does_not_skip_when_top_is_self():
    """v0.11.22 回归（GM2 史記 08 u21030、20 u22263 删）：书配了 codepoints 但不含这个字时，库首位＝自己不能因 canon(top)==canon(ch) 恒真而跳过闸。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _ref_simplified_pass
    for ch in ("删", "装", "单", "劲"):
        rec = _rec(ch)
        n = _ref_simplified_pass(SeedAdmitParams(), [NS(chars=[rec])], {rec.id: _m([(ch, 0.95)])}, {rec.id: (ch, "replace")}, {},
                                 VariantMap.load(), {"別": "别"}.get and (lambda c: {"別": "别"}.get(c, c)))
        assert n == 1 and not rec.admit, ch


def test_coord_only_ref_char_is_covered():
    """整理本字只来自坐标对位（amap 里没有这格）：同样进闸。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _ref_simplified_pass
    rec = _rec("装")
    n = _ref_simplified_pass(SeedAdmitParams(), [NS(chars=[rec])], {rec.id: _m([("装", 0.95)])}, {}, {rec.id: "装"}, VariantMap.load())
    assert n == 1 and not rec.admit


def test_ref_char_from_cell_context_counts():
    """现役对位与坐标对位都没给字、只有格上下文的整理本字（evidence.ref.char；史記 30 u7051 装，GM2 12-17）→ 同样当整理本字拦。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _ref_simplified_pass
    rec = _rec("装")
    rec.evidence = {"ref": {"char": "装"}}
    n = _ref_simplified_pass(SeedAdmitParams(), [NS(chars=[rec])], {rec.id: _m([("装", 0.97)])}, {rec.id: ("", "replace")}, {},
                             VariantMap.load())
    assert n == 1 and not rec.admit
    rec = _rec("装")                                           # 哪一路都没有整理本字：不是照录整理本，不拦
    assert _ref_simplified_pass(SeedAdmitParams(), [NS(chars=[rec])], {rec.id: _m([("装", 0.97)])}, {}, {}, VariantMap.load()) == 0


def test_book_extra_chars_wan():
    """书级追加字（MJ 脉经 2:28:8:4a 万→萬）：缺省 万 不在清单不动；书层 ref_simplified_veto_chars=("万",) 才拦／换繁体。"""
    rec = _rec("万")
    assert _pass(rec, _m([("萬", 0.9196)]), "万") == 0 and rec.admit and rec.char == "万"
    rec = _rec("万")
    assert _pass(rec, _m([("萬", 0.9196)]), "万", ref_simplified_veto_chars=("万",)) == 0 and rec.admit and rec.char == "萬"
    rec = _rec("万")                                         # 库没有繁体候选：退待审
    assert _pass(rec, _m([("葛", 0.85)]), "万", ref_simplified_veto_chars=("万",)) == 1 and not rec.admit


def test_extra_chars_not_in_dump_when_empty():
    d = SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "ref_simplified_veto_chars" not in d
    d = SeedAdmitParams(ref_simplified_veto_chars=("万",)).model_dump(mode="json", context={"hash": True})
    assert d["ref_simplified_veto_chars"] == ["万"]
