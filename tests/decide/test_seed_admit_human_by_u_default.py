# -*- coding: utf-8 -*-
"""`human_by_u`／`human_u_prefer` 缺省开（2026-12-02，CV0 定；cv v0.10.16）。

殿本 210 格人裁因「图指纹对不上」被 `status=review` 丢掉，按 u 绑回 203＋3 格，看图抽查 79 格绑错 0（ai-team `domain/CV/A24/ab-human-u-1201/`）。
缺省开后：①没写的册按 u 绑（u 优先）；②书层写 false 的册行为与指纹都与改缺省前逐位相同；③#2461 口径（评测去人裁）不在这里，不受影响。
"""
from __future__ import annotations

from test_seed_admit_match_ref_diff_guard import _run

import open_guji_cv.feedback.lookup as L
from open_guji_cv.steps.seed_admit import SeedAdmitParams


def test_defaults_on():
    assert "human_by_u" not in SeedAdmitParams.model_fields
    assert "human_u_prefer" not in SeedAdmitParams.model_fields


def test_dump_and_hash():
    import pytest
    on = SeedAdmitParams()
    assert on.model_dump()["human_by_u"] is True and on.model_dump()["human_u_prefer"] is True
    h_on = on.model_dump(context={"hash": True})
    assert h_on["human_by_u"] is True and h_on["human_u_prefer"] is True
    assert SeedAdmitParams(human_by_u=True, human_u_prefer=True).model_dump(context={"hash": True}) == h_on
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(human_by_u=False)
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(human_u_prefer=False)


def _spy(monkeypatch):
    calls = []
    real = L.human_chars

    def spy(book, **kw):
        calls.append(kw)
        return real(book, **kw)
    monkeypatch.setattr(L, "human_chars", spy)
    return calls


def test_default_binds_by_u_prefer(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _run(tmp_path, monkeypatch, verdict="unsure")
    assert calls and calls[0].get("by_u") == "prefer", calls


def test_explicit_false_keeps_old_behavior():
    import pytest
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(human_by_u=False, human_u_prefer=False)


def test_by_u_only_without_prefer():
    import pytest
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(human_u_prefer=False)
