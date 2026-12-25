# -*- coding: utf-8 -*-
"""同一格既有 AI 钉又有用户 confirm：以用户的为准，不进 `ai_pins`、不会被 AI 钉闸退待审（12-24，康熙 82 格回放）。"""
from __future__ import annotations

import pytest

from helpers import make_event_h as make_event
from open_guji_cv.feedback.events import EventLog, EventTarget
from open_guji_cv.feedback.lookup import human_chars

K = "vol01:4:1:3"


def _ev(shape, level, day, batch):
    return make_event(batch, day, "confirm", EventTarget(step="seed_admit", unit="cell", key=K, book="vol01", page=4, col=1, slot=3),
                      {"v": "confirm", "shape": shape, "level": level}, ts=f"2026-12-{day:02d}T00:00:00Z", source_format="server")


@pytest.mark.parametrize("human_day,ai_day", [(18, 22), (22, 18)])
def test_user_confirm_beats_ai_pin(tmp_path, human_day, ai_day):
    log = EventLog(tmp_path)
    log.append([_ev("冝", "human", human_day, "web"), _ev("宜", "ai", ai_day, "kx-ai")])
    out = human_chars("vol01", log)
    assert out == {K: "冝"}
    assert K not in out.ai_pins
