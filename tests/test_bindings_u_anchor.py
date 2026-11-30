# -*- coding: utf-8 -*-
"""只带 anchor.u、没有框的人裁（冷启动字卡、~u 抄件）按字格身份账绑到现在的格（朱楓林集 1 册 11-29）。"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import EventTarget, make_event


def _ev(key, u, seq=1, ts="2026-11-26T19:57:00Z"):
    _, pg, col, slot = key.split(":")
    e = make_event("b", seq, "confirm",
                   EventTarget(step="seed_admit", unit="cell", key=key, book="1", page=int(pg), col=int(col),
                               slot=int(slot), anchor=None if u is None else {"u": u}),
                   {"v": "confirm", "shape": "宻"}, source_format="server")
    e.ts = ts
    return e


def _cells(boxes):
    cols = {}
    for (col, slot), (x0, y0, x1, y1) in boxes.items():
        q = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
        cols.setdefault(col, []).append(NS(slot=slot, sub=None, kind="char", quad_page=q))
    return NS(columns=[NS(col=c, cells=cs) for c, cs in cols.items()])


def _run(monkeypatch, evs, umap):
    cur = _cells({(4, 1): (0, 0, 100, 100), (4, 2): (0, 100, 100, 200)})
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", B._ts("2026-11-28T00:00:00Z"), float("inf"), cur)])
    kw = dict(store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None, backfill={}, umap=umap)
    return B.compute_page("1", 38, evs, **kw)


def test_u_only_event_binds_by_ledger(monkeypatch):
    r = _run(monkeypatch, [_ev("1:38:4:1", 2131)], {"1:38:4:1": 2131})[0]
    assert (r["status"], r["bound"], r["anchor"]) == ("valid", "1:38:4:1", "u")


def test_u_only_event_rebound_when_cell_moved(monkeypatch):
    r = _run(monkeypatch, [_ev("1:38:4:1", 2131)], {"1:38:4:2": 2131})[0]
    assert (r["status"], r["bound"]) == ("rebound", "1:38:4:2")


def test_u_not_in_ledger_falls_back_unanchored(monkeypatch):
    r = _run(monkeypatch, [_ev("1:38:4:1", 2131)], {"1:38:4:2": 9})[0]
    assert r["status"] != "valid" or r["anchor"] != "u"
    assert r["anchor"] != "u"


def test_page_umap_needs_u_event_and_ledger(monkeypatch, tmp_path):
    (tmp_path / "uid").mkdir()
    (tmp_path / "uid" / "1.jsonl").write_text(json.dumps(
        {"v": 1, "book": "1", "page": 38, "cells_sha": "abc+d", "map": {"1:38:4:1": 2131}}) + "\n", encoding="utf-8")
    import open_guji_cv.core.workspace as W
    monkeypatch.setattr(W, "feedback_root", lambda: tmp_path)
    assert B.page_umap("1", 38, [_ev("1:38:4:1", 2131)], "abc+d") == {"1:38:4:1": 2131}
    assert B.page_umap("1", 38, [_ev("1:38:4:1", None)], "abc+d") == {}
    assert B.page_umap("1", 38, [_ev("1:38:4:1", 2131)], "zzz") == {}
