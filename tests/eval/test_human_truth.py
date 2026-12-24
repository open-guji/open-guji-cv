"""eval.human_truth.is_human_truth：按 level 认人裁，AI 写成 actor=user 的不算（CV0 12-22，同 manager levels.is_human_truth）。"""
from open_guji_cv.eval.human_truth import is_human_truth


def _ev(actor="user", kind="confirm", batch="b", **p):
    return {"actor": actor, "kind": kind, "batch": batch, "payload": {"v": "confirm", "shape": "字", **p}}


def test_level_wins_over_actor():
    assert is_human_truth(_ev(level="human"))
    assert not is_human_truth(_ev(level="ai"))                 # 字貫 zg-ai-* 那类：actor=user 却 level=ai
    assert not is_human_truth(_ev(actor="model", level="ai"))
    assert not is_human_truth(_ev(level="machine"))


def test_legacy_without_level():
    assert is_human_truth(_ev())                               # 11-27 前没写 level 的真人裁照算
    assert not is_human_truth(_ev(actor="model"))
    assert not is_human_truth(_ev(source="vision"))            # 看图结论不算
    assert not is_human_truth(_ev(kind="needs_review"))


def test_event_object():
    from types import SimpleNamespace
    e = SimpleNamespace(actor="user", kind="confirm", batch="b", payload={"level": "ai", "v": "confirm"})
    assert not is_human_truth(e)


def test_scripts_use_it():
    from scripts.survey_review_queue import truth_from_records
    recs = [{**_ev(level="ai"), "target": {"key": "vol01:1:1:1"}},
            {**_ev(level="human"), "target": {"key": "vol01:1:1:2"}}]
    assert set(truth_from_records(recs)) == {"vol01:1:1:2"}
