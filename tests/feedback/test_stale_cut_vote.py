# -*- coding: utf-8 -*-
"""切分类旧票（`v=seg_defect` 带字）过期不认字（`feedback/stale_cut.py`，CV0 2026-12-28，殿本 28:6:8:6）。"""
from __future__ import annotations

import json

from helpers import make_event_h as make_event

from open_guji_cv.feedback.events import EventLog, EventTarget
from open_guji_cv.feedback.lookup import human_chars

_CUT = {"v": "seg_defect", "shape": "馭", "level": "human", "u": 7}
_AI = {"v": "confirm", "shape": "乎", "level": "ai", "channel": "llm", "u": 7}
KEY = "2:3:1:5"


def _ev(payload, *, seq=1, actor="user", ts="2026-12-27T09:00:00Z"):
    return make_event("b", seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=KEY, book="2", page=3, col=1, slot=5),
                      payload, actor=actor, source_format="server", ts=ts)


#: 同页没动过的邻格：账行里有它们，才认得出两行是同一张图（账框是 `[x, y, w, h]`）
_STILL = {f"2:3:2:{i}": [500, 200 * i, 190, 180] for i in range(1, 7)}


def _run(tmp_path, evs, ledger=()):
    log = EventLog(tmp_path)
    log.append(evs)
    if ledger:
        (tmp_path / "uid").mkdir(exist_ok=True)
        (tmp_path / "uid" / "2.jsonl").write_text(
            "".join(json.dumps({"v": 1, "book": "2", "page": 3, "cells_sha": f"s{i}", "ts": ts,
                                "map": {KEY: 7, **{k: 100 + j for j, k in enumerate(_STILL)}},
                                "boxes": {KEY: box, **_STILL}}) + "\n" for i, (ts, box) in enumerate(ledger)),
            encoding="utf-8")
    stale: dict = {}
    return human_chars("2", log, stale={}, stale_cut=stale, by_u="prefer"), stale


BEFORE = ("2026-12-01T00:00:00Z", [0, 0, 100, 100])
MOVED = ("2026-12-28T00:00:00Z", [0, 90, 100, 100])


def test_later_ai_record_without_recut_holds_cell(tmp_path):
    ai = _ev(_AI, seq=2, actor="model", ts="2026-12-28T08:00:00Z")
    got, stale = _run(tmp_path, [_ev(_CUT), ai])
    assert got == {} and stale[KEY]["hold"]            # AI 不盖用户点过的票：旧字、AI 字都不出


def test_later_ai_record_with_recut_takes_effect(tmp_path):
    ai = _ev(_AI, seq=2, actor="model", ts="2026-12-28T08:00:00Z")
    got, stale = _run(tmp_path, [_ev(_CUT), ai], ledger=[BEFORE, MOVED])
    assert got == {KEY: "乎"} and stale == {}


def test_later_human_record_takes_effect(tmp_path):
    h = _ev({**_AI, "level": "human"}, seq=2, ts="2026-12-28T08:00:00Z")
    got, stale = _run(tmp_path, [_ev(_CUT), h])
    assert got == {KEY: "乎"} and stale == {}


def test_recut_in_ledger_drops_vote(tmp_path):
    got, stale = _run(tmp_path, [_ev(_CUT)], ledger=[BEFORE, MOVED])
    assert got == {} and stale[KEY]["why"] == "recut" and stale[KEY]["shape"] == "馭"


def test_unknown_recut_time_keeps_vote(tmp_path):
    got, stale = _run(tmp_path, [_ev(_CUT)], ledger=[MOVED])   # 账里没有投票前的记录
    assert got == {KEY: "馭"} and stale == {}


def test_same_box_keeps_vote(tmp_path):
    got, stale = _run(tmp_path, [_ev(_CUT)], ledger=[BEFORE, ("2026-12-28T00:00:00Z", [1, 1, 101, 101])])
    assert got == {KEY: "馭"} and stale == {}


def test_later_record_with_same_char_keeps_vote(tmp_path):
    ai = _ev({**_AI, "shape": "馭"}, seq=2, actor="model", ts="2026-12-28T08:00:00Z")
    got, stale = _run(tmp_path, [_ev(_CUT), ai])
    assert got == {KEY: "馭"} and stale == {}


def test_plain_confirm_not_affected(tmp_path):
    ai = _ev(_AI, seq=2, actor="model", ts="2026-12-28T08:00:00Z")
    got, stale = _run(tmp_path, [_ev({**_CUT, "v": "confirm"}), ai], ledger=[BEFORE, MOVED])
    assert got == {KEY: "馭"} and stale == {}


def test_stale_vote_demotes_machine_admit():
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_lanes import _ai_veto_pass
    rec = NS(id=KEY, admit=True, char="馭", channel="match_margin", provenance="lib", evidence={}, doubts=[])
    ctx = NS(log=lambda *_a, **_k: None)
    n = _ai_veto_pass(ctx, 3, [NS(chars=[rec])], {KEY: {"stale_cut": True, "why": "recut", "shape": "馭"}})
    assert n == 1 and not rec.admit and rec.doubts == ["seg_defect"]
    assert rec.evidence["stale_cut_vote"]["why"] == "recut" and "ai_not_a_char" not in rec.evidence


def test_recut_reads_boxes_as_xywh(tmp_path):
    """账框是 `[x, y, w, h]`：页中部的格（x 大于 w）也要比得出来，别当坏框丢掉。"""
    got, stale = _run(tmp_path, [_ev(_CUT)], ledger=[("2026-12-01T00:00:00Z", [1200, 700, 190, 180]),
                                                     ("2026-12-28T00:00:00Z", [1200, 790, 190, 180])])
    assert got == {} and stale[KEY]["why"] == "recut"


def test_swapped_page_image_is_not_a_recut(tmp_path):
    """换过页图（整页框都挪了）：两份框不能比，查不到重切，照旧认票。"""
    shifted = {k: [b[0] - 120, b[1] - 260, b[2], b[3]] for k, b in _STILL.items()}
    got, stale = _run(tmp_path, [_ev(_CUT)], ledger=[BEFORE])
    f = tmp_path / "uid" / "2.jsonl"
    f.write_text(f.read_text(encoding="utf-8") + json.dumps(
        {"v": 1, "book": "2", "page": 3, "cells_sha": "s9", "ts": "2026-12-28T00:00:00Z",
         "map": {KEY: 7, **{k: 100 + j for j, k in enumerate(_STILL)}},
         "boxes": {KEY: [900, 640, 100, 100], **shifted}}) + "\n", encoding="utf-8")
    stale.clear()
    got = human_chars("2", EventLog(tmp_path), stale={}, stale_cut=stale, by_u="prefer")
    assert got == {KEY: "馭"} and stale == {}
