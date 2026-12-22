"""库人裁刻例的来源事件已作废／钉已删时不再当人裁（CV0 12-22，康熙 03）。"""
import json
import sqlite3

from open_guji_cv.steps.seed_admit_groups import _human_lib_events, drop_revoked_library


def _db(tmp_path):
    p = tmp_path / "glyph.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE admissions (instance_id TEXT, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
    rows = [
        ("v2:03:9:8:1", "乘", "human", json.dumps({"event": "evt_a_000001", "batch": "a"}), "2026-12-10"),
        ("v2:03:9:8:2", "内", "human", json.dumps({"event": "evt_b_000001", "batch": "b"}), "2026-12-21"),
        ("v2:03:9:8:3", "下", "human", json.dumps({"batch": "c"}), "2026-12-21"),
        ("v2:03:9:8:4", "上", "auto", json.dumps({"event": "evt_a_000002"}), "2026-12-21"),
    ]
    con.executemany("INSERT INTO admissions VALUES (?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return str(p)


def test_lib_events_reads_human_only(tmp_path):
    ev = _human_lib_events(_db(tmp_path))
    assert ev == {"03:9:8:1": "evt_a_000001", "03:9:8:2": "evt_b_000001"}


def test_drop_revoked_library():
    shapes = {"03:9:8:1": "乘", "03:9:8:2": "内", "03:9:8:3": "下"}
    ev = {"03:9:8:1": "evt_a_000001", "03:9:8:2": "evt_b_000001"}
    kept, gone = drop_revoked_library(shapes, ev, frozenset({"evt_a_000001"}))
    assert gone == ["03:9:8:1"]
    assert kept == {"03:9:8:2": "内", "03:9:8:3": "下"}
    same, none = drop_revoked_library(shapes, ev, frozenset())
    assert same is shapes and none == []
