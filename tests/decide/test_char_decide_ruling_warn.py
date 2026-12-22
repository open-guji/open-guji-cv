# -*- coding: utf-8 -*-
"""char_decide「新鲜，跳过」时的裁定警告（只警告：不动指纹、不改产物、不判过期；康熙 03 p12 任务 #29125 的空跑）。

engine._warn_skipped → stale_hooks 的 warn 口 → steps/char_decide_ruling_warn.newer_rulings：
本页有晚于产物时间、而产物里没吃进的定字类裁定才报；已吃进的、更早的、别页的、格号对不上的不报。
"""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace as NS

import open_guji_cv.steps  # noqa: F401  登记 warn 口
from helpers import make_event_h as make_event
from open_guji_cv.core import stale_hooks
from open_guji_cv.core.engine import Engine, RunReport
from open_guji_cv.feedback.events import EventLog, EventTarget
from open_guji_cv.steps import char_decide_ruling_warn as W

T0 = datetime(2026, 12, 19, 23, 0, 0, tzinfo=timezone.utc).timestamp()      # 产物写入时间
NEW, OLD = "2026-12-19T23:25:42Z", "2026-12-19T20:00:00Z"


def _ev(key, payload, *, ts, seq=1, batch="b", actor="user"):
    book, pg, col, slot = key.split(":")
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                                  slot=int(slot.rstrip("ab")), anchor=None),
                      payload, actor=actor, source_format="server", ts=ts)


_AI_NEI = {"v": "confirm", "shape": "内", "level": "ai", "channel": "vision", "by": "kx"}


def _eng(tmp_path, monkeypatch, evs, recs, step="char_decide"):
    log = EventLog(tmp_path)
    log.append(evs)
    monkeypatch.setattr("open_guji_cv.feedback.events.EventLog", lambda *a, **k: log)
    raw = {"seed_admit": {"columns": [{"chars": recs}]}}
    return NS(book=NS(id="3"), store=NS(read_raw=lambda b, s, k: raw), log=lambda m: None), NS(spec=NS(id=step))


def _rec(i, admit, char):
    return {"id": i, "admit": admit, "char": char}


def test_newer_ruling_not_in_product_is_reported(tmp_path, monkeypatch):
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:13b", _AI_NEI, ts=NEW)], [_rec("3:12:1:13b", True, "丙")])
    got = W.newer_rulings(e, st, 12, T0)
    assert [g["key"] for g in got] == ["3:12:1:13b"] and got[0]["shape"] == "内"


def test_already_taken_in_product_not_reported(tmp_path, monkeypatch):
    """--force 重算过的页：产物里该格已是裁定的字，不再报（真没吃进才报，不只比时间）。"""
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:13b", _AI_NEI, ts=NEW)], [_rec("3:12:1:13b", True, "内")])
    assert W.newer_rulings(e, st, 12, T0) == []


def test_older_other_page_and_unknown_cell_not_reported(tmp_path, monkeypatch):
    evs = [_ev("3:12:1:13b", _AI_NEI, ts=OLD),                       # 早于产物
           _ev("3:13:1:2", _AI_NEI, ts=NEW, seq=2),                  # 别页
           _ev("3:12:2:5", _AI_NEI, ts=NEW, seq=3)]                  # 产物里没有这个格号（重切／按 u 绑）：判不了
    e, st = _eng(tmp_path, monkeypatch, evs, [_rec("3:12:1:13b", True, "丙")])
    got = W.newer_rulings(e, st, 12, T0)
    assert [g["key"] for g in got] == ["3:12:2:5"] and got[0]["unjudged"]          # 格号对不上：只计数、标未判


def test_negative_ruling_taken_when_not_admitted(tmp_path, monkeypatch):
    fig = {"v": "figure", "level": "human"}
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:3", fig, ts=NEW)], [_rec("3:12:1:3", True, "丙")])
    assert len(W.newer_rulings(e, st, 12, T0)) == 1                   # 判了图形，产物还放行着字：没吃进
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:3", fig, ts=NEW)], [_rec("3:12:1:3", False, None)])
    assert W.newer_rulings(e, st, 12, T0) == []


def test_latest_per_cell_wins(tmp_path, monkeypatch):
    """同格先后两条：只看最新一条（先 AI 内、后人裁丙；产物是丙＝吃进了最新的）。"""
    human = {"v": "confirm", "shape": "丙", "level": "human"}
    evs = [_ev("3:12:1:13b", _AI_NEI, ts=NEW), _ev("3:12:1:13b", human, ts="2026-12-19T23:40:00Z", seq=2)]
    e, st = _eng(tmp_path, monkeypatch, evs, [_rec("3:12:1:13b", True, "丙")])
    assert W.newer_rulings(e, st, 12, T0) == []


def test_no_events_dir_is_silent(tmp_path, monkeypatch):
    e = NS(book=NS(id="3"), store=NS(read_raw=lambda *a: {}), log=lambda m: None)
    monkeypatch.setattr("open_guji_cv.feedback.events.EventLog", lambda *a, **k: EventLog(tmp_path / "nope"))
    assert W.newer_rulings(e, NS(spec=NS(id="char_decide")), 12, T0) == []


def test_engine_logs_warning_and_counts_but_does_not_stale(tmp_path, monkeypatch):
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:13b", _AI_NEI, ts=NEW)], [_rec("3:12:1:13b", True, "丙")])
    lines: list[str] = []
    e.log = lines.append
    rep = RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12])
    Engine._warn_skipped(e, st, 12, NS(ts=T0), rep)
    assert rep.stale_rulings == 1 and rep.to_dict()["stale_rulings"] == 1
    assert lines[0].lstrip().startswith("⚠ [stale_rulings] char_decide p12:") and rep.to_dict()["stale_ruling_pages"] == {"char_decide": [12]}
    assert "--force" in lines[0] and "3:12:1:13b" in lines[0] and "本机已有" in lines[0]
    # 没裁定／没登记的步：不吭声，报告 dict 不多键
    rep2 = RunReport(book="3", pipeline="p", steps=["x"], pages=[1])
    Engine._warn_skipped(e, NS(spec=NS(id="cell_shrink")), 1, NS(ts=T0), rep2)
    assert rep2.stale_rulings == 0 and "stale_rulings" not in rep2.to_dict()


def test_hook_errors_never_block(tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setitem(stale_hooks._WARN, "char_decide", boom)
    rep = RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12])
    Engine._warn_skipped(NS(log=lambda m: None), NS(spec=NS(id="char_decide")), 12, NS(ts=T0), rep)
    assert rep.stale_rulings == 0


def test_variant_pair_is_not_taken_but_compat_and_codepoints_are(tmp_path, monkeypatch):
    """裁定嵗、产物是歲（异体表认得，却是没吃进）→ 仍报；兼容字折叠相同／本书码位表同一码位 → 不报。"""
    ev = {"v": "confirm", "shape": "嵗", "level": "human"}
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:3", ev, ts=NEW)], [_rec("3:12:1:3", True, "歲")])
    assert len(W.newer_rulings(e, st, 12, T0)) == 1
    # 书配了 codepoints（嵗→歲）：同一码位，不报
    from helpers import make_book
    e.book = make_book("3", codepoints={"嵗": "歲"})
    assert W.newer_rulings(e, st, 12, T0) == []
    e.book = make_book("3")                                    # 没配 codepoints：恒等，仍报
    assert len(W.newer_rulings(e, st, 12, T0)) == 1
    # 兼容字（CJK 兼容表意字 → 统一汉字）折叠相同
    assert W._same_char("\uf900", "豈") or W._same_char("\u2f00", "一")


def test_unjudged_only_still_reports_one_line(tmp_path, monkeypatch):
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:2:5", _AI_NEI, ts=NEW)], [_rec("3:12:1:13b", True, "丙")])
    lines: list[str] = []
    e.log = lines.append
    rep = RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12])
    Engine._warn_skipped(e, st, 12, NS(ts=T0), rep)
    d = rep.to_dict()
    assert rep.stale_rulings == 0 and d["stale_rulings_unjudged"] == 1 and "stale_rulings" not in d
    assert "另有 1 条" in lines[0] and "未判" in lines[0] and lines[0].lstrip().startswith("⚠ [stale_rulings]")


def test_hook_error_is_logged_once(tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setitem(stale_hooks._WARN, "char_decide", boom)
    lines: list[str] = []
    e = NS(log=lines.append)
    rep = RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12, 13])
    for pg in (12, 13):
        Engine._warn_skipped(e, NS(spec=NS(id="char_decide")), pg, NS(ts=T0), rep)
    assert len(lines) == 1 and "读裁定失败" in lines[0] and "RuntimeError" in lines[0]


def test_event_read_failure_logged(tmp_path, monkeypatch, caplog):
    def boom(*a, **k):
        raise OSError("bad")
    monkeypatch.setattr("open_guji_cv.feedback.events.EventLog", boom)
    e = NS(book=NS(id="3"), store=NS(read_raw=lambda *a: {}))
    with caplog.at_level("WARNING"):
        assert W.newer_rulings(e, NS(spec=NS(id="char_decide")), 12, T0) == []
        W.newer_rulings(e, NS(spec=NS(id="char_decide")), 13, T0)
    assert sum("读裁定失败" in r.message for r in caplog.records) == 1       # 缓存住空表：一册只打一次


def test_log_wording_is_interface(tmp_path, monkeypatch, caplog):
    """manager（GM2）按这几段原文解析日志行：改文案前要先通知 GM2。"""
    import re
    e, st = _eng(tmp_path, monkeypatch, [_ev("3:12:1:13b", _AI_NEI, ts=NEW), _ev("3:12:2:5", _AI_NEI, ts=NEW, seq=2)],
                 [_rec("3:12:1:13b", True, "丙")])
    lines: list[str] = []
    e.log = lines.append
    Engine._warn_skipped(e, st, 12, NS(ts=T0), RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12]))
    assert re.match(r"^  ⚠ \[stale_rulings\] char_decide p12: ", lines[0])
    assert "条晚于这页产物的定字裁定没进产物" in lines[0] and "；另有 1 条晚于产物的裁定格号对不上（重切或按 u 绑），未判" in lines[0]
    assert "要吃进请 --force" in lines[0]
    # 读失败（引擎层）
    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setitem(stale_hooks._WARN, "char_decide", boom)
    out: list[str] = []
    Engine._warn_skipped(NS(log=out.append), NS(spec=NS(id="char_decide")), 12, NS(ts=T0),
                         RunReport(book="3", pipeline="p", steps=["char_decide"], pages=[12]))
    assert out == ["  ⚠ [stale_rulings] 读裁定失败，本册警告不可用：RuntimeError"]
    # 读失败（事件层）
    monkeypatch.setattr("open_guji_cv.feedback.events.EventLog", lambda *a, **k: (_ for _ in ()).throw(OSError("bad")))
    with caplog.at_level("WARNING"):
        W.newer_rulings(NS(book=NS(id="3"), store=NS(read_raw=lambda *a: {})), NS(spec=NS(id="char_decide")), 12, T0)
    assert any(r.message == "[stale_rulings] 读裁定失败，本册警告不可用：OSError" for r in caplog.records)
