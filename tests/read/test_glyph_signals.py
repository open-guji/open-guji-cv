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
    assert origin_of("auto", {"event": "ev-1"}, frozenset({"ev-1"})) == "voided"  # 只看事件作废，不看 provenance
    assert origin_of("auto", {"event": "ev-2"}, frozenset({"ev-1"})) == "auto"
    assert origin_of("human", ev) == "ai"                                          # 不给 revoked＝原行为


def test_voided_after_library_revoke_row():
    rev = frozenset({"ev-1"})
    # 撤库后 provenance 改成 human_revoked_<日期>，来源事件号保留
    assert origin_of("human_revoked_2026-12-22", {"event": "ev-1", "level": "ai"}, rev) == "voided"
    assert origin_of("human_revoked_2026-12-22", {"event": "ev-1"}) == "voided"          # 本机没拿到作废集也认撤库来路
    assert origin_of("human_revoked_2026-12-22", None) == "voided"
    # provenance 仍是 human、事件已作废
    assert origin_of("human", {"event": "ev-1", "level": "human"}, rev) == "voided"
    # 事件没作废的正常人裁刻例仍是 human
    assert origin_of("human", {"event": "ev-9", "level": "human"}, rev) == "human"
    assert origin_of("human", {"level": "human"}, rev) == "human"


def test_origin_of_auto_ref_only():
    """ref_only 的机器入库刻例：账里单列 auto_ref_only（CV3 2026-12-23）；没标记的仍是 auto，人裁不受影响。"""
    assert origin_of("auto", {"ref_only": True, "channel": "match_ref"}) == "auto_ref_only"
    assert origin_of("auto", '{"ref_only": true}') == "auto_ref_only"
    assert origin_of("auto", {"channel": "match_ref"}) == "auto"
    assert origin_of("human", {"level": "human", "ref_only": True}) == "human"
