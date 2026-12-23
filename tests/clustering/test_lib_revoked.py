"""来源事件已撤的刻例在识字侧不当人裁（归类表 A8 之后续，CV0 12-23）。"""
import json
import sqlite3

from open_guji_cv.clustering import glyph_fp


def _db(tmp_path):
    p = tmp_path / "g.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE admissions(instance_id TEXT, provenance TEXT, evidence TEXT)")
    c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
        ("v2:a", "human", json.dumps({"event": "e1", "level": "human"})),
        ("v2:b", "human", json.dumps({"event": "e2"})),
        ("v2:c", "human", json.dumps({"level": "ai"})),
        ("v2:d", "auto", json.dumps({"event": "e1"})),
    ])
    c.commit()
    return c


def test_unhuman_ids(tmp_path):
    c = _db(tmp_path)
    assert glyph_fp.unhuman_ids(c, frozenset()) == {"v2:c"}
    assert glyph_fp.unhuman_ids(c, frozenset({"e1"})) == {"v2:a", "v2:c"}


def test_revoked_events_reads_workspace(tmp_path, monkeypatch):
    d = tmp_path / "lists" / "u_void"
    d.mkdir(parents=True)
    (d / "x.jsonl").write_text(json.dumps({"id": "e1", "kind": "u_void", "stream": "events"}) + "\n", encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.workspace.feedback_root", lambda *a, **k: tmp_path)
    assert glyph_fp.revoked_events() == {"e1"}
    monkeypatch.setenv("GUJI_VOIDS", "0")
    assert glyph_fp.revoked_events() == frozenset()


def test_stale_void_keeps_human(tmp_path, monkeypatch):
    """页表 rev 变动造成的作废不是否定裁定：那条事件入库的刻例仍是人裁。"""
    d = tmp_path / "lists" / "u_void"
    d.mkdir(parents=True)
    rows = [{"id": "s1", "kind": "u_void", "reason": "页表 rev 不符（换图源前的旧事件）"},
            {"id": "s2", "kind": "u_void", "by": "u-migrate", "reason": "x"},
            {"id": "s3", "kind": "u_void", "reason": "格号不在现行账里"},
            {"id": "r1", "kind": "u_void", "reason": "用户认定作废：测试票"}]
    (d / "x.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.workspace.feedback_root", lambda *a, **k: tmp_path)
    assert glyph_fp.revoked_events() == {"r1"}
