"""未知 guard 值一律失败就关（CV4 12-01）：CV3 为 3a 库外拒识新增 guard（如 open_set）时，第四步各通道不放行、不抛错。
已知值（never_match／conflict／timeout）行为不变。"""
import pytest

from open_guji_cv.steps import seed_admit_common as C
from open_guji_cv.steps.char_decide_reasons import Cell, RULES
from open_guji_cv.steps.glyph_near import GUARD_KINDS, _guard_how
from open_guji_cv.steps.seed_admit import follow_ref_decide, rare_ref_decide, rare_sparse_decide, seen_pair_decide

FAKE = ["zzz_unknown_guard"]   # open_set 12-01 起是已知 guard（见 test_open_set_guard.py），不再算未知


class _Rec:
    def __init__(self, guard, verdict="unsure"):
        self.guard, self.verdict = guard, verdict


def test_unknown_guard_helper():
    assert not C.unknown_guard(None) and not C.unknown_guard("")
    for g in C.KNOWN_GUARDS:
        assert not C.unknown_guard(g)
    for g in FAKE:
        assert C.unknown_guard(g)


@pytest.mark.parametrize("g", FAKE)
def test_hard_blocked(g):
    assert C._hard_blocked([], g) and C._hard_blocked([], g, allow_near_form=True)
    assert not C._hard_blocked([], None)
    for k in C.KNOWN_GUARDS:
        assert C._hard_blocked([], k)


@pytest.mark.parametrize("g", FAKE)
def test_rare_ref_lanes_not_admit(g):
    ok = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top="日", ref="曰", op="replace",
              rare_top="曰", are_variants=lambda a, b: False)
    assert rare_ref_decide(**ok) == "曰"          # 对照：无 guard 能放
    assert rare_ref_decide(**{**ok, "guard": g}) is None
    sp = dict(ref="曰", cands=[("曰", 0.9, "x"), ("日", 0.5, "x")], n_lib=1, doubts=[], guard=None, verdict="unsure",
              lib_char=None, lib_top="日", max_n=3, lead_min=0.0, variant=False, are_variants=lambda a, b: False)
    assert rare_sparse_decide(**{**sp, "guard": g}) is None


@pytest.mark.parametrize("g", FAKE)
def test_follow_ref_lanes_not_admit(g):
    kw = dict(admit=False, channel=None, char="盖", doubts=[], ref="盖", cands=[("蓋", 0.97), ("善", 0.5)],
              verdict=None, guard=None, ctx_char=None, rules={"盖": "蓋"}, cov_min=0.92, gap_min=0.005)
    assert follow_ref_decide(**kw) == "admit"
    assert follow_ref_decide(**{**kw, "guard": g}) is None
    sk = dict(admit=False, channel=None, char="大", doubts=[], ref="天", cands=[("大", 0.95), ("天", 0.92)],
              verdict="unsure", guard=None, rules={"天": frozenset({"大"})}, cov_min=0.92, gap_min=0.005)
    assert seen_pair_decide(**sk) == "admit"
    assert seen_pair_decide(**{**sk, "guard": g}) is None
    assert seen_pair_decide(**{**sk, "guard": g, "allow_conflict": True}) is None


@pytest.mark.parametrize("g", FAKE)
def test_reason_fallback(g):
    c = Cell(id="1:1:1:1", ref="曰", char="日", cands=[("日", 0.9)], evidence={"guard": g})
    assert RULES["near_form_guard"](c, None)       # 未知值落形近护栏兜底，不留空
    assert not RULES["near_form_guard"](Cell(id="x", evidence={"guard": "timeout"}), None)
    for k in ("conflict", "never_match"):
        assert RULES["near_form_guard"](Cell(id="x", evidence={"guard": k}), None)


@pytest.mark.parametrize("g", FAKE)
def test_glyph_near_guard_trigger(g):
    assert _guard_how([], None, {}, _Rec(g)) == "guard"
    for k in GUARD_KINDS:
        assert _guard_how([], None, {}, _Rec(k)) == "guard"
    assert _guard_how([], None, {}, _Rec("timeout")) is None
    assert _guard_how([], None, {}, _Rec(None)) is None
