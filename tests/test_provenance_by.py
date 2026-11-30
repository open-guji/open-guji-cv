# -*- coding: utf-8 -*-
"""来源三字段口径（2026-11-30，用户定）：level 以 by 的身份为准；批次覆盖表；provenance() 校验；GUJI_PROVENANCE_STRICT 严格开关。"""
from __future__ import annotations

import pytest

from open_guji_cv.feedback.events import (
    Event, EventLog, EventTarget as Target, event_level, is_ai_by, provenance, LEVEL_BATCH_OVERRIDES,
)


def _ev(batch="b", seq=1, payload=None, actor="user", kind="confirm", unit="cell"):
    return Event(id=f"{batch}-{seq}", batch=batch, seq=seq, ts="2026-11-30T00:00:00Z", kind=kind, actor=actor,
                 target=Target(step="seed_admit", unit=unit, key=f"tbook:1:1:{seq}"),
                 payload=payload if payload is not None else {"v": "confirm", "shape": "字"})


@pytest.mark.parametrize("by", ["claude-sj-fix", "Claude", "anon:SJ-lac-1129-AI", "SJ-settle-1127-AI", "x-ai", "X-AI", "model", " Model "])
def test_is_ai_by_true(by):
    assert is_ai_by(by)


@pytest.mark.parametrize("by", [None, "", "  ", "somebody@x.com", "member:alice", "sheldon", "anon:alice", "ai-person", "models", "console"])
def test_is_ai_by_false(by):
    assert not is_ai_by(by)


def test_overrides_table_frozen_four_families():
    assert LEVEL_BATCH_OVERRIDES == ("SJ-settle-1127-", "SJ-circle-1127-", "SJ-lac-1129-", "SJ-pua-1129-")


@pytest.mark.parametrize("batch", ["SJ-settle-1127-03", "SJ-settle-1127-03~u", "SJ-settle-1127-ai2", "SJ-circle-1127-01",
                                   "SJ-lac-1129-02~r", "SJ-pua-1129-AI"])
def test_override_batches_are_ai(batch):
    assert event_level(_ev(batch, payload={"v": "confirm", "level": "human", "by": "x@y.com", "channel": "console"})) == "ai"
    assert event_level(_ev(batch)) == "ai"


@pytest.mark.parametrize("batch", ["SJ-settle-1128-01", "SJ-settle-1127", "xSJ-lac-1129-01", "SJ-lac-1130-01"])
def test_non_prefix_batches_use_old_logic(batch):
    assert event_level(_ev(batch)) == "human"
    assert event_level(_ev(batch, actor="model")) == "ai"
    assert event_level(_ev(batch, payload={"v": "confirm", "level": "human"})) == "human"


def test_model_source_still_beats_override():
    assert event_level(_ev("SJ-settle-1127-01", payload={"v": "confirm", "source": "vision"})) is None
    assert event_level(_ev("SJ-lac-1129-01", kind="vision_check")) is None


def test_provenance_human_requires_human_by():
    with pytest.raises(ValueError, match="AI 名"):
        provenance("human", "claude-x", "script")
    with pytest.raises(ValueError):
        provenance("human", "SJ-lac-1129-AI", "console")
    assert provenance("human", "somebody@x.com", "console") == {"level": "human", "by": "somebody@x.com", "channel": "console"}
    assert provenance("ai", "SJ-lac-1129-AI", "llm")["level"] == "ai"
    assert provenance("machine", "claude-rule", "script")["level"] == "machine"


@pytest.fixture
def log(tmp_path):
    return EventLog(tmp_path)


def _bare(batch="b", seq=1, v="confirm"):
    return _ev(batch, seq, {"v": v, "shape": "字"})


def test_strict_off_by_default(log, monkeypatch):
    monkeypatch.delenv("GUJI_PROVENANCE_STRICT", raising=False)
    assert log.append([_bare()]) == 1
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "0")
    assert log.append([_bare(seq=2)]) == 1


@pytest.mark.parametrize("val", ["1", "true", "YES", "on"])
def test_strict_on_rejects_missing(log, monkeypatch, val):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", val)
    with pytest.raises(ValueError, match="b-1"):
        log.append([_bare()])
    assert log.read("b", raw=True) == []


@pytest.mark.parametrize("v", ["seg_defect", "not_a_char", "damaged", "figure"])
def test_strict_covers_verbs(log, monkeypatch, v):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "1")
    with pytest.raises(ValueError):
        log.append([_bare(v=v)])


def test_strict_accepts_complete_and_ignores_other(log, monkeypatch):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "1")
    ok = _ev("b", 1, {"v": "confirm", "shape": "字", **provenance("human", "a@b.com", "console")})
    ai = _ev("b", 2, {"v": "confirm", "shape": "字", **provenance("ai", "claude-x", "llm")})
    other_v = _ev("b", 3, {"v": "skip"})
    page = _ev("b", 4, unit="page")
    assert log.append([ok, ai, other_v, page]) == 4


def test_strict_rejects_human_with_ai_by_and_bad_values(log, monkeypatch):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "1")
    bad = _ev("b", 1, {"v": "confirm", "shape": "字", "level": "human", "by": "claude-x", "channel": "script"})
    with pytest.raises(ValueError, match="AI 名"):
        log.append([bad])
    badval = _ev("b", 2, {"v": "confirm", "shape": "字", "level": "bogus", "by": "a", "channel": "console"})
    with pytest.raises(ValueError, match="level"):
        log.append([badval])


@pytest.mark.parametrize("batch", ["X-1~u", "X-1~r"])
def test_strict_exempts_u_and_r(log, monkeypatch, batch):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "1")
    assert log.append([_bare(batch)]) == 1


def test_strict_not_exempt_for_other_suffix(log, monkeypatch):
    monkeypatch.setenv("GUJI_PROVENANCE_STRICT", "1")
    with pytest.raises(ValueError):
        log.append([_bare("X-1~u2")])
