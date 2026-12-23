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


# ── 来源被撤 → 待审闸（CV0 12-22）：撤库前／只改来路／整行删掉三种情形都认得出 ──

def _mk_db(tmp_path, prov):
    import json, sqlite3
    db = tmp_path / f"g_{prov}.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE admissions (instance_id TEXT, char TEXT, provenance TEXT, evidence TEXT)")
    if prov:
        c.execute("INSERT INTO admissions VALUES (?,?,?,?)", ("v2:03:15:1:4b", "爲", prov, json.dumps({"event": "evt_ai_1"})))
    c.commit(); c.close()
    return str(db)


def test_revoked_lib_cells_human_and_revoked_provenance(tmp_path):
    from open_guji_cv.steps.seed_admit_groups import revoked_lib_cells
    for prov in ("human", "human_revoked_20261222"):
        got = revoked_lib_cells(_mk_db(tmp_path, prov), frozenset({"evt_ai_1"}))
        assert got == {"03:15:1:4b": {"char": "爲", "event": "evt_ai_1", "revoked": True}}
    assert revoked_lib_cells(_mk_db(tmp_path, ""), frozenset({"evt_ai_1"})) == {}      # 整行删掉：库这一路认不出，靠事件兜底


def test_revoked_event_cells_ai_only(monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.steps import seed_admit_groups as G
    import open_guji_cv.feedback.events as E
    evs = [NS(id="evt_ai_1", target=NS(key="03:15:1:4b"), payload={"char": "爲", "level": "ai"}, kind="confirm"),
           NS(id="evt_hu_1", target=NS(key="03:16:1:1a"), payload={"char": "乘", "level": "human"}, kind="confirm"),
           NS(id="evt_ai_2", target=NS(key="03:17:1:1a"), payload={"char": "九", "level": "ai"}, kind="confirm")]
    monkeypatch.setattr(E, "iter_events_readonly", lambda log: iter(evs))
    monkeypatch.setattr(E, "event_level", lambda e: e.payload.get("level"))
    got = G.revoked_event_cells("03", frozenset({"evt_ai_1", "evt_hu_1"}), log=object())
    assert got == {"03:15:1:4b": {"char": "爲", "event": "evt_ai_1", "revoked": True}}


def test_evict_pass_revoked_only_when_char_changed():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_lanes import _evict_review_pass
    a = NS(id="03:15:1:4b", char="為", admit=True, channel="lib", provenance="lib", evidence={}, doubts=[])
    b = NS(id="03:16:1:1a", char="乘", admit=True, channel="lib", provenance="lib", evidence={}, doubts=[])
    c = NS(id="03:69:1:9b", char="𠄣", admit=True, channel="human", provenance="human", evidence={}, doubts=[])
    cells = {a.id: {"char": "爲", "event": "e1", "revoked": True}, b.id: {"char": "乘", "event": "e2", "revoked": True},
             c.id: {"char": "亙", "event": "e3", "revoked": True}}
    ctx = NS(log=lambda *_: None)
    n = _evict_review_pass(ctx, 15, [NS(chars=[a, b, c])], cells, keep=frozenset({a.id}))
    assert n == 1 and not a.admit and "evict_review" in a.doubts        # 字变了 → 待审，不吃 keep 豁免
    assert b.admit and c.admit and c.char == "𠄣"                       # 字没变不拦；人裁不拦


def test_after_gm4_revoke_row_kept_provenance_renamed(tmp_path):
    """GM4 撤库后（admissions 行留着、来路改 human_revoked_<日期>、样本行已删）：库人裁表不再有它，撤库闸仍按来源事件认得出。"""
    from open_guji_cv.steps.seed_admit_groups import _human_shapes, revoked_lib_cells
    db = _mk_db(tmp_path, "human_revoked_20261222")
    assert "03:15:1:4b" not in (_human_shapes(db) or {})
    assert "03:15:1:4b" in revoked_lib_cells(db, frozenset({"evt_ai_1"}))
    assert revoked_lib_cells(db, frozenset({"evt_other"})) == {}           # 来源没作废的不认
