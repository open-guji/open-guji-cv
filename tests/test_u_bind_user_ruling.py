# -*- coding: utf-8 -*-
"""按 u 绑格只认人裁、同格更晚的人跳过盖过旧条（CV4 2026-12-02，脉经 2:26:12:18 例）。

cv v0.10.16 起 `human_by_u`／`human_u_prefer` 缺省开。脉经 2 册 v016 重跑包里 2:26:12:18 走 human 通道放行「鼠」：
绑上的是 MJ-ai-1201-look 一条只带 u、level=ai、actor=model 的 AI 裁定；用户 12-02 00:11Z 更晚的 skip（level=human、actor=user）
在 `human_chars` 里被当「无字」忽略，旧 AI 条胜出。CV0 12-02 定口径：人裁＝actor=user 且 level 为 human 或缺失；
actor=model 一律不算；level=ai 一律不算；actor 缺失／认不出的生产不认；by=anon:… 先不认（留白名单入口）。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import open_guji_cv.feedback.bindings as B
import open_guji_cv.feedback.events as E
from open_guji_cv.feedback.events import EventLog, EventTarget, is_user_ruling, make_event
from open_guji_cv.feedback.lookup import human_chars


def _ev(key, payload, *, seq=1, actor="user", batch="b", ts="2026-12-01T00:00:00Z", u=None, book="2"):
    _, pg, col, slot = key.split(":")
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                                  slot=int(slot), anchor=None if u is None else {"u": u}),
                      payload, actor=actor, source_format="server", ts=ts)


# ── 人裁口径 ────────────────────────────────────────────────────────────

def test_user_without_level_is_human():
    assert is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲"}))


def test_user_level_human_is_human():
    assert is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "human"}))


def test_model_with_level_human_is_not_human():
    """史記 SJ-歸一-1127：actor=model 却写 level=human（误写）——不认。"""
    assert not is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "human"}, actor="model"))


def test_model_without_level_is_not_human():
    assert not is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, actor="model"))


def test_user_with_level_ai_is_not_human():
    """朱楓林集 MBJ-ai-*：actor=user、level=ai——不认。"""
    assert not is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "ai"}))


def test_user_with_level_machine_is_not_human():
    assert not is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "machine"}))


def test_actor_unknown_is_not_human():
    e = NS(actor=None, kind="confirm", batch="b", payload={"v": "confirm", "shape": "甲", "level": "human"})
    assert not is_user_ruling(e)


def test_batch_override_is_not_human():
    """批次覆盖表（ZM-cmpqc- 等，actor=user 没写 level 的 AI 会话批）——不认。"""
    assert not is_user_ruling(_ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, batch="ZM-cmpqc-01"))


def test_anon_by_not_human_unless_allowlisted(monkeypatch):
    """SJ-cmp-1201：actor=user、level=human、by=anon:SJ-cmp-1201（SJ 自判、批量落定写的）——不认；加进白名单才认。"""
    e = _ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "human", "by": "anon:SJ-cmp-1201",
                        "channel": "web_vote"}, batch="SJ-cmp-1201-01")
    assert not is_user_ruling(e)
    monkeypatch.setattr(E, "U_BIND_ANON_ALLOW", ("anon:SJ-cmp-1201",))
    assert is_user_ruling(e)


def test_allowlist_12_02():
    """12-02 白名单（CV0 定三项）：anon:sheldon（殿本 H-newchar-1201-f8）、SJ-3a-1130、SJ-unrec-1130 是用户本人票（认）；其余 SJ anon 批不认。"""
    assert E.U_BIND_ANON_ALLOW == ("anon:sheldon", "anon:SJ-3a-1130", "anon:SJ-unrec-1130")

    def ev(by, batch):
        return _ev("01:1:1:1", {"v": "confirm", "shape": "甲", "level": "human", "by": by, "channel": "web_vote"},
                   batch=batch, book="01")
    assert is_user_ruling(ev("anon:SJ-3a-1130", "SJ-3a-1130-01"))
    assert is_user_ruling(ev("anon:SJ-unrec-1130", "SJ-unrec-1130-07"))
    assert is_user_ruling(ev("anon:sheldon", "H-newchar-1201-f8"))
    for by, batch in (("anon:SJ-cmp-1201", "SJ-cmp-1201-01"), ("anon:SJ-wiki-1130", "SJ-wiki-1130-22"),
                      ("anon:SJ-ref2-1130", "SJ-ref2-1130-0"), ("anon:SJ-ref2b-1130", "SJ-ref2b-1130-02"),
                      ("anon:SJ-tail-1201", "SJ-tail-1201-41"), ("anon:SJ-lac-1129-AI", "SJ-lac-1129-24"),
                      ("anon:SJ-pua-1129-AI", "SJ-pua-1129-30")):
        assert not is_user_ruling(ev(by, batch)), by


# ── 按 u 绑格只认人裁 ─────────────────────────────────────────────────────

def _cells(boxes):
    cols = {}
    for (col, slot), (x0, y0, x1, y1) in boxes.items():
        q = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
        cols.setdefault(col, []).append(NS(slot=slot, sub=None, kind="char", quad_page=q))
    return NS(columns=[NS(col=c, cells=cs) for c, cs in cols.items()])


def _bind(monkeypatch, evs, umap, prefer=True):
    cur = _cells({(12, 18): (0, 0, 100, 100), (12, 19): (0, 100, 100, 200)})
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", B._ts("2026-12-02T03:00:00Z"), float("inf"), cur)])
    kw = dict(store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None, backfill={}, umap=umap, u_prefer=prefer)
    return {r["event"]: r for r in B.compute_page("2", 26, evs, **kw)}


_AI = {"v": "confirm", "shape": "鼠", "level": "ai", "source": "MJ 看图"}
_SKIP = {"v": "skip", "source": "char_review", "level": "human", "by": "sheldon", "channel": "console"}


def test_ai_u_only_event_not_bound_by_u(monkeypatch):
    """2:26:12:18 回归：只带 u 的 AI 裁定不借 u 绑现格（走老路径：现行切分晚于事件 → 不采信）。"""
    ai = _ev("2:26:12:18", _AI, actor="model", batch="MJ-ai-1201-look", seq=6, ts="2026-12-01T23:20:00Z", u=6278)
    r = _bind(monkeypatch, [ai], {"2:26:12:18": 6278})[ai.id]
    assert r["anchor"] != "u" and r["bound"] is None


def test_user_skip_u_only_event_bound_by_u(monkeypatch):
    sk = _ev("2:26:12:18", _SKIP, batch="H-sheldon-1202-look6-skip", ts="2026-12-02T00:11:28Z", u=6278)
    r = _bind(monkeypatch, [sk], {"2:26:12:18": 6278})[sk.id]
    assert (r["anchor"], r["status"], r["bound"]) == ("u", "valid", "2:26:12:18")


def test_ai_event_with_box_keeps_box_and_no_u_warn(monkeypatch):
    """AI 钉带框：照 human_by_u 关时按框绑，不按 u 改绑、也不挂 rebound_u_mismatch。"""
    ai = _ev("2:26:12:19", _AI, actor="model", u=6278)
    ai.target.anchor = {"u": 6278, "bbox": [0, 100, 100, 200]}
    r = _bind(monkeypatch, [ai], {"2:26:12:18": 6278})[ai.id]
    assert r["bound"] == "2:26:12:19" and r["anchor"] != "u" and "warn" not in r


def test_human_event_with_box_prefers_u(monkeypatch):
    h = _ev("2:26:12:19", {"v": "confirm", "shape": "䑕"}, u=6278)
    h.target.anchor = {"u": 6278, "bbox": [0, 100, 100, 200]}
    r = _bind(monkeypatch, [h], {"2:26:12:18": 6278})[h.id]
    assert r["bound"] == "2:26:12:18" and r["anchor"] == "u" and r["warn"] == "rebound_u_mismatch"


def test_allowlisted_anon_binds_by_u_and_others_not(monkeypatch):
    ok = _ev("2:26:12:18", {"v": "confirm", "shape": "䑕", "level": "human", "by": "anon:SJ-unrec-1130",
                            "channel": "web_vote"}, batch="SJ-unrec-1130-03", u=6278)
    no = _ev("2:26:12:18", {"v": "confirm", "shape": "䑕", "level": "human", "by": "anon:SJ-wiki-1130",
                            "channel": "web_vote"}, batch="SJ-wiki-1130-22", seq=2, u=6278)
    rows = _bind(monkeypatch, [ok, no], {"2:26:12:18": 6278})
    assert rows[ok.id]["anchor"] == "u" and rows[ok.id]["bound"] == "2:26:12:18"
    assert rows[no.id]["anchor"] != "u" and rows[no.id]["bound"] is None


# ── 同格更晚的人跳过盖过旧条 ──────────────────────────────────────────────

def _chars(tmp_path, evs, by_u="prefer"):
    log = EventLog(tmp_path)
    log.append(evs)
    sk: dict = {}
    got = human_chars("2", log, stale={}, by_u=by_u, skipped=sk)
    return got, sk


def test_mj_2_26_12_18_skip_beats_earlier_ai(tmp_path):
    """脉经 2:26:12:18：AI「鼠」(12-01 23:20Z) ＋ 用户 skip (12-02 00:11Z) → 不采信「鼠」，格回待定。"""
    ai = _ev("2:26:12:18", _AI, actor="model", batch="MJ-ai-1201-look", seq=6, ts="2026-12-01T23:20:00Z", u=6278)
    sk = _ev("2:26:12:18", _SKIP, batch="H-sheldon-1202-look6-skip", ts="2026-12-02T00:11:28Z", u=6278)
    got, skipped = _chars(tmp_path, [ai, sk])
    assert "2:26:12:18" not in got
    assert skipped["2:26:12:18"]["prev"] == "鼠" and skipped["2:26:12:18"]["event"] == sk.id


def test_skip_beats_earlier_human_too(tmp_path):
    a = _ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, ts="2026-12-01T00:00:00Z")
    b = _ev("2:1:1:1", {"v": "skip"}, seq=2, ts="2026-12-01T01:00:00Z")
    got, skipped = _chars(tmp_path, [a, b])
    assert got == {} and "2:1:1:1" in skipped


def test_later_human_confirm_after_skip_wins(tmp_path):
    sk = _ev("2:26:12:18", _SKIP, ts="2026-12-02T00:11:28Z")
    fix = _ev("2:26:12:18", {"v": "confirm", "shape": "䑕", "level": "human"}, seq=2, ts="2026-12-02T05:29:00Z")
    got, skipped = _chars(tmp_path, [sk, fix])
    assert got == {"2:26:12:18": "䑕"} and skipped == {}


def test_later_ai_after_skip_does_not_override(tmp_path):
    sk = _ev("2:1:1:1", _SKIP, ts="2026-12-02T00:00:00Z")
    ai = _ev("2:1:1:1", _AI, actor="model", seq=2, ts="2026-12-02T01:00:00Z")
    got, skipped = _chars(tmp_path, [sk, ai])
    assert got == {} and "2:1:1:1" in skipped


def test_two_human_latest_wins(tmp_path):
    a = _ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, ts="2026-12-01T02:00:00Z")
    b = _ev("2:1:1:1", {"v": "confirm", "shape": "乙", "level": "human"}, seq=2, ts="2026-12-01T03:00:00Z")
    got, _ = _chars(tmp_path, [b, a])
    assert got == {"2:1:1:1": "乙"}


def test_ai_skip_is_not_a_human_skip(tmp_path):
    a = _ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, ts="2026-12-01T02:00:00Z")
    b = _ev("2:1:1:1", {"v": "skip", "level": "ai"}, seq=2, ts="2026-12-01T03:00:00Z")
    got, skipped = _chars(tmp_path, [a, b])
    assert got == {"2:1:1:1": "甲"} and skipped == {}


def test_by_u_off_keeps_old_behavior(tmp_path):
    """human_by_u 写 false 的册：skip 照旧不盖（行为与改前相同）。"""
    ai = _ev("2:26:12:18", _AI, actor="model", ts="2026-12-01T23:20:00Z")
    sk = _ev("2:26:12:18", _SKIP, seq=2, ts="2026-12-02T00:11:28Z")
    got, skipped = _chars(tmp_path, [ai, sk], by_u=False)
    assert got == {"2:26:12:18": "鼠"} and skipped == {}


# ── seed_admit 人跳过闸 ──────────────────────────────────────────────────

def test_human_skip_pass_demotes_machine_admit():
    from open_guji_cv.steps.seed_admit_lanes import _human_skip_pass
    m = NS(id="2:26:12:18", admit=True, char="鼠", channel="match_margin", provenance="lib", evidence={}, doubts=[])
    h = NS(id="2:26:12:19", admit=True, char="人", channel="human", provenance="human", evidence={}, doubts=[])
    o = NS(id="2:26:12:20", admit=True, char="之", channel="match_ref", provenance="lib", evidence={}, doubts=[])
    logs: list = []
    n = _human_skip_pass(NS(log=logs.append), 26, [NS(chars=[m, h, o])],
                         {"2:26:12:18": {"event": "evt_x", "ts": "t", "prev": "鼠"},
                          "2:26:12:19": {"event": "evt_y", "ts": "t", "prev": None}})
    assert n == 1 and (m.admit, m.channel) == (False, None) and "human_skip" in m.doubts
    assert m.evidence["human_skip"] == {"event": "evt_x", "prev": "鼠"}
    assert m.evidence["demoted_from"]["by"] == "human_skip"
    assert h.admit and o.admit and logs
