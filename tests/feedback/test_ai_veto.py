# -*- coding: utf-8 -*-
"""AI 判「不对」否决（CV4 2026-12-21，字貫册3 单横错放：AI 整列复核判 63 格不是字，ingest --level ai 的「不对」不挡放行）。

约定的事件：`kind=confirm`、`payload.v=not_a_char`、`level=ai`、`actor=model`、`shape`＝被否的字。
`human_chars(ai_veto=…)` 记进 `ai_veto`、不进返回值；`seed_admit._ai_veto_pass` 把机器放行的格退回待审（doubt vision_flag）。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.feedback.events import EventLog, EventTarget
from helpers import make_event_h as make_event
from open_guji_cv.feedback.lookup import human_chars


def _ev(key, payload, *, seq=1, actor="user", batch="b", ts="2026-12-21T00:00:00Z", u=None, book="2"):
    _, pg, col, slot = key.split(":")
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                                  slot=int(slot.rstrip("ab")), anchor=None if u is None else {"u": u}),
                      payload, actor=actor, source_format="server", ts=ts)


_VETO = {"v": "not_a_char", "shape": "一", "level": "ai", "channel": "llm", "by": "ai", "source": "char_review",
         "why": "框顶横线"}
_AI = {"v": "confirm", "shape": "一", "level": "ai", "channel": "llm"}
_HUMAN = {"v": "confirm", "shape": "二", "level": "human"}


def _run(tmp_path, evs, **kw):
    log = EventLog(tmp_path)
    log.append(evs)
    veto: dict = {}
    got = human_chars("2", log, stale={}, ai_veto=veto, **kw)
    return got, veto


def test_ai_veto_recorded_not_a_pin(tmp_path):
    v = _ev("2:3:1:5", _VETO, actor="model")
    got, veto = _run(tmp_path, [v])
    assert got == {}
    assert veto["2:3:1:5"]["event"] == v.id and veto["2:3:1:5"]["shape"] == "一" and veto["2:3:1:5"]["why"] == "框顶横线"


def test_ai_veto_voids_earlier_ai_pin(tmp_path):
    a = _ev("2:3:1:5", _AI, actor="model", ts="2026-12-20T00:00:00Z")
    v = _ev("2:3:1:5", _VETO, actor="model", seq=2, ts="2026-12-21T00:00:00Z")
    got, veto = _run(tmp_path, [a, v])
    assert got == {} and veto["2:3:1:5"]["prev"] == "一"


def test_human_pin_beats_ai_veto(tmp_path):
    h = _ev("2:3:1:5", _HUMAN, ts="2026-12-20T00:00:00Z")
    v = _ev("2:3:1:5", _VETO, actor="model", seq=2, ts="2026-12-21T00:00:00Z")
    got, veto = _run(tmp_path, [h, v])
    assert got == {"2:3:1:5": "二"} and veto == {}


def test_later_human_pin_beats_ai_veto(tmp_path):
    v = _ev("2:3:1:5", _VETO, actor="model", ts="2026-12-20T00:00:00Z")
    h = _ev("2:3:1:5", _HUMAN, seq=2, ts="2026-12-21T00:00:00Z")
    got, veto = _run(tmp_path, [v, h])
    assert got == {"2:3:1:5": "二"} and veto == {}


def test_later_ai_pin_beats_ai_veto(tmp_path):
    v = _ev("2:3:1:5", _VETO, actor="model", ts="2026-12-20T00:00:00Z")
    a = _ev("2:3:1:5", _AI, actor="model", seq=2, ts="2026-12-21T00:00:00Z")
    got, veto = _run(tmp_path, [v, a])
    assert got == {"2:3:1:5": "一"} and veto == {}


def test_human_not_a_char_is_not_ai_veto(tmp_path):
    """人裁的 not_a_char 走排除名单那条路，不进 ai_veto。"""
    v = _ev("2:3:1:5", {"v": "not_a_char", "shape": "一", "level": "human"})
    got, veto = _run(tmp_path, [v])
    assert got == {} and veto == {}


def test_by_u_mode_also_reads(tmp_path):
    v = _ev("2:3:1:5", _VETO, actor="model", u=77)
    got, veto = _run(tmp_path, [v], by_u="prefer")
    assert got == {} and "2:3:1:5" in veto


def test_human_skip_wins_over_ai_veto(tmp_path):
    sk = _ev("2:3:1:5", {"v": "skip"}, ts="2026-12-20T00:00:00Z")
    v = _ev("2:3:1:5", _VETO, actor="model", seq=2, ts="2026-12-21T00:00:00Z")
    got, veto = _run(tmp_path, [sk, v], by_u="prefer")
    assert got == {} and veto == {}


def test_without_ai_veto_param_unchanged(tmp_path):
    log = EventLog(tmp_path)
    log.append([_ev("2:3:1:5", _VETO, actor="model")])
    assert human_chars("2", log, stale={}) == {}


# ── seed_admit 闸 ─────────────────────────────────────────────────────────

def _rec(i, admit=True, channel="match_margin", prov="lib", **kw):
    return NS(id=i, admit=admit, char="一", channel=channel, provenance=prov, evidence={}, doubts=[], **kw)


def test_ai_veto_pass_demotes_machine_admit_only():
    from open_guji_cv.steps.seed_admit_lanes import _ai_veto_pass
    m = _rec("2:3:1:5")
    h = _rec("2:3:1:6", channel="human", prov="human")
    x = _rec("2:3:1:7")
    x.doubts = ["excluded"]
    u = _rec("2:3:1:8", admit=False, channel=None, prov="")
    o = _rec("2:3:1:9")
    info = {"event": "evt_x", "shape": "一", "why": "框顶横线", "prev": None}
    logs: list = []
    n = _ai_veto_pass(NS(log=logs.append), 3, [NS(chars=[m, h, x, u, o])],
                      {m.id: info, h.id: info, x.id: info, u.id: info})
    assert n == 1
    assert (m.admit, m.channel, m.provenance) == (False, None, "")
    assert "vision_flag" in m.doubts and "ai_not_a_char" in m.doubts
    assert m.evidence["ai_not_a_char"] == {"event": "evt_x", "shape": "一", "why": "框顶横线"}
    assert m.evidence["demoted_from"]["by"] == "ai_not_a_char"
    assert h.admit and "vision_flag" not in h.doubts          # 人裁不动
    assert x.doubts == ["excluded"]                           # 排除名单上的不动
    assert not u.admit and "vision_flag" in u.doubts          # 没放行的也记疑问码（待审原因读得到）
    assert o.admit and logs
