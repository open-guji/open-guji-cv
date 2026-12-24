"""eval/gold_filter：整簇点选入库的刻例（evidence.not_gold=true）金标采集与训练取样要跳过（GM2 2026-12-23）。"""
import json
import sqlite3

from open_guji_cv.eval.gold_filter import evidence_not_gold, not_gold_ids


def test_evidence_not_gold_forms():
    assert evidence_not_gold({"not_gold": True})
    assert evidence_not_gold('{"selection": "整簇点选", "cluster": "c3", "not_gold": true}')
    assert evidence_not_gold({"not_gold": "true"})
    assert not evidence_not_gold({"not_gold": False})
    assert not evidence_not_gold({"selection": "整簇点选"})          # 没写 not_gold 不算
    assert not evidence_not_gold(None) and not evidence_not_gold("not json") and not evidence_not_gold("[1]")


def test_not_gold_ids_from_admissions():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
    c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
        ("v2:a", "human", json.dumps({"selection": "整簇点选", "cluster": "c1", "not_gold": True})),
        ("v2:b", "human", json.dumps({"batch": "x"})),
        ("v2:c", "human", None),
        ("v2:d", "human", "{坏的 json 含 not_gold"),
    ])
    assert not_gold_ids(c) == {"v2:a"}


def test_not_gold_ids_without_evidence_column():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT)")
    assert not_gold_ids(c) == set()
