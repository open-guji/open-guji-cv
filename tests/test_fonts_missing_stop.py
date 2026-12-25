# -*- coding: utf-8 -*-
"""缺字体档时大字表索引要报错停下，不许用残缺字体现建（CV0 12-25）。"""
import pytest

from open_guji_cv.core import font_files as FF
from open_guji_cv.errors import MissingDependency

GONE = [{"path": "fonts/jigmo/Jigmo.ttf"}, {"path": "fonts/jigmo/LICENSE.txt"}]


@pytest.fixture
def gone(monkeypatch):
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    monkeypatch.setattr(FF, "missing", lambda: list(GONE))


def test_large_charset_stops(gone):
    assert FF.missing_fonts() == ["fonts/jigmo/Jigmo.ttf"]
    with pytest.raises(MissingDependency, match="guji font fetch"):
        FF.require_fonts(29101)


def test_small_charset_and_override_pass(gone, monkeypatch):
    FF.require_fonts(4)
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")
    FF.require_fonts(29101)


def test_license_only_missing_is_fine(monkeypatch):
    monkeypatch.setattr(FF, "missing", lambda: GONE[1:])
    assert FF.fonts_problem() is None
    FF.require_fonts(29101)


def test_hog_index_stops_before_building(gone, monkeypatch):
    from open_guji_cv.clustering import font_candidates as FC
    monkeypatch.setattr(FC, "_index_key", lambda *a: pytest.fail("缺字体不该走到算键"))
    with pytest.raises(MissingDependency):
        FC._index(tuple(chr(0x4E00 + i) for i in range(2100)))
