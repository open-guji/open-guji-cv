"""人判的裁定（快审页点选、人看图核）写成 actor=user、level=human，不再靠 model 字段认人。"""
from open_guji_cv.feedback.llm_queue import import_answers
from open_guji_cv.feedback.rulings import RulingStore


def _events(root):
    return list(RulingStore(root).log.iter_all(raw=True))


def test_default_is_model_and_marked_ai(tmp_path):
    p = RulingStore(tmp_path).put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="m", cell="vol01:1:1:1")
    assert p["level"] == "ai" and p["by"] == "m"      # 2026-12-01 起模型判的明写 level=ai（评测口径只读 level=ai／machine）
    (e,) = _events(tmp_path)
    assert e.actor == "model" and e.reviewer is None and e.payload["level"] == "ai"


def test_human_by_marks_event_as_human(tmp_path):
    p = RulingStore(tmp_path).put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="quick-page",
                                  cell="vol01:1:1:1", human_by="Sheldon")
    assert p["level"] == "human" and p["by"] == "Sheldon" and p["model"] == "quick-page"
    (e,) = _events(tmp_path)
    assert e.actor == "user" and e.reviewer == "Sheldon" and e.payload["level"] == "human"
    # 读口照旧认得这条裁定
    assert RulingStore(tmp_path).get("O", "ctx-m1", "子", "學而")["char"] == "曰"


def test_import_answers_passes_human_by(tmp_path):
    rows = [{"group": "O", "ver": "ctx-m1", "l": "子", "r": "學而", "char": "曰", "conf": "high", "cells": ["vol01:1:1:1"]}]
    assert import_answers(rows, model="quick-page", batch="b1", store=RulingStore(tmp_path), human_by="Sheldon")["written"] == 1
    (e,) = _events(tmp_path)
    assert e.actor == "user" and e.payload["by"] == "Sheldon"
