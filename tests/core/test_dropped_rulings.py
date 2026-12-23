"""页表闸丢掉的人裁要报得出来（CV0 2026-12-23，殿本）。"""
import json

from open_guji_cv.core.dropped_rulings import dropped_rulings


def _ev(eid, key, rev, level="human", shape="朱", u=None):
    anchor = {} if rev is None else {"source_rev": rev}
    if u is not None:
        anchor["u"] = u
    book, page, *_ = key.split(":")
    return {"id": eid, "ts": "2026-10-16T00:00:00Z", "batch": "b", "seq": 1, "kind": "confirm",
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
