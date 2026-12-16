"""字史通道 char_track（2026-12-15）：参校缺字格，库首位字在本书字史里 agree≥N 且 0 次被人推翻才放。
回测数据来自全唐文 678 格人裁（留一法 105 格 0 错）；这里只测判据与「无字史表＝不运行」。"""
from __future__ import annotations

import pytest

pytest.importorskip("joblib")

from open_guji_cv.steps.seed_admit_lanes import char_track_decide, char_track_table
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

TRACK = {"躔": {"agree": 8, "disagree": 0}, "簪": {"agree": 9, "disagree": 3}, "罇": {"agree": 4, "disagree": 0}}


def _d(cands, **kw):
    base = dict(cands=cands, track=TRACK, doubts=[], guard=None, cov_min=0.95, min_agree=5,
                group_chars=frozenset(), near_form_chars=frozenset())
    base.update(kw)
    return char_track_decide(**base)


def test_release_when_track_clean():
    assert _d([("躔", 0.97), ("瀍", 0.93)]) == ("躔", 0.97, 8)


def test_blocked_by_disagree_or_few_agree():
    assert _d([("簪", 0.99)]) is None          # 被人推翻过（簪→簮）
    assert _d([("罇", 0.99)]) is None          # agree 不到 5
    assert _d([("躔", 0.94)]) is None          # cov 不够
    assert _d([("未知字", 0.99)]) is None      # 无字史


def test_blocked_by_guard_and_groups():
    assert _d([("躔", 0.97)], guard="conflict") is None
    assert _d([("躔", 0.97)], group_chars=frozenset("躔")) is None
    assert _d([("躔", 0.97), ("纏", 0.96)], near_form_chars=frozenset("纏")) is None


def test_no_table_means_off(tmp_path, monkeypatch):
    assert char_track_table("no-such-book-xyz") == {}


def test_params_default_not_in_dump():
    d = SeedAdmitParams().model_dump() if hasattr(SeedAdmitParams(), "model_dump") else {}
    assert "char_track_min" not in d and "char_track_cov" not in d
