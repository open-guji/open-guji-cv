# -*- coding: utf-8 -*-
"""决定表里册名位数不同（003/03、001/1）按数值认到本册规范名（2026-12-22，康熙 03/04 网站读者票）。

只在读 text_decision 的路上认；旧拼写一册一行告警并计数；同书数值相等的册不止一个就拒认；没有册 yaml 目录时不动；
同 id 去重在认名之前（迁移改名后同一条票不会读两遍）。
"""
from __future__ import annotations

import json
import logging

import pytest

from open_guji_cv.core import decision_rows as D
from open_guji_cv.core.volume_alias import fold_volume, volume_names


def _row(i, book, key, *, level="reader", confirmed=1, kind="confirm", value="内", ts="2026-12-18T07:04:45Z", u=1):
    return {"id": i, "ws": "w", "book": book, "u": u, "cell_key": key, "kind": kind, "value": value, "level": level,
            "confirmed": confirmed, "submitted_by": "member:X", "batch": "web-ballot", "ts": ts, "extra": {}}


def _setup(tmp_path, monkeypatch, vols, rows_by_file):
    books = tmp_path / "books"
    books.mkdir()
    for v in vols:
        (books / f"{v}.yaml").write_text("id: x\n", encoding="utf-8")
    monkeypatch.setattr("open_guji_cv.core.book._workspace_books_dir", lambda: books)
    fb = tmp_path / "fb"
    d = fb / "decisions"
    d.mkdir(parents=True)
    for name, rows in rows_by_file.items():
        (d / name).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    D._FOLD_STATS.clear()
    D._FOLD_LOGGED.clear()
    return fb


def _evs(fb):
    return [e for v in D.decision_events_by_batch(fb).values() for _f, e in v]


def test_fold_volume_states():
    assert fold_volume("003", ["03", "04"]) == ("03", "folded")
    assert fold_volume("03", ["03", "04"]) == ("03", "exact")
    assert fold_volume("001", ["1", "2"]) == ("1", "folded")
    assert fold_volume("002", ["2", "02"]) == ("002", "ambiguous")          # 同书两册数值相等：拒认
    assert fold_volume("vol03", ["03"]) == ("vol03", "unknown")             # 带字母不按数值合并
    assert fold_volume("102", ["02"]) == ("102", "unknown")
    assert fold_volume("003", []) == ("003", "exact")                       # 没册表：不动


def test_text_decision_book_and_key_folded_and_counted(tmp_path, monkeypatch, caplog):
    fb = _setup(tmp_path, monkeypatch, ["03", "04"],
                {"003.jsonl": [_row("cr:1", "003", "003:23:8:24a"), _row("cr:2", "003", "003:23:8:25", level="reader", confirmed=0),
                               _row("cr:3", "03", "03:5:1:1")]})
    with caplog.at_level(logging.WARNING):
        evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:1"]["target"]["book"] == "03" and evs["cr:1"]["target"]["key"] == "03:23:8:24a"
    assert evs["cr:3"]["target"]["key"] == "03:5:1:1"                       # 本来就对的不动
    rep = D.volume_fold_report(fb)
    assert rep["folded"][("003", "03")] == [2, 1]                           # 2 条，其中 1 条是人裁（reader+confirmed）
    assert sum("[册名按数值认] 决定表里册名 003" in r.message for r in caplog.records) == 1     # 一册一行，不重复


def test_ambiguous_refused_and_unknown_counted(tmp_path, monkeypatch, caplog):
    fb = _setup(tmp_path, monkeypatch, ["2", "02"], {"a.jsonl": [_row("cr:1", "002", "002:1:1:1"), _row("cr:2", "009", "009:1:1:1", level="human")]})
    with caplog.at_level(logging.WARNING):
        evs = {e["id"]: e for e in _evs(fb)}
    assert evs["cr:1"]["target"]["key"] == "002:1:1:1"                      # 拒认，原样
    rep = D.volume_fold_report(fb)
    assert rep["ambiguous"]["002"] == [1, 1] and rep["unknown"]["009"] == [1, 1]
    assert any(r.levelno == logging.ERROR and "拒认" in r.message for r in caplog.records)


def test_no_books_dir_is_noop(tmp_path, monkeypatch):
    fb = _setup(tmp_path, monkeypatch, [], {"a.jsonl": [_row("cr:1", "003", "003:1:1:1")]})
    monkeypatch.setattr("open_guji_cv.core.book._workspace_books_dir", lambda: None)
    assert _evs(fb)[0]["target"]["key"] == "003:1:1:1"


def test_same_id_read_once_after_rename(tmp_path, monkeypatch):
    """迁移前后同一条票（同 id）分在两个文件里：只读一遍，不重复。"""
    fb = _setup(tmp_path, monkeypatch, ["03"],
                {"003.jsonl": [_row("cr:1", "003", "003:23:8:24a")], "03.jsonl": [_row("cr:1", "03", "03:23:8:24a")]})
    assert [e["id"] for e in _evs(fb)] == ["cr:1"]


def test_cached_rows_not_mutated(tmp_path, monkeypatch):
    """target 先复制再改：表行缓存里的信封不能被改（二次读仍能正确认名）。"""
    r = _row("cr:1", "003", "003:23:8:24a")
    r["extra"] = {"_ev": {"actor": "user", "seq": 1, "target": {"step": "seed_admit", "unit": "cell", "key": "003:23:8:24a", "book": "003"},
                          "p": {"v": "confirm", "shape": "内", "level": "human"}}}
    fb = _setup(tmp_path, monkeypatch, ["03"], {"003.jsonl": [r]})
    a = _evs(fb)[0]
    b = _evs(fb)[0]
    assert a["target"]["key"] == b["target"]["key"] == "03:23:8:24a" and a["target"]["book"] == "03"


def test_human_chars_sees_folded_volume(tmp_path, monkeypatch):
    """端到端：读者票写在 003，册 yaml 是 03，human_chars 读 03 册时拿得到这条人裁。"""
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import human_chars
    fb = _setup(tmp_path, monkeypatch, ["03"], {"003.jsonl": [_row("cr:1", "003", "003:23:8:24")]})
    got = human_chars("03", EventLog(fb), stale={})
    assert got.get("03:23:8:24") == "内"


def test_engine_tail_reports_fold_and_unmatched(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.core.engine import Engine
    fb = _setup(tmp_path, monkeypatch, ["03"], {"a.jsonl": [_row("cr:1", "003", "003:1:1:1"), _row("cr:2", "009", "009:1:1:1", level="human")]})
    _evs(fb)
    lines: list[str] = []
    Engine._log_volume_fold(NS(log=lines.append))
    assert any("[册名按数值认] 003→03 共 1 条（人裁/AI 裁 1）" in x for x in lines)
    assert any("[册名对不上]" in x and "009 共 1 条" in x for x in lines)


def test_machine_level_rows_not_folded_only_counted(tmp_path, monkeypatch):
    """机器级旧票（脉经 02…06 约 990 条）不按数值认，照旧读不到，只计数；human/reader/ai 级才认。"""
    m = _row("m:1", "02", "02:1:1:1", level="machine", confirmed=1)
    h = _row("h:1", "002", "002:1:1:2", level="human")
    a = _row("a:1", "002", "002:1:1:3", level="ai")
    fb = _setup(tmp_path, monkeypatch, ["2", "3"], {"a.jsonl": [m, h, a]})
    evs = {e["id"]: e for e in _evs(fb)}
    assert evs["m:1"]["target"]["key"] == "02:1:1:1"
    assert evs["h:1"]["target"]["key"] == "2:1:1:2" and evs["a:1"]["target"]["key"] == "2:1:1:3"
    rep = D.volume_fold_report(fb)
    assert rep["machine_unfolded"][("02", "2")][0] == 1 and rep["folded"][("002", "2")][0] == 2
