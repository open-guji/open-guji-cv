"""同 id 既在 events/ 又在 decisions/ 时，events/ 那份要带上决定读口补的页表锚，不被 RevGate 丢（康熙 03 #30900，CV0 12-23）。"""
from __future__ import annotations

import json
from pathlib import Path

from open_guji_cv.core.decision_rows import row_to_event_dict, stamped_target
from open_guji_cv.core.event_files import iter_event_records
from open_guji_cv.feedback.events import EventLog


def _row(i, key, u):
    return {"id": f"evt_B_{i:06d}", "book": "03", "unit": "cell", "u": u, "cell_key": key, "kind": "confirm",
            "value": "亙", "level": "human", "submitted_by": "sheldon", "source": "console", "batch": "B",
            "ts": "2026-12-18T01:01:31Z", "confirmed": 1,
            "extra": {"_ev": {"actor": "user", "seq": i, "reviewer": "sheldon",
                              "target": {"step": "char_decide", "unit": "cell", "key": key, "book": "03",
                                         "anchor": {"u": u}},
                              "p": {"v": "confirm", "shape": "亙", "level": "human", "by": "sheldon"}}}}


def _setup(tmp_path: Path, monkeypatch, ledger: dict, with_events: bool) -> Path:
    (tmp_path / "books").mkdir()
    (tmp_path / "books" / "03.yaml").write_text("id: x\nsource_rev: 1\n", encoding="utf-8")
    fb = tmp_path / "feedback"
    for d in ("events", "decisions", "uid"):
        (fb / d).mkdir(parents=True)
    rows = [_row(1, "03:69:1:9", 19707), _row(2, "03:69:1:10", 19708)]
    (fb / "decisions" / "B.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (fb / "uid" / "03.jsonl").write_text(json.dumps({"v": 1, "book": "03", "page": 69, "map": ledger}) + "\n", encoding="utf-8")
    if with_events:
        (fb / "events" / "B.jsonl").write_text(
            "".join(json.dumps(row_to_event_dict(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setenv("GUJI_WORKSPACE", str(tmp_path))
    return fb


def test_dup_in_events_takes_stamp(tmp_path, monkeypatch):
    fb = _setup(tmp_path, monkeypatch, {"03:69:1:9": 19707, "03:69:1:11": 19708}, with_events=True)
    got = {e["id"]: e for _f, e in iter_event_records(fb / "events")}
    assert set(got) == {"evt_B_000001", "evt_B_000002"}
    assert got["evt_B_000001"]["target"]["anchor"] == {"u": 19707, "source_rev": 1}
    assert got["evt_B_000002"]["target"]["key"] == "03:69:1:11"          # 跟 u 走
    ev = {e.id: e for e in EventLog(fb).read("B")}
    assert set(ev) == {"evt_B_000001", "evt_B_000002"}
    assert ev["evt_B_000002"].target.key == "03:69:1:11" and ev["evt_B_000002"].target.anchor["source_rev"] == 1


def test_dup_gone_u_still_dropped(tmp_path, monkeypatch):
    """账里查不到 u 的，决定那份没补，events/ 那份照旧被丢。"""
    fb = _setup(tmp_path, monkeypatch, {"03:69:1:9": 19707}, with_events=True)
    assert {e["id"] for _f, e in iter_event_records(fb / "events")} == {"evt_B_000001"}
    assert {e.id for e in EventLog(fb).read("B")} == {"evt_B_000001"}


def test_stamped_target_rules():
    assert stamped_target({"key": "a", "anchor": {"u": 1, "source_rev": 2}}, {"anchor": {"source_rev": 3}}) is None
    assert stamped_target({"key": "a", "anchor": {"u": 1}}, {"key": "a", "anchor": {"u": 1}}) is None
    assert stamped_target({"key": "a", "anchor": None}, {"key": "b", "anchor": {"source_rev": 3}}) == \
        {"key": "b", "anchor": {"source_rev": 3}}
