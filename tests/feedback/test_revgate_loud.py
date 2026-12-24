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


def _mk(tmp_path):
    import json
    (tmp_path / "books").mkdir()
    (tmp_path / "books" / "03.yaml").write_text("id: '03'\nsource_rev: 2\n", encoding="utf-8")
    ev = tmp_path / "feedback" / "events"
    ev.mkdir(parents=True)
    rows = [
        {"id": "evt_ok", "kind": "confirm", "target": {"book": "03", "page": 5, "anchor": {"source_rev": 2}}, "payload": {"level": "human"}},
        {"id": "evt_norev", "kind": "confirm", "target": {"book": "03", "page": 5, "anchor": {"u": 7}}, "payload": {"level": "human"}},
        {"id": "evt_ai", "kind": "confirm", "target": {"book": "03", "page": 5, "anchor": {}}, "payload": {"level": "ai"}},
        {"id": "evt_other", "kind": "confirm", "target": {"book": "04", "page": 5, "anchor": {}}, "payload": {"level": "human"}},
    ]
    (ev / "b1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return ev


def test_dropped_ids_only_human_this_book(tmp_path):
    ev = _mk(tmp_path)
    assert lookup.revgate_dropped_ids(ev, "03") == ["evt_norev"]


def test_write_and_clear_sidecar(tmp_path, monkeypatch):
    import json
    d = tmp_path / "char_decide"
    monkeypatch.setattr(lookup, "REVGATE_DROPPED_IDS", {"03": ["evt_a", "evt_b"]})
    f = lookup.write_revgate_dropped(d, "03")
    got = json.loads(f.read_text(encoding="utf-8"))
    assert got["n"] == 2 and got["event_ids"] == ["evt_a", "evt_b"]
    monkeypatch.setattr(lookup, "REVGATE_DROPPED_IDS", {})
    g = lookup.write_revgate_dropped(d, "03")
    assert g == f and json.loads(f.read_text(encoding="utf-8"))["n"] == 0 and json.loads(f.read_text(encoding="utf-8"))["event_ids"] == []


def test_split_report_covered_only_is_quiet(monkeypatch, capsys):
    from open_guji_cv.feedback import lookup
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "_dangling_count", lambda book, log: (0, 0, 120, 0))
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    lookup._warn_revgate_loud("01", 4493, object())          # 全有顶替：STRICT 也不报错
    assert "无真悬空" in capsys.readouterr().err


def test_split_report_dangling_strict_raises(monkeypatch):
    import pytest
    from open_guji_cv.feedback import lookup
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "_dangling_count", lambda book, log: (3, 0, 100, 0))
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    with pytest.raises(RuntimeError, match="真悬空裁定 3 条"):
        lookup._warn_revgate_loud("01", 4493, object())


def test_split_report_conflict_strict_raises(monkeypatch, capsys):
    """顶替行字与被丢人裁不同：不当「已顶替」放过，STRICT 下拦（CV2 12-24）。"""
    import pytest
    from open_guji_cv.feedback import lookup
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "_dangling_count", lambda book, log: (0, 2, 100, 0))
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    with pytest.raises(RuntimeError, match="顶替字不同的 2 条"):
        lookup._warn_revgate_loud("01", 4493, object())
    monkeypatch.delenv("GUJI_REVGATE_STRICT")
    lookup._warn_revgate_loud("01", 4493, object())          # 非 STRICT 只醒目告警
    assert "人裁可能丢失" in capsys.readouterr().err


def test_split_report_only_nonruling_is_quiet_even_strict(monkeypatch, capsys):
    """只剩切分意见类悬空（cutline、seg_defect…）：STRICT 也不拦，只提示（CV0 12-24 ④）。"""
    from open_guji_cv.feedback import lookup
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "_dangling_count", lambda book, log: (0, 0, 98, 1715))
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    lookup._warn_revgate_loud("01", 4493, object())
    err = capsys.readouterr().err
    assert "切分意见类" in err and "1715" in err
