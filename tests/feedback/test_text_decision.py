# -*- coding: utf-8 -*-
"""单字决定搬中心库 `text_decision` 表（2026-12-12）：本地 `decisions/` 落盘与 `Event` 互转、读口合流、写口改道。"""
from __future__ import annotations

import json

from open_guji_cv.core.decision_rows import event_dict_to_row, row_to_event_dict
from open_guji_cv.core.event_files import iter_event_dicts
from open_guji_cv.datastore.client import decision_submit_input
from open_guji_cv.feedback.events import (EventLog, EventTarget, counts_as_pin, event_level, is_user_ruling,
                                          make_event, replay_key)

RICH = {
    "id": "evt_ZM-x_000007", "ts": "2026-12-01T00:00:00Z", "batch": "ZM-x", "seq": 7, "actor": "model",
    "kind": "confirm", "reviewer": "a@b", "source_format": "server",
    "target": {"step": "seed_admit", "unit": "cell", "key": "01:2:3:4", "book": "01", "page": 2, "col": 3, "slot": 4,
               "anchor": {"u": 283, "bbox": [1, 2, 3, 4], "source_rev": 5, "migrated_from": {"id": "evt_old_000001"}}},
    "payload": {"v": "confirm", "shape": "今", "reading": "今", "level": "human", "by": "anon:sheldon",
                "channel": "console", "note": "n", "override_human": True, "u": 283, "nested": {"a": [1, None]}},
}


def _row(e, ws="w"):
    return json.loads(json.dumps(event_dict_to_row(e, ws), ensure_ascii=False))   # 模拟落盘再读回


def test_roundtrip_lossless():
    assert row_to_event_dict(_row(RICH)) == RICH
    bare = {k: v for k, v in RICH.items() if k not in ("reviewer", "source_format")}
    bare["payload"] = {"v": "confirm", "shape": "之"}          # 没有 by／channel／level：还原后也没有
    assert row_to_event_dict(_row(bare)) == bare


def test_row_columns():
    r = event_dict_to_row(RICH, "w")
    assert (r["kind"], r["value"], r["level"], r["submitted_by"], r["source"], r["u"], r["cell_key"], r["book"]) == \
        ("confirm", "今", "human", "anon:sheldon", "console", 283, "01:2:3:4", "01")
    assert "v" not in r["extra"] and r["extra"]["reading"] == "今" and r["extra"]["_ev"]["actor"] == "model"
    inp = decision_submit_input(r)
    assert inp["cellKey"] == "01:2:3:4" and inp["id"] == RICH["id"] and inp["extra"]["_ev"]["seq"] == 7
    assert (inp["level"], inp["confirmed"], inp["by"]) == ("human", True, "anon:sheldon")


def test_row_book_follows_key_head(caplog):
    """表行 book 取格键首段（Worker 要 book＝cellKey 首段，Web #261）；target.book 填成书 ID 时提示一行，读回事件不变。"""
    import copy
    import logging
    e = copy.deepcopy(RICH)
    e["target"]["book"] = "988mhdsvsz"                      # 康熙 12-17 console 批：target.book 是书 ID
    with caplog.at_level(logging.WARNING, logger="open_guji_cv.core.decision_rows"):
        r = event_dict_to_row(e, "w")
    assert r["book"] == "01" and "不一致" in caplog.text
    assert row_to_event_dict(json.loads(json.dumps(r, ensure_ascii=False))) == e     # 原值照存 _ev，读回不变
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="open_guji_cv.core.decision_rows"):
        assert event_dict_to_row(RICH, "w")["book"] == "01"                         # 一致：不提示
        e2 = copy.deepcopy(RICH)
        del e2["target"]["book"]
        assert event_dict_to_row(e2, "w")["book"] == "01"                           # 没填：取首段，不提示
    assert caplog.text == ""
    old_pending = {**event_dict_to_row(RICH, "w"), "book": "988mhdsvsz"}          # 升级前写进 pending 的旧行
    with caplog.at_level(logging.WARNING, logger="open_guji_cv.core.decision_rows"):
        assert decision_submit_input(old_pending)["book"] == "01"
    e3 = copy.deepcopy(RICH)
    e3["target"].update(key="card-171", book="vol02")                               # 键不带冒号才用 target.book
    assert event_dict_to_row(e3, "w")["book"] == "vol02"


def test_web_row_without_envelope():
    base = {"id": "w_0123456789abcdef", "book": "01", "unit": "cell", "u": 9, "cell_key": "01:1:1:1", "kind": "confirm",
            "value": "之", "submitted_by": "member:K", "source": "web_vote", "batch": "", "ts": "2026-12-12T00:00:00Z",
            "note": "", "extra": "{}"}
    from open_guji_cv.feedback.events import Event
    reader = Event.model_validate(row_to_event_dict({**base, "level": "reader", "confirmed": 0}))
    assert reader.actor == "user" and event_level(reader) is None and not counts_as_pin(reader)
    ok = Event.model_validate(row_to_event_dict({**base, "level": "reader", "confirmed": 1}))
    assert event_level(ok) == "human" and is_user_ruling(ok) and ok.target.anchor == {"u": 9}


def _ev(batch, seq, shape, kind="confirm"):
    return make_event(batch, seq, kind, EventTarget(step="seed_admit", unit="cell", key=f"01:1:1:{seq}", book="01"),
                      {"v": "confirm", "shape": shape, "level": "human", "by": "u@x", "channel": "console"}
                      if kind == "confirm" else {"verdict": "ok"})


def test_append_before_cutover_keeps_events(tmp_path):
    """没有 decisions/（还没切换的数据目录）：confirm 照旧写 events/。"""
    log = EventLog(tmp_path)
    log.append([_ev("b", 1, "之")])
    assert (tmp_path / "events" / "b.jsonl").exists() and not (tmp_path / "decisions").exists()


def test_append_routes_confirm_to_pending(tmp_path):
    (tmp_path / "decisions").mkdir()
    log = EventLog(tmp_path)
    log.append([_ev("b", 1, "之"), _ev("b", 2, "x", kind="cutline")])
    ev_lines = (tmp_path / "events" / "b.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["kind"] for x in ev_lines] == ["cutline"]          # confirm 不进 events/
    pend = (tmp_path / "decisions" / "pending" / "b.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(pend[0])["value"] == "之"
    got = list(log.iter_all())
    assert [(e.kind, e.seq) for e in got] == [("confirm", 1), ("cutline", 2)]
    assert [e.model_dump() for e in got] == [e.model_dump() for e in log.iter_all_cached()]
    log.append([_ev("b", 1, "之")])                                           # 同内容重复：跳过
    log.append([_ev("b", 1, "也")])                                           # seq 撞了、内容不同：顺延
    assert sorted((e.seq, e.payload.get("shape")) for e in log.read("b") if e.kind == "confirm") == [(1, "之"), (3, "也")]


def test_pulled_decisions_merge_same_order(tmp_path):
    """搬表前后读者看到的事件流相同：同一批事件，一份全在 events/，一份 confirm 在 decisions/<册>.jsonl。"""
    evs = [_ev("a", 1, "之"), _ev("a", 2, "q", kind="cutline"), _ev("c-d", 1, "也"), _ev("b", 5, "乎")]
    old, new = tmp_path / "old", tmp_path / "new"
    for root, split in ((old, False), (new, True)):
        (root / "events").mkdir(parents=True)
        if split:                       # 没切（无 decisions/）的目录 confirm 照旧在 events/
            (root / "decisions").mkdir()
        for e in evs:
            d = e.model_dump(mode="json")
            if split and d["kind"] == "confirm":
                with open(root / "decisions" / "01.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(event_dict_to_row(d, "w"), ensure_ascii=False) + "\n")
            else:
                with open(root / "events" / f"{d['batch']}.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")
    a, b = EventLog(old), EventLog(new)
    assert a.batches() == b.batches() == ["a", "b", "c-d"]
    assert [e.model_dump() for e in a.iter_all()] == [e.model_dump() for e in b.iter_all()]
    assert sorted(a.iter_all(), key=replay_key) == sorted(b.iter_all(), key=replay_key)
    da = [json.dumps(x, sort_keys=True) for x in iter_event_dicts(old / "events")]
    db = [json.dumps(x, sort_keys=True) for x in iter_event_dicts(new / "events")]
    assert da == db
    assert [x["kind"] for x in iter_event_dicts(new / "events", pattern="a*.jsonl")] == ["confirm", "cutline"]


def test_compact_leaves_decisions_alone(tmp_path):
    (tmp_path / "decisions").mkdir()
    log = EventLog(tmp_path)
    log.append([_ev("b", 1, "之"), _ev("b", 2, "q", kind="cutline"), _ev("b", 3, "r", kind="cutline")])
    res = log.compact("b")
    assert res["before"] == 2                                   # 只看 events/ 里的
    assert (tmp_path / "decisions" / "pending" / "b.jsonl").exists()
    assert [e.kind for e in log.read("b")].count("confirm") == 1


def test_lookup_cache_sees_decision_change(tmp_path):
    from open_guji_cv.feedback.lookup import _decisions_sig
    (tmp_path / "decisions").mkdir()
    log = EventLog(tmp_path)
    s0 = _decisions_sig(log)
    log.append([_ev("b", 1, "之")])
    assert _decisions_sig(log) != s0


def test_same_id_in_events_and_decisions_not_doubled(tmp_path):
    """切换后旧 events/ 里残留的 confirm 与 decisions/ 同 id：只给一条（events/ 优先）。"""
    (tmp_path / "events").mkdir()
    (tmp_path / "decisions").mkdir()
    d = _ev("b", 1, "之").model_dump(mode="json")
    (tmp_path / "events" / "b.jsonl").write_text(json.dumps(d, ensure_ascii=False) + "\n", encoding="utf-8")
    (tmp_path / "decisions" / "01.jsonl").write_text(json.dumps(event_dict_to_row(d, "w"), ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    assert len(list(iter_event_dicts(tmp_path / "events"))) == 1
    assert len(EventLog(tmp_path).read("b")) == 1


def test_migrated_row_uses_columns_not_envelope():
    """按 u 迁册名的 `~mv` 行（脉经 2:72:11:19 穀，CV4 12-17）：专列是新册名新格号、信封 target 还是旧的——读出要用专列，
    否则 human_chars 的册前缀筛掉它、人裁不生效。没有 migrated_from 的行信封原样（见 test_roundtrip_lossless）。"""
    old = {"id": "evt_keep-human-x_000002", "ts": "2026-12-04T06:19:39Z", "batch": "keep-human-x", "seq": 2, "actor": "user",
           "kind": "confirm", "reviewer": "Sheldon",
           "target": {"step": "seed_admit", "unit": "cell", "key": "02:72:11:19", "book": "02", "page": 72, "col": 11,
                      "slot": 19, "anchor": {"u": 17433}},
           "payload": {"v": "confirm", "shape": "穀", "level": "human", "by": "Sheldon", "channel": "script"}}
    row = _row(old)
    row.update(id=old["id"] + "~mv", book="2", cell_key="2:72:11:19")
    row["extra"]["migrated_from"] = {"id": old["id"], "book": "02", "cellKey": "02:72:11:19"}
    from open_guji_cv.feedback.events import Event
    e = Event.model_validate(row_to_event_dict(row))
    assert (e.target.book, e.target.key, e.target.page, e.target.col, e.target.slot) == ("2", "2:72:11:19", 72, 11, 19)
    assert e.target.anchor == {"u": 17433} and e.payload["shape"] == "穀" and is_user_ruling(e)
    # 没标 migrated_from 的行：信封原样
    row2 = _row(old); row2.update(book="2", cell_key="2:72:11:19")
    assert row_to_event_dict(row2)["target"]["key"] == "02:72:11:19"


def test_submit_rejects_string_slot_in_envelope():
    """CV0 2026-12-23（三史金标 sanshi-gold-1222）：信封 target.slot 写成字符串（"8a"、"7"）写入前就拒，不放宽读口校验。"""
    import pytest
    from open_guji_cv.core.decision_rows import BadDecisionRow, check_decision_row
    from open_guji_cv.datastore.client import decision_submit_input
    base = {"ws": "w", "id": "evt_x_000001", "book": "05", "unit": "cell", "u": 3189, "cell_key": "05:21:8:8a",
            "kind": "confirm", "value": "丈", "level": "human"}
    for bad in ("8a", "7", True, 8.0):
        row = {**base, "extra": {"_ev": {"target": {"key": "05:21:8:8a", "page": 21, "col": 8, "slot": bad}}}}
        with pytest.raises(BadDecisionRow):
            decision_submit_input(row)
    ok = {**base, "extra": {"_ev": {"target": {"key": "05:21:8:8a", "page": 21, "col": 8, "slot": 8}}}}
    check_decision_row(ok)
    assert decision_submit_input(ok)["cellKey"] == "05:21:8:8a"
    check_decision_row({**base, "extra": json.dumps({"_vote": {"char": "丈"}})})   # 没有信封的网站行不查


def test_read_bad_slot_reports_event_file_line(tmp_path):
    """读口遇到格位写成 "8a" 的决定行：报错带事件号、文件名、行号（CV0 2026-12-23）；纯数字字符串照旧放过。"""
    import pytest
    from open_guji_cv.core.decision_rows import decision_events_by_batch
    d = tmp_path / "decisions"
    d.mkdir()
    f = d / "05.jsonl"
    def row(i, slot):
        return {"ws": "w", "id": f"evt_b_{i:06d}", "book": "05", "unit": "cell", "u": i, "cell_key": "05:21:8:8a",
                "kind": "confirm", "value": "丈", "level": "human", "batch": "b", "ts": "2026-12-23T00:00:00Z",
                "extra": {"_ev": {"actor": "user", "seq": i, "target": {"step": "char_decide", "unit": "cell", "key": "05:21:8:8a",
                                                                       "book": "05", "page": 21, "col": 8, "slot": slot},
                                  "p": {"v": "confirm", "shape": "丈", "level": "human"}}}}
    f.write_text(json.dumps(row(1, "8")) + "\n" + json.dumps(row(2, 8)) + "\n", encoding="utf-8")
    assert sum(len(v) for v in decision_events_by_batch(tmp_path, [f]).values()) == 2
    f.write_text(json.dumps(row(1, 8)) + "\n" + json.dumps(row(2, "8a")) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"evt_b_000002.*05\.jsonl 第 2 行.*'8a'"):
        decision_events_by_batch(tmp_path, [f])
