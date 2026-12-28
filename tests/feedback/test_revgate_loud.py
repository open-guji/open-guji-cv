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
    monkeypatch.delenv("GUJI_REVGATE_STRICT", raising=False)
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "REVGATE_LOST", {})
    lookup._warn_revgate_loud("03", 185)
    lookup.check_revgate_strict("03", False)
    with pytest.raises(RuntimeError, match="185"):
        lookup.check_revgate_strict("03", True)


def test_old_env_refused(monkeypatch):
    monkeypatch.setenv("GUJI_REVGATE_STRICT", "1")
    with pytest.raises(RuntimeError, match="已删除"):
        lookup.check_revgate_strict("03", False)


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


@pytest.mark.parametrize("split, msg", [((3, 0, 100, 0), "真悬空裁定 3 条"), ((0, 2, 100, 0), "顶替字不同的 2 条"),
                                        ((0, 0, 120, 0), None), ((0, 0, 98, 1715), None)])
def test_split_report(monkeypatch, capsys, split, msg):
    """只有真悬空／顶替字不同才记丢失、严格时停单；全有顶替或只剩切分意见类（CV0 12-24 ④）不拦。"""
    monkeypatch.delenv("GUJI_REVGATE_STRICT", raising=False)
    monkeypatch.setattr(lookup, "_REVGATE_WARNED", set())
    monkeypatch.setattr(lookup, "REVGATE_LOST", {})
    monkeypatch.setattr(lookup, "_dangling_count", lambda book, log: split)
    lookup._warn_revgate_loud("01", 4493, object())
    if msg is None:
        lookup.check_revgate_strict("01", True)
        assert "无真悬空" in capsys.readouterr().err
    else:
        with pytest.raises(RuntimeError, match=msg):
            lookup.check_revgate_strict("01", True)


def test_param_not_in_hash():
    from open_guji_cv.steps.char_decide import CharDecideParams
    off, on = CharDecideParams(), CharDecideParams(revgate_strict=True)
    assert "revgate_strict" not in off.model_dump()
    assert off.model_dump(context={"hash": True}) == on.model_dump(context={"hash": True})
