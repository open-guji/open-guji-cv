from open_guji_cv.steps.glyph_signals import origin_of, pair_class


def test_origin_never_defaults_to_human():
    assert origin_of("human", {"level": "human"}) == "human"
    assert origin_of("human", '{"level": "ai"}') == "ai"
    assert origin_of("human", {}) == "unknown"
    assert origin_of("human", None) == "unknown"
    assert origin_of("auto", {}) == "auto"
    assert origin_of("auto", {"level": "machine"}) == "ai"


def test_pair_class_shape():
    r = pair_class("甲", "甲")
    assert r == {"registry": "none", "pairkind": None}
    r = pair_class("干", "千")
    assert set(r) == {"registry", "pairkind"} and r["registry"] in ("variant", "near", "wenyi", "none")
