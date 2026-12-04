"""guard=open_set（3a 库外字拒识降档）在第四步的语义（CV4 12-01，CV0 定稿）。
硬条件：依赖 3a 字的通道（match_solo、iron、via=agree、group_flow 等）一律关；参校类通道（match_ref、coord_fallback、
rare_ref、follow_ref）照常，但放行字必须 ≠ open_set.claim；邻格上下文有整理本字用整理本字，没有当未知。"""
from types import SimpleNamespace as NS

import pytest

from open_guji_cv.steps import seed_admit_common as C
from open_guji_cv.steps.char_decide_reasons import Cell, RULES
from open_guji_cv.steps.decide import (OPEN_SET_GUARD, OPEN_SET_REF_CHANNELS, open_set_claims, open_set_pass,
                                       open_set_unsure)
from open_guji_cv.steps.glyph_near import GUARD_KINDS
from open_guji_cv.steps.seed_admit import rare_ref_decide


class _R:
    def __init__(self, id, guard=None, verdict="unsure", char=None, claim=None):
        self.id, self.guard, self.verdict, self.char = id, guard, verdict, char
        self.matched_id, self.via = None, None
        self.open_set = {"claim": claim} if claim else None

    def model_copy(self, update):
        n = _R(self.id, self.guard, self.verdict, self.char)
        n.__dict__.update(self.__dict__)
        n.__dict__.update(update)
        return n


def _match(*recs):
    cc = NS(ok=True, chars=list(recs), model_copy=lambda update: NS(ok=True, **{**{"chars": list(recs)}, **update}))
    return NS(columns=[cc], alt_columns=None,
              model_copy=lambda update: NS(**{"columns": [cc], "alt_columns": None, **update}))


def test_open_set_is_known_guard_but_hard_blocked():
    assert "open_set" in C.KNOWN_GUARDS and not C.unknown_guard("open_set")
    assert C._hard_blocked([], "open_set") and C._hard_blocked([], "open_set", allow_near_form=True)
    assert "open_set" in GUARD_KINDS
    ok = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top="日", ref="曰", op="replace",
              rare_top="曰", are_variants=lambda a, b: False)
    assert rare_ref_decide(**ok) == "曰"
    assert rare_ref_decide(**{**ok, "guard": "open_set"}) is None      # 没摘 guard 的路径照旧不放


def test_near_form_reason_for_open_set():
    from open_guji_cv.steps.char_decide_reasons import _near_form
    c = NS(evidence={"guard": "open_set"}, has_ref=False)
    assert _near_form(c, None)


def test_claims_and_unsure():
    a = _R("1", guard="open_set", claim="凡")
    b = _R("2", verdict="same", char="之")
    m = _match(a, b)
    assert open_set_claims(m) == {"1": "凡"}
    m2 = open_set_unsure(m)
    ra, rb = m2.columns[0].chars
    assert ra.guard is None and ra.verdict == "unsure" and ra.char is None
    assert rb is b                                         # 其余格原样
    assert open_set_unsure(_match(b)).columns[0].chars[0] is b


def _rec(id, admit=True, channel="match_ref", char="几"):
    return NS(id=id, admit=admit, channel=channel, char=char, provenance="x", doubts=[], evidence={})


@pytest.mark.parametrize("ch", sorted(OPEN_SET_REF_CHANNELS))
def test_pass_keeps_ref_channels_when_char_differs_from_claim(ch):
    r = _rec("1", channel=ch, char="几")
    assert open_set_pass([r], {"1": "凡"}) == 0
    assert r.admit and r.evidence["guard"] == OPEN_SET_GUARD and r.evidence["open_set"]["claim"] == "凡"


@pytest.mark.parametrize("ch", ["match_solo", "iron", "group_flow", "context", "match_replace", "seal"])
def test_pass_demotes_non_ref_channels(ch):
    r = _rec("1", channel=ch, char="總")
    assert open_set_pass([r], {"1": "總"}) == 1
    assert not r.admit and r.channel is None and "护栏:open_set" in r.doubts
    assert r.evidence["demoted_from"] == {"channel": ch, "by": "open_set"}


def test_pass_demotes_ref_channel_when_char_equals_claim_or_empty():
    r1, r2 = _rec("1", char="碩"), _rec("2", char=None)
    assert open_set_pass([r1, r2], {"1": "碩", "2": "碩"}) == 2
    assert not r1.admit and not r2.admit


def test_pass_leaves_human_and_other_cells():
    h, o = _rec("1", channel="human", char="總"), _rec("9", channel="iron", char="x")
    assert open_set_pass([h, o], {"1": "總"}) == 0
    assert h.admit and o.admit and "guard" not in o.evidence


def test_pass_folds_variants_before_comparing_claim():
    """参校字与 claim 只差码位异体时不放行（CV3 全唐文 004：㫖／旨、𦫵／升）。"""
    r = _rec("1", channel="match_ref", char="旨")
    assert open_set_pass([r], {"1": "㫖"}, same=lambda a, b: a == b or {a, b} == {"旨", "㫖"}) == 1
    assert not r.admit
    r2 = _rec("2", channel="match_ref", char="几")          # 折叠后仍不同：放行
    assert open_set_pass([r2], {"2": "凡"}, same=lambda a, b: a == b or {a, b} == {"旨", "㫖"}) == 0 and r2.admit


def test_default_same_uses_variant_table():
    from open_guji_cv.steps.decide import _same_char
    from open_guji_cv.variants import are_variants
    assert _same_char("甲", "甲") and not _same_char("几", "凡")
    for a, b in [("旨", "㫖"), ("升", "𦫵")]:
        assert _same_char(a, b) == (a == b or are_variants(a, b))


def test_real_variant_table_pass():
    """真异体表（variants.json 直接边，不做族闭包）：㫖↔旨 不放；殿本 01 的凡↔几 非异体，参校通道照放。"""
    a = _rec("1", channel="match_ref", char="旨")
    assert open_set_pass([a], {"1": "㫖"}) == 1 and not a.admit
    b = _rec("2", channel="coord_fallback", char="几")
    assert open_set_pass([b], {"2": "凡"}) == 0 and b.admit


def test_variant_table_unreadable_is_fail_closed(monkeypatch):
    import open_guji_cv.variants as V
    monkeypatch.setattr(V, "are_variants", lambda a, b: (_ for _ in ()).throw(OSError("no table")))
    r = _rec("1", channel="match_ref", char="几")
    assert open_set_pass([r], {"1": "凡"}) == 1 and not r.admit


def test_context_decide_open_set_ref_param():
    from open_guji_cv.steps.context_decide import ContextDecideParams
    p = ContextDecideParams()
    assert not p.open_set_ref and "open_set_ref" not in p.model_dump()
    q = ContextDecideParams(open_set_ref=True)
    assert q.open_set_ref_on and q.model_dump()["open_set_ref"] is True
