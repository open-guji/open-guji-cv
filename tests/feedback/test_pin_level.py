# -*- coding: utf-8 -*-
"""钉级别 pin_level（CV4 2026-12-22）：human_chars 返回值带 `.levels`，seed_admit_cell 的人裁通道格把它写进 `evidence.pin_level`。
AI 钉与人裁在 channel／provenance 上都记 human（康熙03 12 格「AI文意多数放行」曾被当人裁数），靠这一项分开。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.feedback.events import EventLog, EventTarget
from helpers import make_event_h as make_event
from open_guji_cv.feedback.lookup import PinTexts, human_chars
from open_guji_cv.steps.seed_admit_cell import _pin_level_ev


def _ev(key, payload, *, seq=1, actor="user", ts="2026-12-21T00:00:00Z", book="2"):
    _, pg, col, slot = key.split(":")
    return make_event("b", seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=key, book=book, page=int(pg), col=int(col),
                                  slot=int(slot.rstrip("ab")), anchor=None),
                      payload, actor=actor, source_format="server", ts=ts)


def _run(tmp_path, evs):
    log = EventLog(tmp_path)
    log.append(evs)
    return human_chars("2", log, stale={})


def test_levels_follow_current_pin(tmp_path):
    got = _run(tmp_path, [
        _ev("2:3:1:5", {"v": "confirm", "shape": "二", "level": "human"}, seq=1),
        _ev("2:3:1:6", {"v": "confirm", "shape": "一", "level": "ai"}, seq=2, actor="model"),
    ])
    assert isinstance(got, PinTexts) and got == {"2:3:1:5": "二", "2:3:1:6": "一"}
    assert got.levels == {"2:3:1:5": "human", "2:3:1:6": "ai"}


def test_later_ai_does_not_lower_human_level(tmp_path):
    got = _run(tmp_path, [
        _ev("2:3:1:5", {"v": "confirm", "shape": "二", "level": "human"}, seq=1, ts="2026-12-20T00:00:00Z"),
        _ev("2:3:1:5", {"v": "confirm", "shape": "三", "level": "ai"}, seq=2, actor="model", ts="2026-12-21T00:00:00Z"),
    ])
    assert got == {"2:3:1:5": "二"} and got.levels == {"2:3:1:5": "human"}


def test_pin_level_evidence():
    ht = PinTexts({"v:1:1:1": "二", "v:1:1:2": "三"})
    ht.levels = {"v:1:1:1": "ai", "v:1:1:2": "human"}
    assert _pin_level_ev(ht, "v:1:1:1", "二") == {"pin_level": "ai"}
    assert _pin_level_ev(ht, "v:1:1:2", "三") == {"pin_level": "human"}
    assert _pin_level_ev(ht, "v:1:1:9", None) == {"pin_level": "library"}        # 字只来自字形库的人裁入库记录
    assert _pin_level_ev({}, "v:1:1:1", "二") == {}                               # 读不到级别（GUJI_PIN_LEVELS=0 或没走 human_chars）：不写
