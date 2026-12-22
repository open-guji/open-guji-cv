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


def test_voided_human_shape_is_not_human_nor_ai():
    ev = {"event": "ev-1", "level": "ai"}
    assert origin_of("human", ev, frozenset({"ev-1"})) == "voided"           # 作废优先，不混进 ai
    assert origin_of("human", {"event": "ev-1", "level": "human"}, frozenset({"ev-1"})) == "voided"
    assert origin_of("human", {"event": "ev-1"}, frozenset({"ev-1"})) == "voided"
    assert origin_of("human", {"event": "ev-2", "level": "human"}, frozenset({"ev-1"})) == "human"
    assert origin_of("human", '{"event": "ev-1"}', frozenset({"ev-1"})) == "voided"
    assert origin_of("auto", {"event": "ev-1"}, frozenset({"ev-1"})) == "auto"    # 机器入库不看事件作废
    assert origin_of("human", ev) == "ai"                                          # 不给 revoked＝原行为
