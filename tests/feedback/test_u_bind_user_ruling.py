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
import open_guji_cv.core.voters as V
from open_guji_cv.feedback.events import EventLog, EventTarget, is_user_ruling, make_event
from helpers import make_event_h as make_event
from open_guji_cv.feedback.lookup import human_chars


def _ev(key, payload, *, seq=1, actor="user", batch="b", ts="2026-12-01T00:00:00Z", u=None, book="2"):
    _, pg, col, slot = key.split(":")
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                                  slot=int(slot.rstrip("ab")), anchor=None if u is None else {"u": u}),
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
    """actor=user、level=human、by=anon:…（如 SJ 自判批量落定写的）——不认；加进白名单才认。
    （原用 SJ-cmp-1201，#2478 已把该批记进批次覆盖表改记 AI，白名单也救不回；此处换一个不在覆盖表的批名。）"""
    e = _ev("2:1:1:1", {"v": "confirm", "shape": "甲", "level": "human", "by": "anon:SJ-anontest-1202",
                        "channel": "web_vote"}, batch="SJ-anontest-1202-01")
    assert not is_user_ruling(e)
    monkeypatch.setattr(V, "U_BIND_ANON_ALLOW", ("anon:SJ-anontest-1202",))
    assert is_user_ruling(e)


def test_allowlist_12_02(monkeypatch):
    """12-02 白名单（CV0 定三项）：anon:sheldon（殿本 H-newchar-1201-f8）、SJ-3a-1130、SJ-unrec-1130 是用户本人票（认）；其余 SJ anon 批不认。"""
    assert E.U_BIND_ANON_ALLOW == ("anon:sheldon", "anon:SJ-3a-1130", "anon:SJ-unrec-1130") and len(E.OWNER_ANON_SHA256) == 1

    def ev(by, batch):
        return _ev("01:1:1:1", {"v": "confirm", "shape": "甲", "level": "human", "by": by, "channel": "web_vote"},
                   batch=batch, book="01")
    assert is_user_ruling(ev("anon:SJ-3a-1130", "SJ-3a-1130-01"))
    assert is_user_ruling(ev("anon:SJ-unrec-1130", "SJ-unrec-1130-07"))
    assert is_user_ruling(ev("anon:sheldon", "H-newchar-1201-f8"))
    # 12-05：网站匿名投票号（用户本人，CV0 转）；别的匿名网站号照旧不认
    import hashlib
    fake = "anon:aaaaaaaaaaaaaaaa"     # 假号：真号只存哈希，测试里不出现
    monkeypatch.setattr(V, "OWNER_ANON_SHA256", (hashlib.sha256(("guji-owner-voter:" + fake).encode()).hexdigest(),))
    assert is_user_ruling(ev(fake, "H-web-15-2026-12-04-1332"))
    assert E.is_owner_anon(fake) and not E.is_owner_anon("anon:bbbbbbbbbbbbbbbb") and not E.is_owner_anon("anon:aaaa") and not E.is_owner_anon(None)
    assert not is_user_ruling(ev("anon:0000000000000000", "H-web-013-2026-12-04-2218"))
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


def test_ai_u_only_pin_bound_by_u_location_only(monkeypatch):
    """CV0 2026-12-16（改 12-02 口径）：只带 u 的 AI 钉按 u 找现格（u 只管「在哪」），记 `u_who="pin"`；
    谁说了算仍归 `human_chars`（见 `test_mj_2_26_12_18_skip_beats_earlier_ai`、`test_ai_u_pin_bound_then_later_skip_wins`）。"""
    ai = _ev("2:26:12:18", _AI, actor="model", batch="MJ-ai-1201-look", seq=6, ts="2026-12-01T23:20:00Z", u=6278)
    r = _bind(monkeypatch, [ai], {"2:26:12:18": 6278})[ai.id]
    assert (r["anchor"], r["status"], r["bound"], r["u_who"]) == ("u", "valid", "2:26:12:18", "pin")


def test_ai_u_only_pin_follows_recut(monkeypatch):
    """WYG v0.11.15 例：整册重切（现行切分晚于 AI 钉）、格号顺移 → 按 u 改绑到新格，不再判 unanchored 丢掉。"""
    ai = _ev("2:26:12:18", _AI, actor="model", ts="2026-12-01T23:20:00Z", u=6278)
    r = _bind(monkeypatch, [ai], {"2:26:12:19": 6278})[ai.id]
    assert (r["anchor"], r["status"], r["bound"]) == ("u", "rebound", "2:26:12:19")


def test_ai_u_only_pin_u_not_in_ledger_keeps_old_path(monkeypatch):
    """账里没有这个 u（格被并掉／删掉）：照旧走老路径（裁于现行切分之前 → 不采信）。"""
    ai = _ev("2:26:12:18", _AI, actor="model", ts="2026-12-01T23:20:00Z", u=6278)
    r = _bind(monkeypatch, [ai], {"2:26:12:18": 9999})[ai.id]
    assert r["anchor"] != "u" and r["bound"] is None and r["status"] == "unanchored"


def test_vision_check_u_only_not_bound(monkeypatch):
    """不当钉的事件（看图结论 source=vision）不借 u 绑。"""
    v = _ev("2:26:12:18", {"v": "confirm", "shape": "鼠", "level": "ai", "source": "vision"}, actor="model",
            ts="2026-12-01T23:20:00Z", u=6278)
    r = _bind(monkeypatch, [v], {"2:26:12:18": 6278})[v.id]
    assert r["anchor"] != "u"


def test_user_skip_u_only_event_bound_by_u(monkeypatch):
    sk = _ev("2:26:12:18", _SKIP, batch="H-sheldon-1202-look6-skip", ts="2026-12-02T00:11:28Z", u=6278)
    r = _bind(monkeypatch, [sk], {"2:26:12:18": 6278})[sk.id]
    assert (r["anchor"], r["status"], r["bound"]) == ("u", "valid", "2:26:12:18")


def test_ai_event_with_box_keeps_box_but_warns_u_mismatch(monkeypatch):
    """AI 钉带框：仍按框绑、不按 u 改绑；框与 u 格不同只挂 rebound_u_mismatch（2026-12-23 起 AI 钉也报）。"""
    ai = _ev("2:26:12:19", _AI, actor="model", u=6278)
    ai.target.anchor = {"u": 6278, "bbox": [0, 100, 100, 200]}
    r = _bind(monkeypatch, [ai], {"2:26:12:18": 6278})[ai.id]
    assert r["bound"] == "2:26:12:19" and r["anchor"] != "u" and r["warn"] == "rebound_u_mismatch" and r["u_bound"] == "2:26:12:18"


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


# ── 无字人裁（图形／非字）也按 u 绑（CV4 12-02，史記 22:83:7:9a、38:51:3:21a）────────────
#
# 史記两格最新人裁是用户在 H-sheldon-1202-sj26 点的「认不出」（v=figure，只带 u）。cv 0.10.17 的 `human_chars` 按
# `target.key` 弹旧字，不走 u 绑定；格号一变，更早的 SJ-wiki-1130（by=anon 不按 u 绑、按框绑丢）照旧记进 lost，
# 格挂 human_unbound、pending ref_lacuna。

_WIKI = {"v": "confirm", "level": "human", "by": "anon:SJ-wiki-1130", "channel": "web_vote"}
_FIG = {"v": "figure", "level": "human", "by": "sheldon"}


def _chars_bound(tmp_path, monkeypatch, evs, rows, by_u="prefer"):
    """绑定表用桩：`rows` = {事件 id: 绑定行}（格号变、u 不变由绑定行表达）。"""
    log = EventLog(tmp_path)
    log.append(evs)
    monkeypatch.setattr(B, "book_bindings", lambda *a, **k: rows)
    monkeypatch.setattr(B, "strict_enabled", lambda: False)
    lost: dict = {}
    sk: dict = {}
    nc: dict = {}
    got = human_chars(evs[0].target.book, log, stale={}, bind=True, lost=lost, by_u=by_u, skipped=sk, nochar=nc)
    return got, lost, sk, nc


def _row(ev, bound, status="valid", anchor="u"):
    return {"event": ev.id, "key": ev.target.key, "ts": ev.ts, "bound": bound, "status": status, "anchor": anchor}


def test_shiji_22_83_7_9a_figure_follows_u(tmp_path, monkeypatch):
    """22:83:7:9a：旧 SJ-wiki「䰛」按框绑丢；用户 figure 按 u 17072 绑到现格（格号变成 22:83:7:9）→ 不再记丢，现格记无字人裁。"""
    wiki = _ev("22:83:7:9a", {**_WIKI, "shape": "䰛"}, batch="SJ-wiki-1130-22", ts="2026-11-30T05:44:00Z", book="22")
    fig = _ev("22:83:7:9a", _FIG, batch="H-sheldon-1202-sj26", seq=9, ts="2026-12-02T06:51:03Z", u=17072, book="22")
    rows = {wiki.id: _row(wiki, None, status="void", anchor="live"), fig.id: _row(fig, "22:83:7:9", status="rebound")}
    got, lost, sk, nc = _chars_bound(tmp_path, monkeypatch, [wiki, fig], rows)
    assert got == {} and lost == {} and sk == {}
    assert nc == {"22:83:7:9": {"event": fig.id, "ts": fig.ts, "v": "figure", "prev": None, "orig": "22:83:7:9a"}}


def test_shiji_38_51_3_21a_figure_voids_box_bound_wiki(tmp_path, monkeypatch):
    """38:51:3:21a：旧 SJ-wiki「䲛」按框绑到现格 38:51:3:20a，用户 figure 按 u 11161 也落 38:51:3:20a → 旧字作废。"""
    wiki = _ev("38:51:3:21a", {**_WIKI, "shape": "䲛"}, batch="SJ-wiki-1130-38", ts="2026-11-30T05:59:00Z", book="38")
    fig = _ev("38:51:3:21a", _FIG, batch="H-sheldon-1202-sj26", seq=18, ts="2026-12-02T06:51:13Z", u=11161, book="38")
    rows = {wiki.id: _row(wiki, "38:51:3:20a", status="rebound", anchor="live"),
            fig.id: _row(fig, "38:51:3:20a", status="rebound")}
    got, lost, sk, nc = _chars_bound(tmp_path, monkeypatch, [wiki, fig], rows)
    assert got == {} and lost == {}
    assert nc["38:51:3:20a"]["prev"] == "䲛" and nc["38:51:3:20a"]["v"] == "figure"


def test_not_a_char_also_follows_u_and_blocks_later_ai(tmp_path, monkeypatch):
    """非字人裁同样按 u 绑；之前的 AI 钉作废，之后的 AI 钉压不过它；再后的人裁定字照常采信。"""
    ai0 = _ev("2:1:1:1", _AI, actor="model", batch="MJ-ai", ts="2026-12-01T00:00:00Z")
    nac = _ev("2:1:1:1", {"v": "not_a_char", "level": "human"}, seq=2, ts="2026-12-01T01:00:00Z", u=7)
    ai1 = _ev("2:1:1:1", _AI, actor="model", batch="MJ-ai2", seq=3, ts="2026-12-01T02:00:00Z")
    rows = {ai0.id: _row(ai0, "2:1:1:2", anchor="live"), nac.id: _row(nac, "2:1:1:2", status="rebound"),
            ai1.id: _row(ai1, "2:1:1:2", anchor="live")}
    got, lost, _, nc = _chars_bound(tmp_path, monkeypatch, [ai0, nac, ai1], rows)
    assert got == {} and nc["2:1:1:2"]["v"] == "not_a_char" and nc["2:1:1:2"]["prev"] == "鼠"
    fix = _ev("2:1:1:1", {"v": "confirm", "shape": "䑕", "level": "human"}, seq=4, ts="2026-12-01T03:00:00Z", u=7)
    rows[fix.id] = _row(fix, "2:1:1:2", status="rebound")
    got, lost, _, nc = _chars_bound(tmp_path / "2", monkeypatch, [ai0, nac, ai1, fix], rows)
    assert got == {"2:1:1:2": "䑕"} and nc == {}


def test_ai_figure_is_not_a_human_nochar(tmp_path, monkeypatch):
    """level=ai 的 figure 不按 u 绑、不记 nochar（照旧按 target.key 作废旧字）。"""
    h = _ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, ts="2026-12-01T00:00:00Z")
    f = _ev("2:1:1:1", {"v": "figure", "level": "ai"}, actor="model", seq=2, ts="2026-12-01T01:00:00Z")
    rows = {h.id: _row(h, "2:1:1:2", status="rebound", anchor="live"), f.id: _row(f, "2:1:1:2", anchor="live")}
    got, _, _, nc = _chars_bound(tmp_path, monkeypatch, [h, f], rows)
    assert got == {"2:1:1:2": "甲"} and nc == {}


def test_figure_by_u_off_keeps_old_behavior(tmp_path):
    """human_by_u 关：figure 照旧按 target.key 作废旧字，不记 nochar。"""
    a = _ev("2:1:1:1", {"v": "confirm", "shape": "甲"}, ts="2026-12-01T00:00:00Z")
    f = _ev("2:1:1:1", _FIG, seq=2, ts="2026-12-01T01:00:00Z")
    log = EventLog(tmp_path)
    log.append([a, f])
    nc: dict = {}
    assert human_chars("2", log, stale={}, by_u=False, nochar=nc) == {} and nc == {}


def test_human_nochar_renders_as_figure_slot():
    """seed_admit 给无字人裁格写的 evidence.excluded=human:figure → 文本层当图片格（同排除名单 figure）。"""
    from open_guji_cv.products.kinds.recog import AdmitRec
    from open_guji_cv.report.slots import _to_slot
    rec = AdmitRec(id="22:83:7:9", slot=9, sub=None, admit=False, channel=None, char=None, provenance="",
                   doubts=["excluded"], evidence={"excluded": "human:figure", "human_nochar": {"event": "e", "prev": None}})
    s = _to_slot("22", 83, 7, rec, None)
    assert s.figure and s.char == "□" and s.human and not s.excluded
    rec2 = AdmitRec(id="22:83:7:10", slot=10, sub=None, admit=False, channel=None, char=None, provenance="",
                    doubts=["excluded"], evidence={"excluded": "human:not_a_char"})
    assert _to_slot("22", 83, 7, rec2, None).excluded


def test_ai_u_pin_bound_then_later_skip_wins(tmp_path, monkeypatch):
    """AI 钉按 u 绑到重切后的新格（CV0 12-16），同一现格更晚的人跳过照样盖过它（脉经 2:26:12:18 口径不退）。"""
    import open_guji_cv.feedback.bindings as BB
    ai = _ev("2:26:12:18", _AI, actor="model", ts="2026-12-01T23:20:00Z", u=6278)
    sk = _ev("2:26:12:19", _SKIP, seq=2, ts="2026-12-02T00:11:28Z", u=6278)
    rows = {ai.id: {"event": ai.id, "key": "2:26:12:18", "bound": "2:26:12:19", "status": "rebound", "anchor": "u", "u_who": "pin"},
            sk.id: {"event": sk.id, "key": "2:26:12:19", "bound": "2:26:12:19", "status": "valid", "anchor": "u"}}
    monkeypatch.setattr(BB, "book_bindings", lambda *a, **k: rows)
    log = EventLog(tmp_path)
    log.append([ai, sk])
    skipped: dict = {}
    got = human_chars("2", log, stale={}, bind=True, by_u="prefer", skipped=skipped)
    assert got == {} and skipped["2:26:12:19"]["prev"] == "鼠"
    # 没有人跳过时，AI 钉落在新格上（不再掉绑）
    monkeypatch.setattr(BB, "book_bindings", lambda *a, **k: {ai.id: rows[ai.id]})
    log2 = EventLog(tmp_path / "b")
    log2.append([ai])
    assert human_chars("2", log2, stale={}, bind=True, by_u="prefer") == {"2:26:12:19": "鼠"}


# ── 网站票只带 u（CV0 2026-12-23，脉经 2:10:7:15b／2:10:11:16／2:10:12:1a）──────────────

def _web(key, *, confirmed=1, by="anon:0123456789abcdef", u=6278, value="之", confirmed_by="member:EDITOR01"):
    from open_guji_cv.core.decision_rows import row_to_event_dict
    from open_guji_cv.feedback.events import Event
    row = {"id": f"cr:i:ws:pi_x:{by[5:]}~1~mv", "ts": "2026-12-19T00:00:00Z", "book": key.split(":")[0], "unit": "cell",
           "u": u, "cell_key": key, "kind": "confirm", "value": value, "level": "reader", "submitted_by": by,
           "source": "web_ballot", "batch": "web-ballot", "confirmed": confirmed, "confirmed_by": confirmed_by, "extra": None}
    return Event.model_validate(row_to_event_dict(row))


def test_confirmed_anon_web_vote_bound_by_u(monkeypatch):
    """编辑已确认的匿名读者票（读口记 level=human，不在白名单所以不是 `is_user_ruling`）：只带 u、没有框，按 u 找格，不再 unanchored。"""
    w = _web("2:26:12:18")
    assert w.target.step == "web" and not is_user_ruling(w) and E.event_level(w) == "human"
    r = _bind(monkeypatch, [w], {"2:26:12:18": 6278}, prefer=False)[w.id]
    assert (r["anchor"], r["status"], r["bound"], r["u_who"]) == ("u", "valid", "2:26:12:18", "web")


def test_web_vote_follows_recut(monkeypatch):
    w = _web("2:26:12:18")
    r = _bind(monkeypatch, [w], {"2:26:12:19": 6278}, prefer=False)[w.id]
    assert (r["anchor"], r["status"], r["bound"]) == ("u", "rebound", "2:26:12:19")


def test_web_vote_dead_u_not_force_bound(monkeypatch):
    """账里没有这个 u（格并掉／删掉）：不按 u 强配，照旧走老路径（时间戳／格号，裁于现行切分之后才认原格号）。"""
    w = _web("2:26:12:18")
    r = _bind(monkeypatch, [w], {"2:26:12:18": 999}, prefer=False)[w.id]
    assert r.get("anchor") != "u" and "u_who" not in r


def test_unconfirmed_reader_vote_not_a_pin_not_bound(monkeypatch):
    """未确认读者票（level=reader）不是钉：不因按 u 绑而升级。"""
    w = _web("2:26:12:18", confirmed=0)
    assert E.event_level(w) is None
    rows = _bind(monkeypatch, [w], {"2:26:12:18": 6278}, prefer=False)
    assert w.id not in rows or rows[w.id].get("anchor") != "u"


def test_web_vote_level_unchanged_by_binding(monkeypatch):
    """绑格不改票的级别：AI 不压它的规则、人跳过盖它的规则照旧由 human_chars 按级别管。"""
    w = _web("2:26:12:18")
    assert w.payload["level"] == "human" and w.payload["by"].startswith("anon:")


def test_anon_self_confirmed_vote_stays_reader(monkeypatch):
    """CV0 2026-12-23：匿名号自己确认自己的票、不在白名单 → 不算确认，仍是读者票（不是钉、不按 u 绑、不放行）。"""
    for cb in ("anon:0123456789abcdef", "0123456789abcd"):
        w = _web("2:26:12:18", confirmed_by=cb)
        assert w.payload["level"] == "reader" and E.event_level(w) is None
        rows = _bind(monkeypatch, [w], {"2:26:12:18": 6278}, prefer=False)
        assert w.id not in rows or rows[w.id].get("anchor") != "u"


def test_member_self_confirmed_still_human():
    """会员票（用户 12-06：会员票一律算人裁）不受自确认规则影响。"""
    w = _web("2:26:12:18", by="member:AAAA1111", confirmed_by="member:AAAA1111")
    assert w.payload["level"] == "human"


def test_owner_anon_self_confirmed_still_human(monkeypatch):
    monkeypatch.setattr(V, "is_owner_anon", lambda by: by == "anon:0123456789abcdef")
    w = _web("2:26:12:18", confirmed_by="anon:0123456789abcdef")
    assert w.payload["level"] == "human"
