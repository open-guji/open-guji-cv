# -*- coding: utf-8 -*-
"""无框无 u 的 AI 钉不拿图兜底、补过 `~u` 的原件不再套（CV0 2026-12-23，全上古文 001–003 认错格）。

这类钉只有旧格号：重切后同号现格常是邻字，「图像还像」误判通过。人裁（含会员票）不受影响。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import EventTarget, u_shadowed_ids
from open_guji_cv.feedback.lookup import human_chars
from open_guji_cv.feedback.events import EventLog
from helpers import make_event_h as make_event


def _cells(boxes):
    cols = {}
    for (col, slot), (x0, y0, x1, y1) in boxes.items():
        q = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
        cols.setdefault(col, []).append(NS(slot=slot, sub=None, kind="char", quad_page=q))
    return NS(columns=[NS(col=c, cells=cs) for c, cs in cols.items()])


def _ev(payload, *, seq=1, actor="user", u=None, ts="2026-09-10T00:00:00Z", eid=None):
    e = make_event("b", seq, "confirm",
                   EventTarget(step="seed_admit", unit="cell", key="v:1:1:5", book="v", page=1, col=1, slot=5,
                               anchor=None if u is None else {"u": u}),
                   {"v": "confirm", "shape": "甲", **payload}, actor=actor, ts=ts)
    if eid:
        e.id = eid
    return e


AI = {"level": "ai"}
HUMAN = {"level": "human"}
MEMBER = {"level": "human", "by": "member:x", "channel": "web_vote"}


def _run(monkeypatch, ev, *, umap=None, sim=0.99):
    cur = _cells({(1, 5): (0, 400, 100, 500)})
    monkeypatch.setattr(B, "_cells_versions",
                        lambda *a, **k: [("current", B._ts("2026-09-25T00:00:00Z"), float("inf"), cur)])
    monkeypatch.setattr(B, "_similar", lambda *a, **k: sim)
    monkeypatch.setattr(B, "_legacy_anchor", lambda *a, **k: {"source": "backfill", "content_png": b"x"})
    cache = NS(get=lambda *a, **k: None)
    return B.compute_page("v", 1, [ev], store=object(), cache=cache, glyph_db=None, umap=umap)[0]


def test_ai_pin_without_u_or_box_goes_pending(monkeypatch):
    r = _run(monkeypatch, _ev(AI, actor="model"))
    assert r["bound"] is None and r["status"] == "unanchored" and r["why"] == "ai_no_image"
    assert B.usable(r) is None


@pytest.mark.parametrize("payload", [HUMAN, {}, MEMBER])
def test_user_rulings_still_use_image_fallback(monkeypatch, payload):
    r = _run(monkeypatch, _ev(payload))
    assert r["bound"] == "v:1:1:5" and r["status"] == "valid"


def test_ai_pin_made_after_current_cut_keeps_cell_number(monkeypatch):
    r = _run(monkeypatch, _ev(AI, actor="model", ts="2026-09-26T00:00:00Z"))
    assert r["bound"] == "v:1:1:5"


def test_u_copy_with_unresolvable_u_does_not_use_image(monkeypatch):
    """账里查不到它的 u（格被并掉／删掉）：同样不许按旧格号比图。"""
    r = _run(monkeypatch, _ev(AI, actor="model", u=9, eid="evt_b_1~u"), umap={"v:1:1:5": 7})
    assert r["bound"] is None
    # 本来就带 u 写的 AI 钉照旧
    assert _run(monkeypatch, _ev(AI, actor="model", u=9), umap={"v:1:1:5": 7})["bound"] == "v:1:1:5"


def test_u_shadowed_only_boxless_ai_originals():
    ai = _ev(AI, actor="model", eid="a")
    hu = _ev(HUMAN, eid="h")
    boxed = _ev(AI, actor="model", eid="x")
    boxed.target.anchor = {"bbox": [0, 0, 1, 1]}
    copies = [_ev(AI, actor="model", u=7, eid=f"{i}~u") for i in ("a", "h", "x")]
    assert u_shadowed_ids([ai, hu, boxed, *copies]) == {"a"}
    assert u_shadowed_ids([ai]) == set()


def test_human_chars_skips_original_of_u_copy(tmp_path):
    """按原号直读（bind=False）时，补过 ~u 的 AI 原件也不再取字；抄件照常。"""
    log = EventLog(tmp_path)
    orig = _ev(AI, actor="model", eid="evt_b_1")
    copy = _ev({**AI, "shape": "乙"}, actor="model", u=7, eid="evt_b_1~u")
    copy.target.key, copy.target.slot, copy.batch = "v:1:1:6", 6, "b~u"
    log.append([orig, copy])
    assert dict(human_chars("v", log=log, bind=False)) == {"v:1:1:6": "乙"}


def test_u_copy_on_page_without_ledger_goes_pending(monkeypatch):
    """开着按 u 认、本页没账（`{}`）：也不拿图认；没开按 u 认（`None`）照旧。"""
    assert _run(monkeypatch, _ev(AI, actor="model", u=9, eid="evt_b_1~u"), umap={})["bound"] is None
    assert _run(monkeypatch, _ev(AI, actor="model", u=9, eid="evt_b_1~u"))["bound"] == "v:1:1:5"


def test_user_ruling_with_unresolvable_u_unchanged(monkeypatch):
    assert _run(monkeypatch, _ev(HUMAN, u=9), umap={"v:1:1:5": 7})["bound"] == "v:1:1:5"
