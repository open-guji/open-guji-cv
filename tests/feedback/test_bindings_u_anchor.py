# -*- coding: utf-8 -*-
"""只带 anchor.u、没有框的人裁（冷启动字卡、~u 抄件）按字格身份账绑到现在的格（朱楓林集 1 册 11-29）。"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import EventTarget, make_event
from helpers import make_event_h as make_event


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


# ── u 优先（human_u_prefer）与 rebound_u_mismatch（脉经 1:11:12:4 例，2026-11-30）──────────

def _ev_box(key, u, bbox, seq=1):
    e = _ev(key, u, seq)
    e.target.anchor = {"u": u, "bbox": bbox}
    return e


def _run2(monkeypatch, evs, umap, prefer):
    cur = _cells({(4, 1): (0, 0, 100, 100), (4, 2): (0, 100, 100, 200)})
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", B._ts("2026-11-28T00:00:00Z"), float("inf"), cur)])
    kw = dict(store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None, backfill={}, umap=umap, u_prefer=prefer)
    return B.compute_page("1", 38, evs, **kw)


# 事件目标 4:2、u=971 在账里是 4:2；框却落在 4:1（包与 book-text 格号不一致的情形）
_BOX_ON_1 = [0, 0, 100, 100]


def test_prefer_u_over_box(monkeypatch):
    # GUJI_RULING_POS_GATE 缺省开时，u 与框落格不一致会被升为 review/pos_mismatch（见 test_patch_e_wiring.py）；
    # 此处显式关掉位置闸，验证 u_prefer 本身「框偏时仍选 u 并写 warn」的退路语义。
    monkeypatch.setenv("GUJI_RULING_POS_GATE", "0")
    r = _run2(monkeypatch, [_ev_box("1:38:4:2", 971, _BOX_ON_1)], {"1:38:4:2": 971, "1:38:4:1": 969}, True)[0]
    assert (r["status"], r["bound"], r["anchor"]) == ("valid", "1:38:4:2", "u")
    assert r["box_bound"] == "1:38:4:1" and r["warn"] == "rebound_u_mismatch"
    monkeypatch.delenv("GUJI_RULING_POS_GATE", raising=False)
    r_on = _run2(monkeypatch, [_ev_box("1:38:4:2", 971, _BOX_ON_1)], {"1:38:4:2": 971, "1:38:4:1": 969}, True)[0]
    assert (r_on["status"], r_on["why"], r_on["pos_status"]) == ("review", "pos_mismatch", "mismatch")


def test_off_binds_by_box_and_only_warns(monkeypatch):
    r = _run2(monkeypatch, [_ev_box("1:38:4:2", 971, _BOX_ON_1)], {"1:38:4:2": 971, "1:38:4:1": 969}, False)[0]
    assert r["bound"] == "1:38:4:1" and r["status"] == "rebound"      # 照旧按框
    assert r["warn"] == "rebound_u_mismatch" and r["u_bound"] == "1:38:4:2"


def test_no_umap_unchanged(monkeypatch):
    r = _run2(monkeypatch, [_ev_box("1:38:4:2", 971, _BOX_ON_1)], {}, True)[0]
    assert r["bound"] == "1:38:4:1" and "warn" not in r and "u_bound" not in r


def test_prefer_u_not_in_ledger_falls_back_to_box(monkeypatch):
    r = _run2(monkeypatch, [_ev_box("1:38:4:2", 971, _BOX_ON_1)], {"1:38:4:1": 969}, True)[0]
    assert r["bound"] == "1:38:4:1" and r["anchor"] != "u"


def test_prefer_agree_no_warn(monkeypatch):
    r = _run2(monkeypatch, [_ev_box("1:38:4:1", 969, _BOX_ON_1)], {"1:38:4:1": 969}, True)[0]
    assert (r["status"], r["bound"]) == ("valid", "1:38:4:1") and "warn" not in r


# ── 换图补锚（source="shift:revs"，三史换图 12-23）──────────

#: `guji uid anchor-shift`（manager ed7aa824，`uid/anchor_shift.plan`）对一条事件的**真实输出行**，逐字照抄：
#: 旧框 [0,100,100,200]，页 38 平移 (0,-100)，新页表 rev 4。改 manager 写法时这里要跟着换。
_REAL_SHIFT_ROW = {"event": "EV", "key": "1:38:4:1", "ts": "2026-11-26T19:57:00Z", "shape": "宻",
                   "anchor": {"v": 1, "space": "raw_page_px@top-right", "bbox": [0.0, 0.0, 100.0, 100.0],
                              "source": "shift:revs", "source_rev": 4},
                   "evidence": {"method": "shift", "from_bbox": [0.0, 100.0, 100.0, 200.0], "dx": 0, "dy": -100,
                                "from_rev": 1, "u": 2131, "cell": "1:38:4:1", "iou": 1.0}}


def _run3(monkeypatch, tmp_path, evs, umap, rows, page_rev, prefer=True):
    """写补锚档 → 重算绑定（`compute_page` 自己读档）。`page_rev`：现行产物所依页表版本。"""
    (tmp_path / "anchors").mkdir(exist_ok=True)
    (tmp_path / "anchors" / "1.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    import open_guji_cv.core.workspace as W
    monkeypatch.setattr(W, "feedback_root", lambda: tmp_path)
    cur = _cells({(4, 1): (0, 0, 100, 100), (4, 2): (0, 100, 100, 200)})
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", B._ts("2026-11-28T00:00:00Z"), float("inf"), cur)])
    return B.compute_page("1", 38, evs, store=NS(source_rev=lambda book: page_rev),
                          cache=NS(get=lambda *a, **k: None), glyph_db=None, umap=umap, u_prefer=prefer)


def _pin(key, u, bbox, seq=1):
    e = _ev_box(key, u, bbox, seq)
    e.payload.update({"level": "ai"})
    e.actor = "model"
    return e


def _row(e, bbox=None):
    r = json.loads(json.dumps(_REAL_SHIFT_ROW))
    r["event"] = e.id
    if bbox is not None:
        r["anchor"]["bbox"] = bbox
    return r


def test_shift_patch_real_row_binds_right_cell(monkeypatch, tmp_path):
    """旧图框落到邻格（4:2），写补锚（manager 真实写法）后重算 → 绑回 4:1；没补锚时绑错。"""
    e = _pin("1:38:4:1", 2131, [0, 100, 100, 200])
    before = _run3(monkeypatch, tmp_path, [e], {"1:38:4:1": 2131}, [], 4)[0]
    assert before["bound"] == "1:38:4:2"
    r = _run3(monkeypatch, tmp_path, [e], {"1:38:4:1": 2131}, [_row(e)], 4)[0]
    assert (r["status"], r["bound"], r["anchor"]) == ("valid", "1:38:4:1", "shift:revs")


def test_shift_patch_ignored_unless_page_rev_matches(monkeypatch, tmp_path):
    """现行页表 rev 与锚里 source_rev 不同、或产物没带来历 → 补锚当没有，照旧按事件自带框。"""
    e = _pin("1:38:4:1", 2131, [0, 100, 100, 200])
    for rev in (3, 5, None):
        r = _run3(monkeypatch, tmp_path, [e], {"1:38:4:1": 2131}, [_row(e)], rev)[0]
        assert r["bound"] == "1:38:4:2" and r["anchor"] != "shift:revs", rev


def test_shift_patch_disagrees_with_u_goes_to_review(monkeypatch, tmp_path):
    for make in (_pin, _ev_box):              # AI 钉（按框）与人裁（按 u）都要退待审
        e = make("1:38:4:1", 2131, [0, 0, 100, 100])
        r = _run3(monkeypatch, tmp_path, [e], {"1:38:4:1": 2131}, [_row(e, [0, 100, 100, 200])], 4)[0]
        assert (r["status"], r["why"], r["warn"], r["u_bound"]) == ("review", "shift_u_mismatch", "rebound_u_mismatch", "1:38:4:1")
        assert B.usable(r) is None
