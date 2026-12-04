# -*- coding: utf-8 -*-
"""查账口径与入账口径的 @alt 后缀不一致时，绑定行报 why=ledger_sha_mismatch（只报不改；脉经 2 的 37:1:3，2026-12-03）。"""
from __future__ import annotations

import json

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import EventTarget, make_event
from open_guji_cv.feedback.rulings import UidLedger


def _ev(u, seq=1):
    e = make_event("b", seq, "confirm",
                   EventTarget(step="seed_admit", unit="cell", key="2:37:1:3", book="2", page=37, col=1, slot=3,
                               anchor=None if u is None else {"u": u, "bbox": [0, 0, 10, 10]}),
                   {"v": "confirm", "shape": "兩"}, source_format="server")
    return e


def _ledger(tmp_path, sha):
    (tmp_path / "uid").mkdir(exist_ok=True)
    (tmp_path / "uid" / "2.jsonl").write_text(json.dumps(
        {"v": 1, "book": "2", "page": 37, "cells_sha": sha, "map": {"2:37:1:3": 8723}}) + "\n", encoding="utf-8")
    return UidLedger(tmp_path)


def test_alt_sibling_found_when_only_suffix_differs(tmp_path):
    led = _ledger(tmp_path, "97a74a@alt10+pp")
    assert led.alt_sibling("2", 37, "97a74a+pp") == "97a74a@alt10+pp"
    assert led.alt_sibling("2", 37, "97a74a@alt10+pp") is None       # 精确键就是它自己，没有「另一份」
    assert led.alt_sibling("2", 37, "ffffff+pp") is None             # 不同切分不算
    assert led.alt_sibling("2", 38, "97a74a+pp") is None             # 别的页不算


def test_flag_only_marks_u_events_without_why(tmp_path, monkeypatch):
    _ledger(tmp_path, "97a74a@alt10+pp")
    import open_guji_cv.core.workspace as W
    monkeypatch.setattr(W, "feedback_root", lambda: tmp_path)
    e_u, e_nou = _ev(8723, 1), _ev(None, 2)
    rows = [{"event": e_u.id, "status": "review", "bound": "2:37:1:3"},
            {"event": e_nou.id, "status": "review"},
            {"event": e_u.id, "status": "review", "why": "no_patch"}]
    B._flag_ledger_sha_mismatch("2", 37, [e_u, e_nou], rows, "97a74a+pp")
    assert rows[0]["why"] == "ledger_sha_mismatch" and rows[0]["ledger_sha_sibling"] == "97a74a@alt10+pp"
    assert "why" not in rows[1]
    assert rows[2]["why"] == "no_patch"                              # 已有 why 的不动
    assert rows[0]["status"] == "review" and rows[0]["bound"] == "2:37:1:3"   # 只报不改


def test_flag_noop_without_sibling(tmp_path, monkeypatch):
    _ledger(tmp_path, "aaaa+pp")
    import open_guji_cv.core.workspace as W
    monkeypatch.setattr(W, "feedback_root", lambda: tmp_path)
    e = _ev(8723)
    rows = [{"event": e.id, "status": "review"}]
    B._flag_ledger_sha_mismatch("2", 37, [e], rows, "bbbb+pp")
    assert "why" not in rows[0]
