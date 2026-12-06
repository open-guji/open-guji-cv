# -*- coding: utf-8 -*-
"""人裁判据「四处一致」用例矩阵（CV4 2026-12-02，CV0 定口径；manager `feedback.levels` 同名函数请引这张表）。

判据（`events.is_user_ruling`）：actor=user 且 level 为 human 或缺失；actor=model 不论 level 不算；level=ai／machine 不算；
by=anon:* 只认白名单（`events.U_BIND_ANON_ALLOW`）；批次覆盖表不算。同一判据在四处读者上结论一致：
① `events.is_user_ruling`／`counts_as_human`（钉）；② `rulings.ruling_level`／`is_human_ruling`（裁定 ctx_ruling）；
③ `lookup.human_chars` 的「AI 不压人裁」优先级；④ `bindings.compute_page` 按 u 绑格。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import (Event, EventLog, EventTarget, counts_as_human, counts_as_pin,
                                          is_human_ruling, is_user_ruling, make_event)
from open_guji_cv.feedback.lookup import human_chars
from open_guji_cv.feedback.rulings import is_human_ruling as ruling_is_human
from open_guji_cv.feedback.rulings import ruling_level, skip_in_eval

#: (说明, actor, payload 附加字段, 批次, 是不是人裁)
CASES = [
    ("user 缺 level", "user", {}, "H-web-01", True),
    ("user level=human", "user", {"level": "human", "by": "sheldon"}, "H-sheldon-1202", True),
    ("user level=ai（MBJ-ai-*）", "user", {"level": "ai"}, "MBJ-ai-yue-1130", False),
    ("user level=machine", "user", {"level": "machine"}, "auto-x", False),
    ("model level=human（SJ-歸一-1127 误写）", "model", {"level": "human"}, "SJ-歸一-1127", False),
    ("model 缺 level", "model", {}, "r52-ctx2-2rounds", False),
    ("model level=ai", "model", {"level": "ai"}, "MJ-ai-1201-look", False),
    ("user 批次覆盖 ZM-cmpqc-", "user", {}, "ZM-cmpqc-vol01-2026-11", False),
    ("user by=anon:SJ-wiki-1130（SJ 自判）", "user", {"level": "human", "by": "anon:SJ-wiki-1130", "channel": "web_vote"},
     "SJ-wiki-1130-22", False),
    ("user by=anon:SJ-cmp-1201（SJ 自判）", "user", {"level": "human", "by": "anon:SJ-cmp-1201", "channel": "web_vote"},
     "SJ-cmp-1201-01", False),
    ("user by=anon:SJ-unrec-1130（白名单）", "user", {"level": "human", "by": "anon:SJ-unrec-1130", "channel": "web_vote"},
     "SJ-unrec-1130-07", True),
    ("user by=anon:SJ-3a-1130（白名单）", "user", {"level": "human", "by": "anon:SJ-3a-1130", "channel": "web_vote"},
     "SJ-3a-1130-01", True),
    ("user by=anon:sheldon（白名单）", "user", {"level": "human", "by": "anon:sheldon", "channel": "web_vote"},
     "H-newchar-1201-f8", True),
    ("user by=member:…（网站会员）", "user", {"level": "human", "by": "member:KPMPK8HK", "channel": "web_vote"},
     "H-web-02-2026", True),
]
IDS = [c[0] for c in CASES]


def _pin(actor, extra, batch, *, key="2:26:12:18", shape="甲", ts="2026-12-01T00:00:00Z", u=None, seq=1):
    _, pg, col, slot = key.split(":")
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book="2", page=int(pg), col=int(col),
                                  slot=int(slot), anchor=None if u is None else {"u": u}),
                      {"v": "confirm", "shape": shape, **extra}, actor=actor, source_format="server", ts=ts)


@pytest.mark.parametrize("name,actor,extra,batch,human", CASES, ids=IDS)
def test_pin_predicates(name, actor, extra, batch, human):
    e = _pin(actor, extra, batch)
    assert is_user_ruling(e) is human and is_human_ruling(e) is human
    assert counts_as_human(e) is (human and counts_as_pin(e))


@pytest.mark.parametrize("name,actor,extra,batch,human", CASES, ids=IDS)
def test_ruling_predicates(name, actor, extra, batch, human):
    """同一来源三字段写在裁定（ctx_ruling，payload.source=llm）上：结论相同；评测口径 skip_in_eval 只读明写 ai 的非人裁。"""
    e = Event(id=f"evt_{batch}_1", batch=batch, seq=1, ts="2026-12-01T00:00:00Z", kind="ctx_ruling",
              target=EventTarget(step="seed_admit", unit="cell", key="2:26:12:18"),
              payload={"source": "llm", "group": "g", "char": "甲", **extra}, actor=actor)
    assert ruling_is_human(e) is human
    assert (ruling_level(e) == "human") is human
    if not human and extra.get("level") in ("ai", "machine"):
        assert ruling_level(e) == "ai" and not skip_in_eval(e)
    else:
        assert skip_in_eval(e)          # 人判与来源不明（如 actor=model 写 level=human、匿名批）评测一律跳


@pytest.mark.parametrize("name,actor,extra,batch,human", CASES, ids=IDS)
def test_human_chars_priority(tmp_path, name, actor, extra, batch, human):
    """先写这条（甲），后写一条普通 AI 钉（乙）：是人裁 → AI 不压，留甲；不是 → 后到覆盖成乙（不算钉的也是乙）。"""
    log = EventLog(tmp_path)
    log.append([_pin(actor, extra, batch, shape="甲", ts="2026-12-01T00:00:00Z"),
                _pin("model", {"level": "ai"}, "MJ-ai-x", shape="乙", ts="2026-12-01T01:00:00Z", seq=2)])
    got = human_chars("2", log, stale={})
    assert got.get("2:26:12:18") == ("甲" if human else "乙")


@pytest.mark.parametrize("name,actor,extra,batch,human", CASES, ids=IDS)
def test_u_binding(monkeypatch, name, actor, extra, batch, human):
    q = [(100, 0), (0, 0), (0, 100), (100, 100)]
    cur = NS(columns=[NS(col=12, cells=[NS(slot=18, sub=None, kind="char", quad_page=q)])])
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", B._ts("2026-12-02T03:00:00Z"), float("inf"), cur)])
    e = _pin(actor, extra, batch, u=6278)
    r = B.compute_page("2", 26, [e], store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None, backfill={},
                       umap={"2:26:12:18": 6278}, u_prefer=True)[0]
    assert (r["anchor"] == "u") is human


def test_human_model_batches_still_override_human(tmp_path):
    """HUMAN_MODEL_BATCHES（人授意的重写，actor=model）12-02 起不算人裁，但照旧可压更早的人裁（史記 r74-v01、殿本 H-mojibake-fix）。"""
    log = EventLog(tmp_path)
    log.append([_pin("user", {}, "char-review-grid", shape="甲", ts="2026-11-01T00:00:00Z"),
                _pin("model", {}, "r74-v01", shape="乙", ts="2026-11-02T00:00:00Z", seq=2)])
    assert not is_user_ruling(_pin("model", {}, "r74-v01"))
    assert human_chars("2", log, stale={}) == {"2:26:12:18": "乙"}


def test_ai_override_flag_still_overrides(tmp_path):
    """SJ-歸一-1127 迁成 level=ai 时要带 payload.override_human=true（用户定的归一，要压旧人裁）。"""
    log = EventLog(tmp_path)
    log.append([_pin("user", {}, "char-review-sj-r1", shape="関", ts="2026-11-10T00:00:00Z"),
                _pin("model", {"level": "ai", "override_human": True}, "SJ-歸一-1127", shape="關",
                     ts="2026-11-27T00:00:00Z", seq=2)])
    assert human_chars("2", log, stale={}) == {"2:26:12:18": "關"}
