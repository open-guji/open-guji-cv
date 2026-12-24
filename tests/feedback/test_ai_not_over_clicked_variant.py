# -*- coding: utf-8 -*-
"""后来的 AI 钉不能把用户点过的字（含冷启动字卡种子）改成同义异体另一形（12-24，GUJI-869）。"""
from __future__ import annotations

from helpers import make_event_h as make_event
from open_guji_cv.feedback.events import EventLog, EventTarget
from open_guji_cv.feedback.lookup import human_chars

K = "vol01:4:1:3"


def _ev(shape: str, ts: str, **extra):
    return make_event("b", int(ts[8:10]), "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=K, book="vol01", page=4, col=1, slot=3),
                      {"v": "confirm", "shape": shape, **extra}, ts=ts, source_format="server")


def _card(shape: str, ts: str = "2026-11-26T00:00:00Z"):
    return _ev(shape, ts, level="human", source="cold_start_char_card")


def _ai(shape: str, ts: str = "2026-12-09T00:00:00Z"):
    return _ev(shape, ts, level="ai")


def _run(tmp_path, *evs):
    log = EventLog(tmp_path)
    log.append(list(evs))
    seeds: dict = {}
    return human_chars("vol01", log, seeds=seeds), seeds


def test_ai_variant_does_not_override_card_click(tmp_path):
    out, seeds = _run(tmp_path, _card("㫖"), _ai("旨"))
    assert out == {K: "㫖"}
    assert seeds[K]["char"] == "㫖"


def test_ai_pure_variant_edge_does_not_override(tmp_path):
    out, _ = _run(tmp_path, _card("関"), _ai("關"))
    assert out == {K: "関"}


def test_ai_different_char_still_overrides_card_click(tmp_path):
    out, seeds = _run(tmp_path, _card("大"), _ai("太"))
    assert out == {K: "太"} and seeds == {}


def test_wenyi_pair_is_not_a_variant(tmp_path):
    out, _ = _run(tmp_path, _card("已"), _ai("巳"))
    assert out == {K: "巳"}


def test_codepoint_table_unification_lets_ai_write_the_canonical_form(tmp_path, monkeypatch):
    from open_guji_cv.feedback import lookup
    monkeypatch.setattr(lookup, "_codepoint_canon", lambda book: (lambda c: {"㫖": "旨"}.get(c, c)))
    out, _ = _run(tmp_path, _card("㫖"), _ai("旨"))
    assert out == {K: "旨"}


def test_later_human_ruling_still_wins(tmp_path):
    out, _ = _run(tmp_path, _card("㫖"), _ai("旨"), _ev("旨", "2026-12-20T00:00:00Z", level="human"))
    assert out == {K: "旨"}


def test_user_confirmed_unify_batch_still_applies(tmp_path):
    unify = make_event("SJ-歸一-1127", 1, "confirm",
                       EventTarget(step="seed_admit", unit="cell", key=K, book="vol01", page=4, col=1, slot=3),
                       {"v": "confirm", "shape": "歲", "level": "ai"}, ts="2026-11-27T00:00:00Z", source_format="server")
    out, _ = _run(tmp_path, _card("歳", "2026-11-20T00:00:00Z"), unify)
    assert out == {K: "歲"}
