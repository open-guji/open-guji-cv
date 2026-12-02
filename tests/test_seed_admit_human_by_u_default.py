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
    p = SeedAdmitParams()
    assert p.human_by_u is True and p.human_u_prefer is True


def test_dump_and_hash():
    on = SeedAdmitParams()
    assert on.model_dump()["human_by_u"] is True and on.model_dump()["human_u_prefer"] is True    # 缺省值进 dump
    h_on = on.model_dump(context={"hash": True})
    assert h_on["human_by_u"] is True and h_on["human_u_prefer"] is True
    off = SeedAdmitParams(human_by_u=False, human_u_prefer=False)
    assert off.model_dump()["human_by_u"] is False                      # 普通 dump 保留显式关，重建参数不回到新缺省
    assert off.model_dump()["human_u_prefer"] is False
    h_off = off.model_dump(context={"hash": True})
    assert "human_by_u" not in h_off and "human_u_prefer" not in h_off  # 写 false 的册指纹与改缺省前相同（关着不进 dump）
    explicit_on = SeedAdmitParams(human_by_u=True, human_u_prefer=True).model_dump(context={"hash": True})
    assert explicit_on == h_on                                          # 写 true 的册与没写的册指纹相同（写 true 的册指纹也与改前相同）
    only_by_u = SeedAdmitParams(human_u_prefer=False).model_dump(context={"hash": True})
    assert only_by_u["human_by_u"] is True and "human_u_prefer" not in only_by_u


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


def test_explicit_false_keeps_old_behavior(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _run(tmp_path, monkeypatch, verdict="unsure", params={"human_by_u": False, "human_u_prefer": False})
    assert calls and "by_u" not in calls[0], calls


def test_by_u_only_without_prefer(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _run(tmp_path, monkeypatch, verdict="unsure", params={"human_u_prefer": False})
    assert calls and calls[0].get("by_u") is True, calls
