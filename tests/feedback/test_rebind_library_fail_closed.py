"""rebind_library_shapes：绑定表算不出来时不再静默按旧格号落格（全唐文 040:93 臯 落在 1:20 便／2:10 婢，12-22）。"""
import pytest

import open_guji_cv.feedback.bindings as B


def _boom(*a, **k):
    raise OSError("manifest 读不到")


def test_binding_failure_raises_by_default(monkeypatch):
    monkeypatch.setattr(B, "book_bindings", _boom)
    monkeypatch.delenv("GUJI_LOOKUP_LENIENT", raising=False)
    with pytest.raises(RuntimeError, match="绑定表算不出来"):
        B.rebind_library_shapes("040", {"040:93:1:20": "臯"})


def test_binding_failure_lenient_keeps_old_keys(monkeypatch, caplog):
    monkeypatch.setattr(B, "book_bindings", _boom)
    monkeypatch.setenv("GUJI_LOOKUP_LENIENT", "1")
    out = B.rebind_library_shapes("040", {"040:93:1:20": "臯"})
    assert out == {"040:93:1:20": "臯"}


def test_column_shift_rebinds_library_shape(monkeypatch):
    # 整页列网右移一列后，库里按旧格号存的人裁随事件锚框改绑到现格（040:93：1:20 → 2:20）
    rows = {"e1": {"event": "e1", "key": "040:93:1:20", "ts": "2026-11-13T23:07:45Z", "bound": "040:93:2:20",
                   "shape": "臯", "status": "rebound", "iou": 0.97, "sim": None, "anchor": "live"}}
    monkeypatch.setattr(B, "book_bindings", lambda *a, **k: rows)
    import open_guji_cv.feedback.lookup as L
    monkeypatch.setattr(L, "stale_human_marks", lambda book: {})
    out = B.rebind_library_shapes("040", {"040:93:1:20": "臯"})
    assert out == {"040:93:2:20": "臯"}
