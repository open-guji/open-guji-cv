# -*- coding: utf-8 -*-
"""PATCH E 接线单测：RevGate u 档读口/写口、bindings 位置核对分级闸、_ruling_pos.json → decide_stats.to_tvq 端到端。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from open_guji_cv.core.event_files import (
    iter_event_dicts,
    iter_event_records,
    revgate_allow_u_enabled,
)
from open_guji_cv.errors import BadRequest
from open_guji_cv.eval import decide_stats as ds
from open_guji_cv.feedback import bindings as B
from open_guji_cv.feedback import lookup
from open_guji_cv.feedback.events import EventLog, EventTarget, make_event


def _setup_rev_data(tmp_path: Path):
    books = tmp_path / "books"
    fb = tmp_path / "feedback"
    (books).mkdir()
    (fb / "events").mkdir(parents=True)
    (fb / "uid").mkdir(parents=True)
    (books / "01.yaml").write_text("id: '01'\nsource_rev: 5\n", encoding="utf-8")
    ledger = fb / "uid" / "01.jsonl"
    ledger.write_text(
        json.dumps({"page": 1, "map": {"01:1:1:1": 101, "01:1:1:2": 102, "01:1:1:3": 102}}) + "\n",
        encoding="utf-8",
    )
    return books, fb, ledger


def _make_ev(seq: int, key: str, anchor: dict | None, *, level: str = "human", actor: str = "user",
             by: str = "alice", batch: str = "b", ts: str = "2026-12-25T10:00:00Z"):
    book, pg, col, slot = key.split(":")
    ev = make_event(
        batch,
        seq,
        "confirm",
        EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                    slot=int(slot), anchor=anchor),
        {"v": "confirm", "shape": "甲", "level": level, "by": by, "channel": "console"},
        actor=actor,
        source_format="server",
    )
    ev.ts = ts
    return ev


def _cells(boxes: dict[tuple[int, int], tuple[float, float, float, float]]):
    cols: dict[int, list] = {}
    for (col, slot), (x0, y0, x1, y1) in boxes.items():
        q = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
        cols.setdefault(col, []).append(NS(slot=slot, sub=None, kind="char", quad_page=q))
    return NS(columns=[NS(col=c, cells=cs) for c, cs in cols.items()])


def _run_compute(monkeypatch, evs, cur_boxes, *, umap=None, u_prefer=False):
    cur = _cells(cur_boxes)
    monkeypatch.setattr(
        B, "_cells_versions",
        lambda *a, **k: [("current", B._ts("2026-12-20T00:00:00Z"), float("inf"), cur)],
    )
    return B.compute_page(
        "01", 1, evs,
        store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None,
        backfill={}, umap=umap, u_prefer=u_prefer,
    )


# ── 1. RevGate 读口 u 档与写口永禁 ───────────────────────────────────────

def test_revgate_allow_u_read_on_write_still_rejected(monkeypatch, tmp_path: Path):
    _books, fb, ledger = _setup_rev_data(tmp_path)
    e_ok = _make_ev(1, "01:1:1:1", {"u": 101})                       # 无 source_rev + 唯一 u 同格
    e_wrong_rev = _make_ev(2, "01:1:1:1", {"u": 101, "source_rev": 4})  # 错 source_rev
    e_ambig = _make_ev(3, "01:1:1:2", {"u": 102})                    # u 歧义（两格）
    e_no_u = _make_ev(4, "01:1:1:1", {})                             # 无 u
    (fb / "events" / "b.jsonl").write_text(
        "".join(e.model_dump_json() + "\n" for e in (e_ok, e_wrong_rev, e_ambig, e_no_u)),
        encoding="utf-8",
    )

    log = EventLog(fb)

    # 缺省关
    monkeypatch.delenv("GUJI_REVGATE_ALLOW_U", raising=False)
    assert not revgate_allow_u_enabled()
    assert list(iter_event_dicts(fb / "events")) == []
    assert list(log.read("b")) == []
    assert list(log.iter_all_cached()) == []

    # 开启后：读口仅放行无 source_rev + 唯一 u 同格
    monkeypatch.setenv("GUJI_REVGATE_ALLOW_U", "1")
    assert revgate_allow_u_enabled()
    recs = list(iter_event_records(fb / "events"))
    assert [e["seq"] for _f, e in recs] == [1]
    assert [e.seq for e in log.read("b")] == [1]
    assert [e.seq for e in log.iter_all_cached()] == [1]
    assert log.dropped == {"b": {"01": 3}}

    # 身份账变更 → _gate_cached 缓存键失效重判
    ledger.write_text(
        json.dumps({"page": 1, "map": {"01:1:1:9": 101}}) + "\n",
        encoding="utf-8",
    )
    os.utime(ledger, ns=(ledger.stat().st_atime_ns, ledger.stat().st_mtime_ns + 10**9))
    assert [e.seq for e in log.iter_all_cached()] == []
    assert log.dropped == {"b": {"01": 4}}

    # 写口即便开启 GUJI_REVGATE_ALLOW_U=1 仍显式拒写（allow_u=False）
    with pytest.raises(BadRequest):
        log.append([_make_ev(10, "01:1:1:1", {"u": 101})])
    with pytest.raises(BadRequest):
        log.append([_make_ev(11, "01:1:1:1", {"u": 101, "source_rev": 4})])


# ── 2. bindings 位置核对与分级处置 ───────────────────────────────────────

def test_pos_gate_off_only_annotates(monkeypatch):
    monkeypatch.delenv("GUJI_RULING_POS_GATE", raising=False)
    cur = {(1, 1): (0, 0, 10, 10), (1, 2): (0, 20, 10, 30)}
    evs = [
        _make_ev(1, "01:1:1:1", {"bbox": [0, 0, 10, 10]}, level="human"),     # same
        _make_ev(2, "01:1:1:1", {"bbox": [0, 2, 10, 12]}, level="ai", actor="model", by="claude-ai"),  # drift (iou=0.667 >= IOU_OK=0.6)
        _make_ev(3, "01:1:1:1", {"bbox": [0, 0, 10, 30]}, level="human"),     # split_merge
        _make_ev(4, "01:1:1:1", {"bbox": [0, 0, 10, 10], "u": 101}, level="human"),  # u_prefer mismatch
        _make_ev(5, "01:1:1:1", {"u": 101}, level="human"),                    # u-only, no bbox/fp → none
    ]
    rows = _run_compute(monkeypatch, evs, cur, umap={"01:1:1:2": 101}, u_prefer=True)
    by_seq = {int(r["event"].rsplit("_", 1)[-1]): r for r in rows}

    assert by_seq[1]["pos_status"] == "same" and by_seq[1]["pos_iou"] == 1.0 and by_seq[1]["status"] == "valid"
    assert by_seq[2]["pos_status"] == "drift" and 0.5 <= by_seq[2]["pos_iou"] < 0.85
    # 开关关闭：drift 仍保持原 status="valid"（不改既有判定）
    assert by_seq[2]["status"] == "valid" and "why" not in by_seq[2]
    assert by_seq[3]["pos_status"] == "split_merge" and "warn" not in by_seq[3]
    # u_prefer 下 bc=(1,1) != uc_all=(1,2) → pos_status="mismatch"，关时仍 status="rebound"
    assert by_seq[4]["pos_status"] == "mismatch" and by_seq[4]["status"] == "rebound"
    assert by_seq[4]["warn"] == "rebound_u_mismatch"
    assert by_seq[5]["pos_status"] == "none" and by_seq[5]["pos_iou"] == 0.0 and by_seq[5]["status"] == "rebound"


def test_pos_gate_on_graded_ai_and_human(monkeypatch):
    monkeypatch.setenv("GUJI_RULING_POS_GATE", "1")
    cur = {(1, 1): (0, 0, 10, 10), (1, 2): (0, 20, 10, 30)}
    # drift: [0, 2, 10, 12] vs [0, 0, 10, 10] → IoU = 80/120 = 0.6667 ∈ [0.6, 0.85) → 本身 status="valid"
    e_ai_drift = _make_ev(1, "01:1:1:1", {"bbox": [0, 2, 10, 12]}, level="ai", actor="model", by="claude-ai")
    e_hu_drift = _make_ev(2, "01:1:1:1", {"bbox": [0, 2, 10, 12]}, level="human")
    e_hu_u_mismatch = _make_ev(3, "01:1:1:2", {"bbox": [0, 0, 10, 10], "u": 101}, level="human")
    e_ai_ok = _make_ev(4, "01:1:1:1", {"bbox": [0, 0, 10, 10]}, level="ai", actor="model", by="claude-ai")
    # split_merge on human with status still valid? Use small second cell inside ab
    cur_sm = {(1, 1): (0, 0, 10, 10), (1, 2): (0, 20, 10, 30)}
    e_hu_sm = _make_ev(5, "01:1:1:1", {"bbox": [0, 0, 10, 30]}, level="human")
    # Force human split_merge with valid status via u_prefer matching (1,1) while bbox spans both cells
    e_hu_sm_u = _make_ev(6, "01:1:1:1", {"bbox": [0, 0, 10, 30], "u": 201}, level="human")
    # 康熙 04 旧回填事件：actor="model" 且 payload.level=None（SA17 检出）
    e_model_nolevel = _make_ev(7, "01:1:1:1", {"bbox": [0, 2, 10, 12]}, level=None, actor="model", by="kx-backfill")

    rows = _run_compute(
        monkeypatch,
        [e_ai_drift, e_hu_drift, e_hu_u_mismatch, e_ai_ok, e_hu_sm, e_hu_sm_u, e_model_nolevel],
        cur_sm,
        umap={"01:1:1:2": 101, "01:1:1:1": 201},
        u_prefer=True,
    )
    by_seq = {int(r["event"].rsplit("_", 1)[-1]): r for r in rows}

    # ai + drift → review, why=pos_drift
    assert by_seq[1]["status"] == "review" and by_seq[1]["why"] == "pos_drift"
    # human + drift → 保留 valid, warn=pos_drift
    assert by_seq[2]["status"] == "valid" and by_seq[2]["warn"] == "pos_drift"
    # human + mismatch (u_prefer bc != uc_all) → review, why=pos_mismatch
    assert by_seq[3]["status"] == "review" and by_seq[3]["why"] == "pos_mismatch"
    # ai + same → 仍 valid
    assert by_seq[4]["status"] == "valid" and by_seq[4]["pos_status"] == "same"
    # human + split_merge (u_prefer 落 (1,1) 但框覆盖两格) → 保留 valid, warn=pos_split_merge
    assert by_seq[6]["pos_status"] == "split_merge"
    assert by_seq[6]["status"] == "valid" and by_seq[6]["warn"] == "pos_split_merge"
    # actor="model", level=None + drift → review, why=pos_drift
    assert by_seq[7]["status"] == "review" and by_seq[7]["why"] == "pos_drift"


def test_bindings_sig_tracks_pos_gate(monkeypatch):
    ev = _make_ev(1, "01:1:1:1", {"bbox": [0, 0, 10, 10]})
    monkeypatch.delenv("GUJI_RULING_POS_GATE", raising=False)
    s_off = B._sig([ev])
    monkeypatch.setenv("GUJI_RULING_POS_GATE", "1")
    s_on = B._sig([ev])
    assert "|posgate" not in s_off
    assert "|posgate" in s_on


# ── 3. write_ruling_pos_stats → decide_stats.to_tvq 端到端 ────────────────

def test_write_ruling_pos_stats_to_decide_stats_tvq(monkeypatch, tmp_path: Path):
    evs = [
        _make_ev(1, "01:1:1:1", {"bbox": [0, 0, 10, 10]}),
        _make_ev(2, "01:1:1:2", {"bbox": [0, 0, 10, 10]}),
        _make_ev(3, "01:1:1:3", {"u": 103}),
        _make_ev(4, "01:1:1:4", {"bbox": [0, 0, 10, 10]}),
        _make_ev(5, "01:1:1:5", {"bbox": [0, 0, 10, 10]}),
    ]
    fake_bound = {
        evs[0].id: {"event": evs[0].id, "status": "valid", "bound": "01:1:1:1", "pos_status": "same"},
        evs[1].id: {"event": evs[1].id, "status": "review", "bound": "01:1:1:2", "pos_status": "mismatch"},
        evs[2].id: {"event": evs[2].id, "status": "valid", "bound": "01:1:1:3", "pos_status": "none"},
        evs[3].id: {"event": evs[3].id, "status": "valid", "bound": "01:1:1:4", "pos_status": "split_merge"},
        evs[4].id: {"event": evs[4].id, "status": "review", "bound": "01:1:1:5", "pos_status": "drift", "why": "pos_drift"},
    }
    monkeypatch.setattr(B, "book_bindings", lambda *a, **k: fake_bound)

    class _FakeLog:
        def __init__(self, items):
            self._items = items
            self.root = tmp_path / "fb"
            self.dropped = {}

        def iter_all(self):
            return iter(self._items)

    lookup.RULING_POS_STATS.pop("01", None)
    lookup.human_chars("01", log=_FakeLog(evs), stale={}, bind=True)

    bdir = tmp_path / "01"
    cd = bdir / "char_decide"
    cd.mkdir(parents=True)
    (cd / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "columns": []}}), encoding="utf-8")

    rp_file = lookup.write_ruling_pos_stats(cd, "01")
    assert rp_file.name == "_ruling_pos.json"
    rp = json.loads(rp_file.read_text(encoding="utf-8"))
    assert rp == {
        "book": "01",
        "mismatch_cells": 3,
        "none_cells": 1,
        "detail": {"mismatch": 1, "split_merge": 1, "drift": 1, "total_checked": 5},
    }

    st = ds.decide_stats(bdir)
    assert st[("decide_evidence", "ruling_pos_mismatch_cells")].value == 3
    assert st[("decide_evidence", "ruling_pos_mismatch_cells")].n == 5
    assert st[("decide_evidence", "ruling_pos_mismatch_cells")].detail == rp["detail"]
    assert st[("decide_evidence", "ruling_pos_none_cells")].value == 1
    assert st[("decide_evidence", "ruling_pos_none_cells")].n == 5

    tvq = {x["tag"]: x for x in ds.to_tvq("bk", "01", st, "2026-12-26T00:00:00Z")}
    m = tvq["BOOK.bk.01.DEC.RULING_POS_MISMATCH_CELLS"]
    n = tvq["BOOK.bk.01.DEC.RULING_POS_NONE_CELLS"]
    assert m["value"] == 3 and m["n"] == 5 and m["quality"] == "GOOD"
    assert n["value"] == 1 and n["n"] == 5 and n["quality"] == "GOOD"
