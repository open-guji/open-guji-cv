# -*- coding: utf-8 -*-
from types import SimpleNamespace

from open_guji_cv.core.ruling_class import is_ai_pin, is_user_pin, ruling_class_of_event, ruling_class_of_rec
from open_guji_cv.eval.decide_bench.ab_guard import comparable, env_record, forbidden_allow_envs
from open_guji_cv.steps.admit_risks import ai_pin_pair_check_hit, ai_pin_second_evidence_missing


def test_ruling_class_of_rec_separates_user_from_ai_and_unknown():
    assert ruling_class_of_rec({"channel": "human", "provenance": "human", "evidence": {"pin_level": "human"}}) == "user"
    assert is_user_pin({"channel": "human", "evidence": {"pin_level": "human"}})
    # 伪装成 human 通道的 AI 钉 / 未知级别老库 human → 绝不冒充 user
    ai_pin = {"channel": "human", "provenance": "human", "evidence": {"pin_level": "ai"}}
    assert ruling_class_of_rec(ai_pin) == "ai" and is_ai_pin(ai_pin) and not is_user_pin(ai_pin)
    unk = {"channel": "human", "provenance": "human", "evidence": {}}
    assert ruling_class_of_rec(unk) == "machine" and not is_user_pin(unk)
    # 其他类别
    assert ruling_class_of_rec({"channel": "human", "evidence": {"pin_level": "member"}}) == "member"
    assert ruling_class_of_rec({"channel": "seed", "provenance": "seed", "evidence": {}}) == "seed"
    assert ruling_class_of_rec({"channel": "match_ref", "provenance": "match", "evidence": {}}) == "machine"


def test_ruling_class_of_event():
    assert ruling_class_of_event(SimpleNamespace(actor="user", payload={"level": "human"})) == "user"
    assert ruling_class_of_event(SimpleNamespace(actor="user", payload={"by": "anon:abc"})) == "member"
    assert ruling_class_of_event(SimpleNamespace(actor="model", payload={"level": "human"})) == "ai"
    assert ruling_class_of_event(SimpleNamespace(actor="user", payload={"level": "ai"})) == "ai"
    assert ruling_class_of_event(SimpleNamespace(actor="system", payload={"source": "seed"})) == "seed"
    assert ruling_class_of_event({"actor": "unknown", "payload": {}}) == "machine"


def test_ai_pin_pair_check_and_second_evidence():
    ai = {"char": "子", "channel": "human", "evidence": {"pin_level": "ai"}}
    user = {"char": "子", "channel": "human", "evidence": {"pin_level": "human"}}
    # C4 入口检查：钉字不在 near_shape.pair 里
    assert ai_pin_pair_check_hit(ai, {"near_shape": {"pair": ["大", "太"]}}) == {"char": "子", "pair": "大太"}
    assert ai_pin_pair_check_hit(ai, {"near_shape": {"pair": ["予", "子"]}}) is None
    assert ai_pin_pair_check_hit(user, {"near_shape": {"pair": ["大", "太"]}}) is None
    # 无第二证据
    assert ai_pin_second_evidence_missing(ai, lib_top="予", ref_char="予", coord_char="予") is not None
    assert ai_pin_second_evidence_missing(ai, lib_top="子", ref_char="予") is None
    assert ai_pin_second_evidence_missing(ai, lib_top="予", ref_char="予", same_group=lambda a, b: {a, b} == {"予", "子"}) is None
    assert ai_pin_second_evidence_missing(user, lib_top="予", ref_char="予") is None


def test_ab_guard_forbidden_envs_and_ran_at(tmp_path, monkeypatch):
    import json
    assert forbidden_allow_envs({}) == []
    assert forbidden_allow_envs({"GUJI_ALLOW_MISSING_GLYPH_DB": "1"}) == ["GUJI_ALLOW_MISSING_GLYPH_DB=1"]
    assert forbidden_allow_envs({"GUJI_CORPUS_DRIFT": "warn"}) == ["GUJI_CORPUS_DRIFT=warn"]
    assert forbidden_allow_envs({"GUJI_CORPUS_DRIFT": "error"}) == []
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    monkeypatch.delenv("GUJI_CORPUS_DRIFT", raising=False)
    b = tmp_path / "01"
    (b / "char_decide").mkdir(parents=True)
    (b / "_deps.json").write_text(json.dumps({
        "corpus_ver": 51,
        "glyph_db": {"path": "/x/glyph-g28.db", "exemplars": 100, "fingerprint": "abc123"},
    }), encoding="utf-8")
    (b / "char_decide" / "_manifest.jsonl").write_text(json.dumps({
        "status": "ok", "self_hash": "h1", "cv_commit": "3275e81", "cv_version": "0.12.39", "param_parts": {},
    }) + "\n", encoding="utf-8")
    monkeypatch.setenv("GUJI_ALLOW_MISSING_GLYPH_DB", "1")
    e = env_record(tmp_path, "01")
    assert e["corpus_ver"] == 51 and e["ran_at"].endswith("Z")
    ok, miss = comparable(e)
    assert not ok and any(m.startswith("forbidden_allow_envs:") for m in miss)
    monkeypatch.delenv("GUJI_ALLOW_MISSING_GLYPH_DB", raising=False)
    e2 = env_record(tmp_path, "01")
    ok2, miss2 = comparable(e2)
    assert ok2, miss2
    assert miss2 == []
