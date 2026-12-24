"""eval/gold_filter：整簇点选入库的刻例（evidence.not_gold=true）金标采集与训练取样要跳过（GM2 2026-12-23）。"""
import json
import sqlite3

from open_guji_cv.eval.gold_filter import evidence_not_gold, in_not_gold_cells, not_gold_cell_keys, not_gold_ids


def test_evidence_not_gold_forms():
    assert evidence_not_gold({"not_gold": True})
    assert evidence_not_gold('{"selection": "整簇点选", "cluster": "c3", "not_gold": true}')
    assert evidence_not_gold({"not_gold": "true"})
    assert not evidence_not_gold({"not_gold": False})
    # 12-24：没带 not_gold 的整簇点选（三史 383 条，GM2 补标前）也不当金标
    assert evidence_not_gold({"selection": "整簇点选"})
    assert evidence_not_gold({"channel": "cluster_judge"}) and evidence_not_gold({"source_channel": "cluster_judge"})
    assert not evidence_not_gold({"selection": "逐格点选", "channel": "card"})
    assert not evidence_not_gold(None) and not evidence_not_gold("not json") and not evidence_not_gold("[1]")


def test_not_gold_ids_from_admissions():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
    c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
        ("v2:a", "human", json.dumps({"selection": "整簇点选", "cluster": "c1", "not_gold": True})),
        ("v2:b", "human", json.dumps({"batch": "x"})),
        ("v2:c", "human", None),
        ("v2:d", "human", "{坏的 json 含 not_gold"),
        ("v2:e", "human", json.dumps({"selection": "整簇点选", "cluster": "c2"}, ensure_ascii=True)),   # 没带 not_gold、中文被转义
        ("v2:f", "human", json.dumps({"channel": "cluster_judge"})),
        ("v2:g", "human", json.dumps({"selection": "逐格点选"})),
    ])
    assert not_gold_ids(c) == {"v2:a", "v2:e", "v2:f"}


def test_not_gold_ids_without_evidence_column():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT)")
    assert not_gold_ids(c) == set()


def test_event_not_gold_forms():
    from open_guji_cv.eval.gold_filter import event_not_gold
    assert event_not_gold({"payload": {"not_gold": True}})
    assert event_not_gold({"payload": {"not_gold": "true"}})
    assert event_not_gold({"payload": {"channel": "cluster_judge"}})
    assert event_not_gold({"payload": {"source": "cluster_judge"}})
    assert event_not_gold({"payload": {"evidence": {"selection": "整簇点选"}}})
    assert not event_not_gold({"payload": {"not_gold": False, "channel": "console"}})
    assert not event_not_gold({"payload": {"evidence": {}}}) and not event_not_gold({"payload": None}) and not event_not_gold({})


def test_is_human_truth_skips_cluster_selection():
    from open_guji_cv.eval.human_truth import is_human_truth
    base = {"kind": "confirm", "actor": "user", "batch": "H-x", "payload": {"level": "human", "v": "confirm", "shape": "己"}}
    assert is_human_truth(base)                                     # 逐格人裁照旧是真值
    for extra in ({"not_gold": True}, {"channel": "cluster_judge"}, {"source": "cluster_judge"},
                  {"evidence": {"selection": "整簇点选"}}):
        e = {**base, "payload": {**base["payload"], **extra}}
        assert not is_human_truth(e), extra                         # level=human 也不当逐格真值


def test_not_gold_cells_by_vol_u_and_sub():
    """按册＋u 对格，要带 a/b：双行小字 a、b 共用 u，a 是整簇点选不能把 b 误跳。"""
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
    c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
        ("v2:03:97:1:8a", "human", json.dumps({"not_gold": True})),
        ("v2:009:5:2:3", "human", json.dumps({"not_gold": True})),
    ])
    u = {"v2:03:97:1:8a": 11, "v2:03:97:1:8b": 11, "v2:09:7:7:7": 11, "v2:009:5:2:3": 5, "v2:009:6:1:1": 5}
    keys = not_gold_cell_keys(c, lambda i: u.get(i))
    assert keys == {("3", 11, "a"), ("9", 5, "")}
    assert in_not_gold_cells(keys, "v2:03:97:1:8a", u.get)          # 同格
    assert not in_not_gold_cells(keys, "v2:03:97:1:8b", u.get)      # 同册同 u 但是 b 半边
    assert not in_not_gold_cells(keys, "v2:09:7:7:7", u.get)        # u 相同、册不同的是 3 册 u11，这里 9 册 u11 不算
    assert in_not_gold_cells(keys, "v2:009:6:1:1", u.get)           # 换了格号／实例号，册＋u 同样认
    assert not in_not_gold_cells(keys, "v2:009:7:7:7", u.get)       # 没有 u
