# -*- coding: utf-8 -*-
"""缺字体档或索引版本对不上时，起跑前报错（2026-12-25：缺字体建出的残缺索引让 rare_ref 静默少认字）。假数据，CI 无字体也能跑。"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv import preflight
from open_guji_cv.clustering import cnn_candidates as cc
from open_guji_cv.clustering import emb_pack
from open_guji_cv.core import font_files


def test_missing_fonts_reported(monkeypatch):
    monkeypatch.setattr(font_files, "missing", lambda: [{"path": "fonts/jigmo/Jigmo.ttf"}])
    msg = preflight.rare_index_problem()
    assert msg and "guji font fetch" in msg


def test_missing_license_only_is_fine(monkeypatch, tmp_path):
    ckpt = tmp_path / "best.pt"
    monkeypatch.setattr(font_files, "missing", lambda: [{"path": "fonts/jigmo/LICENSE.txt"}])
    monkeypatch.setattr(cc, "DEFAULT_CKPT", ckpt)
    assert preflight.rare_index_problem() is None


def test_unpublished_version_reported(monkeypatch, tmp_path):
    ckpt = tmp_path / "best.pt"
    ckpt.write_bytes(b"x")
    monkeypatch.setattr(font_files, "missing", lambda: [])
    monkeypatch.setattr(cc, "DEFAULT_CKPT", ckpt)
    monkeypatch.setattr(emb_pack, "current_spec", lambda: {"ckpt_fp": "a", "font_fp": "b", "code_fp": "c", "extra": []})
    monkeypatch.setattr(emb_pack, "find", lambda spec: None)
    msg = preflight.rare_index_problem()
    assert msg and "对不上发布版" in msg
    monkeypatch.setattr(emb_pack, "find", lambda spec: {"version": "emb-x"})
    assert preflight.rare_index_problem() is None


def test_check_stops_recognition_steps_only(monkeypatch):
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(preflight.Path, "is_file", lambda self: True)
    monkeypatch.setattr(preflight, "rare_index_problem", lambda: "缺字体")
    eng = SimpleNamespace(_params=lambda step: SimpleNamespace())
    assert "缺字体" in preflight.check(eng, ["rare_candidates"])
    assert "缺字体" not in preflight.check(eng, ["border_detect"])
