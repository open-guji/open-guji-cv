from types import SimpleNamespace as NS

from open_guji_cv.feedback.lookup import PinTexts
from open_guji_cv.steps.seed_admit_cell import ai_pin_hold


def _texts(ch, payload, batch="MJ-ai"):
    t = PinTexts({"1:1:1": ch})
    t.ai_pins = {"1:1:1": (ch, payload, batch)}
    return t


def _p(**kw):
    return NS(**{"ai_pin_variant_hold": True, "ai_pin_require_basis": False, "ai_pin_exempt_batches": "", **kw})


def test_variant_pin_held_and_exempt():
    t = _texts("宜", {})
    assert ai_pin_hold(_p(), t, "1:1:1", "宜")["doubt"] == "variant_tie"
    assert ai_pin_hold(_p(ai_pin_exempt_batches="MJ-ai"), t, "1:1:1", "宜") is None
    assert ai_pin_hold(_p(ai_pin_variant_hold=False), t, "1:1:1", "宜") is None
    assert ai_pin_hold(_p(), t, "1:1:2", "宜") is None


def test_canon_same_partner_ignored():
    t = _texts("别", {})
    assert ai_pin_hold(_p(), t, "1:1:1", "别", canon=lambda c: "别" if c == "別" else c) is None


def test_basis_switch():
    t = _texts("之", {})
    assert ai_pin_hold(_p(), t, "1:1:1", "之") is None
    assert ai_pin_hold(_p(ai_pin_require_basis=True), t, "1:1:1", "之")["doubt"] == "ai_no_basis"
    for pl in ({"basis": "wenyi/llm_majority"}, {"basis": "glyph_wenyi"}, {"ref": "之"}, {"machine": "之"}):
        assert ai_pin_hold(_p(ai_pin_require_basis=True), _texts("之", pl), "1:1:1", "之") is None


def test_non_variant_pairs_not_blocked(monkeypatch):
    from open_guji_cv.steps import seed_admit_cell as c
    assert frozenset("解懈") in c.non_variant_pairs()
    monkeypatch.setattr(c, "non_variant_pairs", lambda: frozenset({frozenset("解觧")}))
    assert ai_pin_hold(_p(), _texts("解", {}), "1:1:1", "解") is None


def test_tongjia_needs_machine_top():
    t = _texts("懈", {})
    assert ai_pin_hold(_p(), t, "1:1:1", "懈", lib_top="解")["rival"] == ["解"]
    assert ai_pin_hold(_p(), t, "1:1:1", "懈", lib_top="懈") is None
