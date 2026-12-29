# -*- coding: utf-8 -*-
"""无整理本字的一二三闸（CV4 2026-12-25，CV0 定）：放行字是 一二三 而 align_ref 这一位没有整理本字的已放行格退待审（seg_defect／no_ref_bar）；
lone_yi 通道、用户裁定的人裁钉（pin_level == human）不动；有整理本字（chars 或 coord）的不判；其余放行字不判。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _noref_bar_pass


def _ctx(chars=None, coord=None, alt_coord=None, fail=False):
    ar = {"chars": [{"id": i, "align_char": c} for i, c in (chars or {}).items()],
          "coord": [{"id": i, "ref_char": c} for i, c in (coord or {}).items()],
          "alt_draft": {"coord": [{"id": i, "ref_char": c} for i, c in (alt_coord or {}).items()]}}

    def product(kind, page):
        if fail:
            raise KeyError(kind)
        return ar
    return NS(product=product, log=lambda m: None)


def _rec(i, ch, channel="match_solo", prov="match", ev=None, admit=True):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence=dict(ev or {}), doubts=[])


def _run(recs, **kw):
    return _noref_bar_pass(_ctx(**kw), 1, [NS(chars=recs)])


def test_noref_yi_er_san_go_to_review():
    recs = [_rec("1:1:1:1", "一"), _rec("1:1:1:2", "二", channel="group_flow"), _rec("1:1:1:3", "三", channel="context")]
    n = _run(recs)
    assert n == 3
    for r in recs:
        assert not r.admit and r.channel is None and r.provenance == ""
        assert r.doubts == ["seg_defect", "no_ref_bar"] and r.evidence["seg_kind"] == "bar_unbacked"
    assert recs[1].evidence["demoted_from"] == {"channel": "group_flow", "by": "noref_bar"}


def test_ref_backed_not_touched():
    recs = [_rec("1:1:1:1", "一"), _rec("1:1:1:2", "二"), _rec("1:1:1:3", "三"), _rec("1:1:1:4", "一")]
    n = _run(recs, chars={"1:1:1:1": "一"}, coord={"1:1:1:2": "二"}, alt_coord={"1:1:1:3": "三"})
    assert n == 1 and all(r.admit for r in recs[:3]) and not recs[3].admit


def test_ref_other_char_is_not_backing():
    recs = [_rec("1:1:1:1", "一"), _rec("1:1:1:2", "三")]
    assert _run(recs, chars={"1:1:1:1": "二"}, coord={"1:1:1:2": "三"}) == 1 and not recs[0].admit and recs[1].admit


def test_other_chars_and_unadmitted_not_touched():
    recs = [_rec("1:1:1:0", None), _rec("1:1:1:1", "十"), _rec("1:1:1:2", "天"), _rec("1:1:1:3", "一", admit=False, channel=None)]
    assert _run(recs) == 0 and recs[0].admit and recs[1].admit


def test_lone_yi_and_human_exempt():
    a = _rec("1:1:1:1", "一", channel="lone_yi", prov="lone_yi")
    b = _rec("1:1:1:2", "一", channel="human", prov="human", ev={"pin_level": "human"})
    c = _rec("1:1:1:3", "一", channel="human", prov="human", ev={"pin_level": "ai"})      # AI 钉不豁免
    assert _run([a, b, c]) == 1 and a.admit and b.admit and not c.admit


def test_missing_align_ref_counts_as_no_ref():
    recs = [_rec("1:1:1:1", "一")]
    assert _run(recs, fail=True) == 1 and not recs[0].admit


def test_u8_ordinal_context_exempt_unless_bad_geom():
    """U8：序数上下文（其三／卷一／第二）在几何正常时豁免 noref_bar；极薄残条仍拦。"""
    qi = _rec("1:1:1:1", "其"); san = _rec("1:1:1:2", "三")
    juan = _rec("1:1:1:4", "卷"); yi = _rec("1:1:1:5", "一")
    assert _run([qi, san, juan, yi]) == 0 and san.admit and yi.admit

    # 前一格未放行 → 不豁免
    qi_pend = _rec("1:1:1:1", "其", admit=False, channel=None)
    san2 = _rec("1:1:1:2", "三")
    assert _run([qi_pend, san2]) == 1 and not san2.admit

    # 有 char_index 但几何极扁（h=5, mh=100, ar=12）→ 仍拦
    def prod(kind, page):
        if kind == "align_ref":
            return {"chars": [], "coord": [], "alt_draft": {"coord": []}}
        return {"columns": [{"col": 1, "chars": [
            {"id": "1:1:1:1", "cell_type": "char", "width": 100.0, "height": 100.0},
            {"id": "1:1:1:2", "cell_type": "char", "width": 60.0, "height": 5.0},
            {"id": "1:1:1:3", "cell_type": "char", "width": 100.0, "height": 100.0},
        ]}]}

    ctx = NS(product=prod, log=lambda m: None)
    qi_g = _rec("1:1:1:1", "其"); san_thin = _rec("1:1:1:2", "三")
    assert _noref_bar_pass(ctx, 1, [NS(chars=[qi_g, san_thin])]) == 1 and not san_thin.admit

