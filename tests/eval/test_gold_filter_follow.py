"""「跟随」标（CV0 2026-12-25）：events 的 payload.follow、text_decision 的 extra.follow、刻例证据 follow 都不当金标／考题。"""
from open_guji_cv.eval.gold_filter import evidence_follow, evidence_not_gold, event_follow, event_not_gold
from open_guji_cv.eval.human_truth import is_human_truth


def test_follow_marks():
    assert event_follow({"payload": {"follow": True}})
    assert event_follow({"payload": {"follow": "true"}})
    assert event_follow({"extra": {"follow": True}})
    assert event_follow({"extra": {"_ev": {"p": {"follow": True}}}})
    assert not event_follow({"payload": {"follow": False}, "extra": {}})
    assert event_not_gold({"payload": {"follow": True}})
    assert evidence_follow('{"follow": true}') and evidence_not_gold({"follow": True})
    assert not evidence_follow({"level": "human"}) and not evidence_follow("坏")
    assert not is_human_truth({"kind": "confirm", "payload": {"follow": True, "level": "human"}, "batch": "b", "actor": "user"})
    assert is_human_truth({"kind": "confirm", "payload": {"level": "human"}, "batch": "b", "actor": "user"})


def test_via_marks():
    for v in ("cluster_follow", "cluster_unknown"):
        assert event_follow({"payload": {"via": v}}) and event_not_gold({"payload": {"via": v}})
        assert evidence_follow({"via": v}) and event_follow({"extra": {"via": v}})
    for v in ("cluster_shown", "gold", None):
        assert not event_follow({"payload": {"via": v}}) and not evidence_follow({"via": v})
    assert not event_follow({"payload": {}})          # 没有 via 不等于跟随格


def test_follow_list_cells_for_old_events():
    cells = frozenset({("4", 12)})
    ev = {"kind": "confirm", "payload": {"level": "human"}, "batch": "b", "actor": "user",
          "target": {"book": "04", "anchor": {"u": 12}}}
    assert event_not_gold(ev, cells) and not is_human_truth(ev, cells)
    assert not event_not_gold(ev) and is_human_truth(ev)                # 不给名单＝老行为
    ev2 = dict(ev, target={"book": "05", "anchor": {"u": 12}})          # 同 u 不同册不命中
    assert not event_not_gold(ev2, cells) and is_human_truth(ev2, cells)
    ev3 = dict(ev, target={"book": "04"})                               # 没 u：不命中，也不当跟随格
    assert not event_not_gold(ev3, cells)
