from open_guji_cv.products.kinds.recog import PageAdmit
from open_guji_cv.steps.char_decide_reasons import build_ledger, stamp_from_dumps


def test_build_ledger_same_and_missing():
    led = build_ledger({"char": "雲"}, [["雲", 0.98]], "雲", "equal")
    assert led["c"] == ["lib", "ref"] and "missing" not in led and "s" not in led and led["lib"] == ["雲", 0.98]
    led = build_ledger({"char": "雲"}, [], None, None)
    assert led["c"] == [] and led["missing"] == ["no_cands", "no_ref"]
    led = build_ledger({"char": "雲"}, [["曇", 0.9]], None, None, ref_unreadable=True)
    assert led["c"] == [] and led["missing"] == ["ref_unreadable"]
    led = build_ledger({"char": None}, [["曇", 0.9]], "雲", "equal")
    assert "no_char" in led["missing"]


def test_stamp_changes_only_evidence():
    page = PageAdmit.model_validate({"page": 1, "columns": [{"col": 1, "chars": [
        {"id": "1:1:1:1", "slot": 1, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:2", "slot": 2, "admit": False, "char": "雨"},
        {"id": "1:1:1:3", "slot": 3, "admit": True, "char": "天", "doubts": ["excluded"]}]}]})
    before = page.model_dump(mode="json")
    gm = {"columns": [{"chars": [{"id": "1:1:1:1", "candidates": [["雲", 0.99]]}]}]}
    al = {"chars": [{"id": "1:1:1:1", "align_char": "雲", "align_op": "equal"}]}
    n = stamp_from_dumps(page, al, gm)
    after = page.model_dump(mode="json")
    assert n["written"] == 1
    recs = after["columns"][0]["chars"]
    assert recs[0]["evidence"]["ledger"]["c"] == ["lib", "ref"]
    assert "ledger" not in recs[1]["evidence"] and "ledger" not in recs[2]["evidence"]
    for b, a in zip(before["columns"][0]["chars"], recs):
        a = dict(a); a["evidence"] = {k: v for k, v in a["evidence"].items() if k != "ledger"}
        assert a == b


def test_lib_origin_from_matched_id(tmp_path):
    import json
    import sqlite3
    from open_guji_cv.steps.char_decide_reasons import _is_self
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT PRIMARY KEY, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
        c.execute("INSERT INTO admissions VALUES ('v2:1:3:2:5','雲','human',?, 't')", (json.dumps({"level": "ai"}),))
        c.execute("INSERT INTO admissions VALUES ('1:3:2:6','雲','human',NULL,'t')")
    page = PageAdmit.model_validate({"page": 1, "columns": [{"col": 1, "chars": [
        {"id": "1:1:1:1", "slot": 1, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:2", "slot": 2, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:3", "slot": 3, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"}]}]})
    gm = {"columns": [{"chars": [
        {"id": "1:1:1:1", "candidates": [["雲", 0.99]], "matched_id": "v2:1:3:2:5"},
        {"id": "1:1:1:2", "candidates": [["雲", 0.99]], "matched_id": "1:3:2:6"},
        {"id": "1:1:1:3", "candidates": [["雲", 0.99]], "matched_id": "1:1:1:3"}]}]}
    stamp_from_dumps(page, {"chars": []}, gm, str(db))
    led = [r["evidence"]["ledger"]["lib"] for r in page.model_dump(mode="json")["columns"][0]["chars"]]
    assert led == [["雲", 0.99, "ai"], ["雲", 0.99, "unknown"], ["雲", 0.99, "self"]]   # human 无 level＝unknown，不默认 human
    assert _is_self("1:1:1:3", "v2:1:1:1:3") is True and _is_self("1:1:1:3", "1:1:1:5") is False
    stamp_from_dumps(page, {"chars": []}, gm, str(tmp_path / "none.db"))       # 没库：不报错


def test_lib_origin_voided(tmp_path, monkeypatch):
    import json
    import sqlite3
    from open_guji_cv.steps import char_decide_reasons as r
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT PRIMARY KEY, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
        c.execute("INSERT INTO admissions VALUES ('v2:1:3:2:5','雲','human',?, 't')", (json.dumps({"event": "ev-v", "level": "ai"}),))
        c.execute("INSERT INTO admissions VALUES ('1:3:2:6','雲','human',?,'t')", (json.dumps({"event": "ev-ok", "level": "human"}),))
    monkeypatch.setattr(r, "_revoked_events", lambda: frozenset({"ev-v"}))
    assert r._origins_for(str(db), {"v2:1:3:2:5", "1:3:2:6"}) == {"v2:1:3:2:5": "voided", "1:3:2:6": "human"}


def test_build_ledger_gates_non_human_lib_origin():
    for non_human in ("ai", "auto", "voided", "self", "unknown"):
        led = build_ledger({"char": "雲"}, [["雲", 0.99]], "雲", "equal", lib_origin=non_human)
        assert "lib" not in led["c"]
        assert "lib" not in led.get("s", led["c"])
        assert led["c"] == ["ref"]
        assert led["lib"] == ["雲", 0.99, non_human]

    led_h = build_ledger({"char": "雲"}, [["雲", 0.99]], "雲", "equal", lib_origin="human")
    assert led_h["c"] == ["lib", "ref"]
    assert led_h["lib"] == ["雲", 0.99, "human"]

    led_none = build_ledger({"char": "雲"}, [["雲", 0.99]], "雲", "equal", lib_origin=None)
    assert led_none["c"] == ["lib", "ref"]
    assert led_none["lib"] == ["雲", 0.99]


def test_stamp_from_dumps_prefers_cand_id_and_cand_ids(tmp_path):
    import json
    import sqlite3
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT PRIMARY KEY, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
        c.execute("INSERT INTO admissions VALUES ('ex_cid','雲','human',?, 't')", (json.dumps({"level": "human"}),))
        c.execute("INSERT INTO admissions VALUES ('ex_c0','雲','auto',?, 't')", (json.dumps({"channel": "match_ref"}),))
        c.execute("INSERT INTO admissions VALUES ('ex_mid','雲','human',?, 't')", (json.dumps({"level": "ai"}),))
    page = PageAdmit.model_validate({"page": 1, "columns": [{"col": 1, "chars": [
        {"id": "1:1:1:1", "slot": 1, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:2", "slot": 2, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:3", "slot": 3, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
    ]}]})
    gm = {"columns": [{"chars": [
        {"id": "1:1:1:1", "candidates": [["雲", 0.99]], "cand_id": "ex_cid", "matched_id": "ex_mid"},
        {"id": "1:1:1:2", "candidates": [["雲", 0.99]], "cand_ids": ["ex_c0"]},
        {"id": "1:1:1:3", "candidates": [["雲", 0.99]], "matched_id": "ex_mid"},
    ]}]}
    stamp_from_dumps(page, {"chars": []}, gm, str(db))
    recs = page.model_dump(mode="json")["columns"][0]["chars"]
    assert recs[0]["evidence"]["ledger"]["lib"] == ["雲", 0.99, "human"]
    assert recs[0]["evidence"]["ledger"]["c"] == ["lib"]
    assert recs[1]["evidence"]["ledger"]["lib"] == ["雲", 0.99, "auto"]
    assert recs[1]["evidence"]["ledger"]["c"] == []
    assert recs[2]["evidence"]["ledger"]["lib"] == ["雲", 0.99, "ai"]
    assert recs[2]["evidence"]["ledger"]["c"] == []
