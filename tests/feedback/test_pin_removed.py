# -*- coding: utf-8 -*-
"""删钉垫片 `pin_removed`（GM4 方案第九节，2026-11-26）：pin_state 最后为 removed 的钉，其答案事件 cv 不再当钉用。自造数据。"""
from __future__ import annotations

import json

import open_guji_cv.feedback.events as events
import open_guji_cv.feedback.lookup as lookup
from open_guji_cv.feedback.bindings import _verdict_events, removed_pin_events
from open_guji_cv.feedback.events import Event, EventLog, EventTarget as Target

BOOK = "tbook"


def _ev(i, slot, ch, ts="2026-10-01T00:00:00Z"):
    return Event(id=f"e{i}", batch="b", seq=i, ts=ts, kind="confirm",
                 target=Target(step="seed_admit", unit="cell", key=f"{BOOK}:1:1:{slot}"),
                 payload={"v": "confirm", "shape": ch, "level": "human"})


def _state(root, rows):
    d = root / "pins"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{BOOK}.state.jsonl", "a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _pl(pin, v, evs, at):
    return {"id": f"ps-{pin}-{at}", "batch": "pins", "ts": at,
            "payload": {"v": v, "pin_id": pin, "book": BOOK, "events": evs, "reason": "human_correction",
                        "level": "human", "at": at, "by": "t"}}


def test_no_state_file_is_empty(tmp_path):
    assert removed_pin_events(tmp_path) == frozenset()


def test_last_state_wins(tmp_path):
    _state(tmp_path, [_pl("p1", "removed", ["e1"], "2026-11-26T01:00:00Z"),
                      _pl("p2", "removed", ["e2", "e3"], "2026-11-26T01:00:00Z"),
                      _pl("p2", "reactivated", [], "2026-11-26T02:00:00Z"),
                      _pl("p4", "expired", ["e4"], "2026-11-26T01:00:00Z")])
    assert removed_pin_events(tmp_path) == {"e1"}
    _state(tmp_path, [_pl("p1", "reactivated", [], "2026-11-26T03:00:00Z")])     # 文件变了，缓存跟着变
    assert removed_pin_events(tmp_path) == frozenset()


def test_removed_events_dropped_from_human_chars_and_bindings(tmp_path, monkeypatch):
    log = EventLog(tmp_path)
    evs = [_ev(1, 1, "火"), _ev(2, 2, "土"), _ev(3, 2, "金", ts="2026-10-02T00:00:00Z")]
    monkeypatch.setattr(events, "iter_events_readonly", lambda _log: evs)
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {f"{BOOK}:1:1:1": "火", f"{BOOK}:1:1:2": "金"}
    # 删掉 e3（同格后到的那条）：e2 重新顶上；删掉 e1：那格不再有人裁
    _state(tmp_path, [_pl("pin-x-char-1", "removed", ["e1"], "2026-11-26T01:00:00Z"),
                      _pl("pin-x-char-2", "removed", ["e3"], "2026-11-26T01:00:00Z")])
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {f"{BOOK}:1:1:2": "土"}
    assert [e.id for e in _verdict_events(BOOK, log, evs)[1]] == ["e2"]


def _ev_lv(i, slot, ch, ts, level, **extra):
    e = _ev(i, slot, ch, ts=ts)
    e.payload = {**e.payload, "level": level, **extra}
    return e


def test_levels_human_over_later_ai(tmp_path, monkeypatch):
    """缺省开：后写的 AI 不压人裁（除非 override_human／放行批次）；GUJI_PIN_LEVELS=0 退回后到覆盖。"""
    log = EventLog(tmp_path)
    evs = [_ev_lv(1, 1, "道", "2026-10-01T00:00:00Z", "human"),
           _ev_lv(2, 1, "導", "2026-10-02T00:00:00Z", "ai"),
           _ev_lv(3, 2, "火", "2026-10-01T00:00:00Z", "ai"),
           _ev_lv(4, 2, "炎", "2026-10-02T00:00:00Z", "human"),
           _ev_lv(5, 3, "甲", "2026-10-01T00:00:00Z", "human"),
           _ev_lv(6, 3, "乙", "2026-10-02T00:00:00Z", "ai", override_human=True),
           _ev_lv(7, 4, "子", "2026-10-01T00:00:00Z", "ai"),
           _ev_lv(8, 4, "丑", "2026-10-02T00:00:00Z", "ai")]
    monkeypatch.setattr(events, "iter_events_readonly", lambda _log: evs)
    k = lambda n: f"{BOOK}:1:1:{n}"
    monkeypatch.delenv("GUJI_PIN_LEVELS", raising=False)
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {k(1): "道", k(2): "炎", k(3): "乙", k(4): "丑"}
    monkeypatch.setenv("GUJI_PIN_LEVELS", "0")
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {k(1): "導", k(2): "炎", k(3): "乙", k(4): "丑"}


def test_levels_override_batches(tmp_path, monkeypatch):
    """有意改正旧人裁的批次（复审、归一、改锚）放行；别的 AI 批次（ai-release）不放行。"""
    log = EventLog(tmp_path)
    def mk(i, slot, ch, ts, level, batch):
        e = _ev_lv(i, slot, ch, ts, level)
        e.batch = batch
        return e
    evs = [mk(1, 1, "衎", "2026-10-01T00:00:00Z", "human", "H-l2w"), mk(2, 1, "衍", "2026-10-02T00:00:00Z", "ai", "confirm-recheck-1128"),
           mk(3, 2, "寳", "2026-10-01T00:00:00Z", "human", "H-cold"), mk(4, 2, "寶", "2026-10-02T00:00:00Z", "ai", "r65-diff~r"),
           mk(5, 3, "別", "2026-10-01T00:00:00Z", "human", "vol02-jiazhu"), mk(6, 3, "别", "2026-10-02T00:00:00Z", "ai", "vol02-codepoint-unify-20260927"),
           mk(7, 4, "關", "2026-10-01T00:00:00Z", "human", "SJ-x"), mk(8, 4, "闗", "2026-10-02T00:00:00Z", "ai", "SJ-ai-release-1127")]
    monkeypatch.setattr(events, "iter_events_readonly", lambda _log: evs)
    monkeypatch.delenv("GUJI_PIN_LEVELS", raising=False)
    k = lambda n: f"{BOOK}:1:1:{n}"
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {k(1): "衍", k(2): "寶", k(3): "别", k(4): "關"}


def test_human_chars_skips_u_void_events(tmp_path, monkeypatch):
    """u 收口作废记档（lists/u_void）里的事件原件不删，但 human_chars 不再当钉；u_unvoid 撤销的恢复；u_review 不算作废。"""
    from open_guji_cv.feedback import bindings
    log = EventLog(tmp_path)
    evs = [_ev(1, 1, "甲"), _ev(2, 2, "乙"), _ev(3, 3, "丙"), _ev(4, 4, "丁")]
    monkeypatch.setattr(events, "iter_events_readonly", lambda _log: evs)
    d = tmp_path / "lists" / "u_void"
    d.mkdir(parents=True)
    rows = [{"kind": "u_void", "stream": "events", "id": "e1"}, {"kind": "u_void", "stream": "events", "id": "e2"},
            {"kind": "u_unvoid", "stream": "events", "id": "e2"}, {"kind": "u_review", "stream": "events", "id": "e3"},
            {"kind": "u_void", "stream": "rulings", "id": "e4"}]
    (d / f"{BOOK}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    bindings._VOID_MEMO.clear()
    k = lambda n: f"{BOOK}:1:1:{n}"
    monkeypatch.delenv("GUJI_VOIDS", raising=False)
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {k(2): "乙", k(3): "丙", k(4): "丁"}
    monkeypatch.setenv("GUJI_VOIDS", "0")
    assert lookup.human_chars(BOOK, log=log, stale={}, bind=False) == {k(1): "甲", k(2): "乙", k(3): "丙", k(4): "丁"}
