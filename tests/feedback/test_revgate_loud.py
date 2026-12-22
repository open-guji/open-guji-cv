"""页表 rev 闸丢事件要醒目报出（2026-12-22 CV0，康熙 03 丢 185 条人裁只进普通日志）。"""
import pytest

from open_guji_cv.feedback import lookup


def test_loud_once_per_book(capsys, monkeypatch):
    monkeypatch.delenv("GUJI_REVGATE_STRICT", raising=False)
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    lookup._warn_revgate_loud("03", 185)
    lookup._warn_revgate_loud("03", 185)
    err = capsys.readouterr().err
    assert err.count("人裁可能丢失") == 1 and "185" in err


def test_strict_raises(monkeypatch):
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    with pytest.raises(RuntimeError, match="185"):
        lookup._warn_revgate_loud("03", 185)
