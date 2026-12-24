"""页表闸丢掉的人裁要报得出来（CV0 2026-12-23，殿本）。"""
import json

from open_guji_cv.core.dropped_rulings import dropped_rulings, dropped_rulings_split


def _ev(eid, key, rev, level="human", shape="朱", u=None, ts="2026-10-16T00:00:00Z"):
    anchor = {} if rev is None else {"source_rev": rev}
    if u is not None:
        anchor["u"] = u
    book, page, *_ = key.split(":")
    return {"id": eid, "ts": ts, "batch": "b", "seq": 1, "kind": "confirm",
            "target": {"step": "s", "unit": "cell", "key": key, "book": book, "page": int(page), "anchor": anchor},
            "payload": {"v": "confirm", "shape": shape, "level": level}}


def _write(tmp_path, evs, yaml="source_rev: 5\n"):
    (tmp_path / "books").mkdir()
    (tmp_path / "books" / "01.yaml").write_text(yaml, encoding="utf-8")
    d = tmp_path / "feedback" / "events"
    d.mkdir(parents=True)
    (d / "b.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in evs), encoding="utf-8")
    return tmp_path / "feedback"


def test_reports_only_uncovered_human_rulings(tmp_path):
    fb = _write(tmp_path, [
        _ev("lost", "01:3:1:1", 2),                                   # 丢、没人顶 → 报
        _ev("migrated", "01:3:1:2", 2), _ev("migrated~r", "01:3:1:2", 5),   # 衍生行顶着
        _ev("by_u", "01:3:1:3", None, u=7), _ev("other", "01:4:1:3", 5, u=7),  # 同 u 有过闸人裁
        _ev("ai", "01:3:1:4", 2, level="ai"),                         # 不是人裁
        _ev("otherbook", "02:3:1:1", 2),
    ])
    dangling, covered = dropped_rulings("01", fb)
    assert [d["id"] for d in dangling] == ["lost"] and covered == 2


def test_no_gate_no_report(tmp_path):
    fb = _write(tmp_path, [_ev("lost", "01:3:1:1", 2)], yaml="title: x\n")
    assert dropped_rulings("01", fb) == ([], 0)


def test_split_separates_conflicting_substitute(tmp_path):
    """顶替行字与被丢人裁不同要单列（CV2 12-24，殿本 01/19 数据里有）；字同的算有顶替，AI 行顶不了。"""
    fb = _write(tmp_path, [
        _ev("lost", "01:3:1:1", 2),                                                  # 悬空
        _ev("mig", "01:3:1:2", 2), _ev("mig~r", "01:3:1:2", 5),                        # 同事件同字：顶替
        _ev("mig2", "01:3:1:5", 2, shape="甲"), _ev("mig2~r", "01:3:1:5", 5, shape="乙"),    # 同事件字不同：冲突
        _ev("by_u", "01:3:1:3", None, u=7, shape="朱"), _ev("other", "01:4:1:3", 5, u=7, shape="朱"),   # 同 u 同字：顶替
        _ev("by_u2", "01:3:1:6", None, u=8, shape="朱"), _ev("other2", "01:4:1:4", 5, u=8, shape="未"),  # 同 u 字不同：冲突
        _ev("ai_sub", "01:3:1:7", None, u=9), _ev("ai_live", "01:4:1:5", 5, level="ai", u=9),          # AI 行顶不了：悬空
    ])
    dang, conflict, same = dropped_rulings_split("01", fb)
    assert sorted(d["id"] for d in dang) == ["ai_sub", "lost"]
    assert sorted(d["id"] for d in conflict) == ["by_u2", "mig2"] and same == 2
    assert dropped_rulings("01", fb)[1] == 4          # 老口径：4 条都算有顶替
    (tmp_path / "x").mkdir()
    assert dropped_rulings_split("01", _write(tmp_path / "x", [_ev("lost", "01:3:1:1", 2)], yaml="title: x\n")) == ([], [], 0)


def test_split_later_vote_by_user_dropped_is_conflict_earlier_is_normal(tmp_path):
    """被丢的票比顶替行晚（用户后点的没生效）→ 冲突；比顶替行早（后来改票）→ 正常更新，不拦（CV4 12-24，殿本 01 实例）。"""
    fb = _write(tmp_path, [
        _ev("late", "01:8:9:12", 2, shape="曰", ts="2026-12-24T07:20:48Z"), _ev("late~u", "01:8:9:12", 5, shape="日", ts="2026-11-18T13:45:26Z"),
        _ev("early", "01:50:6:2", 2, shape="八", ts="2026-09-07T20:30:05Z"), _ev("early~u", "01:50:6:2", 5, shape="人", ts="2026-11-10T01:22:14Z"),
        _ev("nots", "01:9:1:1", 2, shape="甲", ts=None), _ev("nots~u", "01:9:1:1", 5, shape="乙", ts="2026-11-10T01:22:14Z"),
    ])
    dang, conflict, same = dropped_rulings_split("01", fb)
    assert dang == [] and sorted(d["id"] for d in conflict) == ["late", "nots"] and same == 1


def _evt(eid, key, rev, v="confirm", shape="朱", u=None, ts="2026-10-16T00:00:00Z", level="human"):
    e = _ev(eid, key, rev, level=level, shape=shape, u=u)
    e["ts"] = ts
    e["payload"]["v"] = v
    if v != "confirm":
        e["payload"].pop("shape", None)
    return e


def test_split_merges_same_id_and_same_u_rows(tmp_path):
    """同事件副本与同 u 行合起来比字：副本字不同、同 u 另一行同字 → 算顶替同字，不误报「字不同」（CV0 12-24 ③）。"""
    fb = _write(tmp_path, [
        _evt("m", "01:3:1:1", 2, shape="甲", u=7), _evt("m~r", "01:3:1:1", 5, shape="乙", u=7),     # 同事件行字不同
        _evt("o", "01:4:1:1", 5, shape="甲", u=7),                                                      # 同 u 另一行同字
    ])
    dang, conflict, same = dropped_rulings_split("01", fb)
    assert dang == [] and conflict == [] and same == 1


def test_split_held_u_list_from_book_yaml(tmp_path):
    """册 yaml `source_rev_held_u` 里的 u 是书线确认有意挡住的，不算丢（CV0 12-24 ②）。"""
    fb = _write(tmp_path, [_evt("h", "01:3:1:1", 2, u=11), _evt("x", "01:3:1:2", 2, u=12)], yaml="source_rev: 5\nsource_rev_held_u: [11]\n")
    dang, conflict, same = dropped_rulings_split("01", fb)
    assert [d["u"] for d in dang] == [12] and conflict == []


def test_split_ruling_flag_nochar_verdict_counts_cutline_does_not(tmp_path):
    """格级「无字」裁定（unrec／figure／not_a_char／damaged）算裁定：被丢没人顶要拦，被有字行顶替也要报；切线、seg_defect 等切分意见不算（CV0 12-24 ④，CV2）。"""
    fb = _write(tmp_path, [
        _evt("u1", "01:3:1:1", 2, v="unrec", u=21),                                              # 无字裁定，悬空
        _evt("u2", "01:3:1:2", 2, v="unrec", u=22, ts="2026-12-23T00:00:00Z"),                   # 无字裁定，被有字行顶替（更早的有字票）
        _evt("o2", "01:4:1:2", 5, shape="朱", u=22, ts="2026-11-01T00:00:00Z"),
        _evt("cut", "01:3", 2, v="cutline", u=None),                                               # 页级切线（键只有两段）
        _evt("sd", "01:3:1:3", 2, v="seg_defect", u=23),                                           # 切分意见
    ])
    dang, conflict, same = dropped_rulings_split("01", fb)
    ruling = {d["id"]: d["ruling"] for d in dang + conflict}
    assert ruling == {"u1": True, "u2": True, "cut": False, "sd": False}
    assert [d["id"] for d in conflict] == ["u2"]          # 「无字」被有字行顶替：不能放过
