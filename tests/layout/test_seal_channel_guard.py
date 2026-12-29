# -*- coding: utf-8 -*-
"""U6: seal 通道自动放行护栏（`seal_channel_guard`）。

覆盖：
1. QTW 104:106:8:19..22 藏章被认成「宜其窒惕」且与邻列 6–7 重复 → 全部退回待审（seg_defect / seal_channel_guard, why=dup_run）；
2. QTW 097:170:9:22「一」无独立高置信非印章证据 → 退回待审（why=low_evidence）；
3. 重复片段即使带题列套语或高置信 lib+align 也仍被拦截；
4. 独立高置信非印章证据（align_ref equal + glyph_match same cov>=0.95 无护栏）且不重复 → 保留；
5. 盖章空栏（char=None）、用户人裁钉（pin_level=human）不动；AI 钉（pin_level=ai）照拦；
6. 已接进 `admit_gate.holds_downgrade_block`。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.admit_gate import holds_downgrade_block
from open_guji_cv.steps.seed_admit_cell_state import _seal_channel_guard_pass, seal_dup_run_ids
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _ctx():
    logs: list[str] = []
    return NS(
        logs=logs,
        log=logs.append,
        product=lambda kind, page: (_ for _ in ()).throw(KeyError(kind)),
        has_product=lambda kind, page: False,
    )


def _rec(col: int, slot: int, char: str | None, *, channel: str | None = "seal",
         prov: str = "seal", admit: bool = True, doubts=None, ev=None, book: str = "104", page: int = 106):
    return AdmitRec(
        id=f"{book}:{page}:{col}:{slot}",
        slot=slot,
        sub=None,
        admit=admit,
        channel=channel,
        char=char,
        provenance=prov,
        doubts=list(doubts if doubts is not None else (["lane_seal"] if channel == "seal" else [])),
        evidence=dict(ev if ev is not None else ({"occluded": {"via": "coord"}} if channel == "seal" else {})),
    )


def _match(char: str, cov: float = 0.98, verdict: str = "same", guard=None):
    return NS(char=char, cov=cov, verdict=verdict, guard=guard, candidates=[(char, cov)])


def test_qtw_104_106_8_dup_run_yi_qi_zhi_ti_demoted():
    """真实案例：104:106:8:19..22「宜其窒惕」与邻列 6–7 跨列正文重复 → 全部退审。"""
    col6 = ColumnAdmit(col=6, chars=[
        _rec(6, 20, "宜", channel="match_ref", prov="match", doubts=[], ev={}),
        _rec(6, 21, "其", channel="match_ref", prov="match", doubts=[], ev={}),
    ])
    col7 = ColumnAdmit(col=7, chars=[
        _rec(7, 1, "窒", channel="match_ref", prov="match", doubts=[], ev={}),
        _rec(7, 2, "惕", channel="match_ref", prov="match", doubts=[], ev={}),
    ])
    seal_recs = [
        _rec(8, 19, "宜"),
        _rec(8, 20, "其"),
        _rec(8, 21, "窒"),
        _rec(8, 22, "惕"),
    ]
    col8 = ColumnAdmit(col=8, chars=seal_recs)
    out = [col6, col7, col8]

    dups = seal_dup_run_ids(out)
    assert set(dups) == {r.id for r in seal_recs}
    for r in seal_recs:
        assert dups[r.id]["why"] == "dup_run"
        assert dups[r.id]["run_text"] == "宜其窒惕"
        assert dups[r.id]["matched_cols"] == [6, 7]

    # 即便同时给齐题列套语或高置信 lib+align，重复片段也绝不静默放行
    seal_recs[0].evidence["lane"] = {"title_formula": True}
    mmap = {r.id: _match(r.char, cov=0.99) for r in seal_recs}
    amap = {r.id: (r.char, "equal") for r in seal_recs}

    n = _seal_channel_guard_pass(_ctx(), 106, out, mmap=mmap, amap=amap)
    assert n == 4
    for r in seal_recs:
        assert not r.admit and r.channel is None and r.provenance == ""
        assert "seg_defect" in r.doubts and "seal_channel_guard" in r.doubts
        assert r.evidence["seal_channel_guard"]["why"] == "dup_run"
        assert r.evidence["demoted_from"]["by"] == "seal_channel_guard"
    assert all(r.admit for r in col6.chars + col7.chars)


def test_qtw_097_170_9_22_low_evidence_seal_demoted():
    """真实案例：097:170:9:22「一」无独立高置信非印章证据 → 退审。"""
    r = _rec(9, 22, "一", book="097", page=170)
    out = [ColumnAdmit(col=9, chars=[r])]
    n = _seal_channel_guard_pass(_ctx(), 170, out, mmap={}, amap={})
    assert n == 1
    assert not r.admit and r.channel is None
    assert "seg_defect" in r.doubts and "seal_channel_guard" in r.doubts
    assert r.evidence["seal_channel_guard"]["why"] == "low_evidence"


def test_seal_with_independent_high_conf_evidence_or_title_formula_kept():
    ok_lib = _rec(3, 1, "黃")
    ok_formula = _rec(3, 2, "欽", ev={"occluded": {"via": "coord"}, "lane": {"title_formula": True}})
    weak_cov = _rec(3, 3, "宇")
    guard_hit = _rec(3, 4, "宙")
    replace_only = _rec(3, 5, "洪")
    unsure_verdict = _rec(3, 6, "荒")
    out = [ColumnAdmit(col=3, chars=[ok_lib, ok_formula, weak_cov, guard_hit, replace_only, unsure_verdict])]
    mmap = {
        ok_lib.id: _match("黃", cov=0.96, verdict="same", guard=None),
        weak_cov.id: _match("宇", cov=0.94, verdict="same", guard=None),
        guard_hit.id: _match("宙", cov=0.99, verdict="same", guard="never_match"),
        replace_only.id: _match("洪", cov=0.99, verdict="same", guard=None),
        unsure_verdict.id: _match("荒", cov=0.99, verdict="unsure", guard=None),
    }
    amap = {
        ok_lib.id: ("黃", "equal"),
        weak_cov.id: ("宇", "equal"),
        guard_hit.id: ("宙", "equal"),
        replace_only.id: ("洪", "replace"),
        unsure_verdict.id: ("荒", "equal"),
    }
    n = _seal_channel_guard_pass(_ctx(), 106, out, mmap=mmap, amap=amap)
    assert n == 2
    assert ok_lib.admit and ok_formula.admit
    # 字形看得清（库首位＝整理本字、cov≥0.85）时整理本同字算依据，不要求库判 same
    assert weak_cov.admit and unsure_verdict.admit
    assert not guard_hit.admit and not replace_only.admit


def test_illegible_glyph_not_released_by_reference_alone():
    """看不清的格不能只凭整理本放行：库首位是别的字（097:170:9:22 整理本「一」、库首位「吐」）、
    cov 不到线、库判 diff、两路整理本打架，都仍退审；只有逐位参校本同字且看得清的放行。"""
    other_top = _rec(9, 22, "一", book="097", page=170)
    low_cov = _rec(9, 1, "冀", book="097", page=170)
    diff = _rec(9, 2, "裨", book="097", page=170)
    conflict = _rec(9, 3, "歲", book="097", page=170)
    coord_only = _rec(9, 4, "若", book="097", page=170)
    out = [ColumnAdmit(col=9, chars=[other_top, low_cov, diff, conflict, coord_only])]
    mmap = {
        other_top.id: _match("吐", cov=0.81, verdict="diff"),
        low_cov.id: _match("冀", cov=0.80, verdict="unsure"),
        diff.id: _match("裨", cov=0.90, verdict="diff"),
        conflict.id: _match("歲", cov=0.95, verdict="unsure"),
        coord_only.id: _match("若", cov=0.92, verdict="unsure"),
    }
    amap = {other_top.id: ("一", "equal"), conflict.id: ("嵗", "replace")}
    cmap = {other_top.id: "一", low_cov.id: "冀", diff.id: "裨", conflict.id: "歲", coord_only.id: "若"}
    n = _seal_channel_guard_pass(_ctx(), 170, out, mmap=mmap, amap=amap, cmap=cmap)
    assert n == 4
    assert coord_only.admit
    assert not any(r.admit for r in (other_top, low_cov, diff, conflict))


def test_blank_nonchar_and_user_pin_exempt_but_ai_pin_and_occluded_checked():
    blank = _rec(3, 1, None, channel="seal", ev={"occluded": {"via": "coord_blank", "ref_blank": True}})
    user_pin = _rec(3, 2, "宜", channel="human", prov="human", doubts=[], ev={"occluded": {"via": "coord"}, "pin_level": "human"})
    ai_pin = _rec(3, 3, "其", channel="human", prov="human", doubts=[], ev={"occluded": {"via": "coord"}, "pin_level": "ai"})
    occ_ctx = _rec(3, 4, "窒", channel="context", prov="context", doubts=[], ev={"occluded": {"via": "coord"}})
    out = [ColumnAdmit(col=3, chars=[blank, user_pin, ai_pin, occ_ctx])]
    n = _seal_channel_guard_pass(_ctx(), 106, out, mmap={}, amap={})
    assert n == 2
    assert blank.admit and user_pin.admit
    assert not ai_pin.admit and not occ_ctx.admit


def test_wired_in_admit_gate_holds_downgrade_block():
    col6 = ColumnAdmit(col=6, chars=[_rec(6, 1, "宜", channel="match_ref", prov="match", doubts=[], ev={}),
                                     _rec(6, 2, "其", channel="match_ref", prov="match", doubts=[], ev={})])
    col7 = ColumnAdmit(col=7, chars=[_rec(7, 1, "宜"), _rec(7, 2, "其")])
    out = [col6, col7]
    p = SeedAdmitParams(iron_near_pair_gate=False, near_pair_noref_hold=False,
                        seg_box_check=False, flat_bar_veto=False, near_agree_veto=False)
    cstate = NS(uneven_spans=lambda: {}, seg_box={})
    n_auto, n_review = holds_downgrade_block(
        _ctx(), 106, p, out=out, mmap={}, mmap_raw={}, amap={}, dmap={}, cstate=cstate,
        coord_cache={"coord": {}}, n_auto=4, n_review=0, _coord_refs=lambda c, pg, cache: cache["coord"],
    )
    assert (n_auto, n_review) == (2, 2)
    assert all(not r.admit and "seal_channel_guard" in r.doubts for r in col7.chars)
