# -*- coding: utf-8 -*-
"""读口并 decisions/ 的提速（2026-12-17，GM2 报殿本收单慢）：文件按字符串键排序与原 Path 排序同序、
`iter_all` 只扫一次 decisions/、并入的决定事件快拷贝与 `model_copy(deep=True)` 等价且不串回缓存。"""
from __future__ import annotations

import json
from pathlib import Path

from open_guji_cv.core import decision_rows as DR
from open_guji_cv.core.decision_rows import decision_files, event_dict_to_row
from open_guji_cv.feedback import events as EV
from open_guji_cv.feedback.events import EventLog, EventTarget, make_event


def _write_decisions(root: Path, name: str, evs, pending: bool = False) -> None:
    d = DR.decisions_dir(root) / (DR.PENDING_DIRNAME if pending else "")
    d.mkdir(parents=True, exist_ok=True)
    with open(d / name, "w", encoding="utf-8") as f:
        for e in evs:
            f.write(json.dumps(event_dict_to_row(e.model_dump(mode="json"), "w"), ensure_ascii=False) + "\n")


def _conf(batch, seq, shape, anchor=None):
    return make_event(batch, seq, "confirm",
                      EventTarget(step="seed_admit", unit="cell", key=f"01:1:1:{seq}", book="01", anchor=anchor),
                      {"v": "confirm", "shape": shape, "level": "human", "by": "u@x", "channel": "console",
                       "nested": {"a": [1, {"b": 2}]}})


def test_decision_files_order_matches_path_sort(tmp_path):
    names = ["b.jsonl", "A.jsonl", "a-1.jsonl", "a_1.jsonl", "a.jsonl", "Z9.jsonl", "全唐文.jsonl", "10.jsonl", "9.jsonl"]
    for n in names:
        _write_decisions(tmp_path, n, [])
    for n in ("p2.jsonl", "P1.jsonl"):
        _write_decisions(tmp_path, n, [], pending=True)
    d = DR.decisions_dir(tmp_path)
    want = sorted(d.glob("*.jsonl")) + sorted((d / DR.PENDING_DIRNAME).glob("*.jsonl"))
    assert decision_files(tmp_path) == want
    sig = DR.decision_files_sig(tmp_path)
    assert [s[0] for s in sig] == [str(p) for p in want]
    assert all(s[1:] == (p.stat().st_size, p.stat().st_mtime_ns) for s, p in zip(sig, want))


def test_iter_all_and_read_copies(tmp_path):
    log = EventLog(tmp_path)
    log.append([make_event("B1", 1, "cutline", EventTarget(step="row_segment", key="01:1:1", book="01"), {"x": 1})])
    _write_decisions(tmp_path, "B1.jsonl", [_conf("B1", 2, "今", {"u": 5, "bbox": [1, 2, 3, 4]})])
    _write_decisions(tmp_path, "B2.jsonl", [_conf("B2", 1, "之")])
    EV._DECISION_CACHE.clear()
    all_ = list(log.iter_all())
    assert [(e.batch, e.seq) for e in all_] == [("B1", 1), ("B1", 2), ("B2", 1)]
    assert [e.model_dump() for e in all_] == [e.model_dump() for b in log.batches() for e in log.read(b)]
    shared = log._decision_events()["B1.jsonl"][0]
    got = next(e for e in all_ if e.seq == 2 and e.batch == "B1")
    ref = shared.model_copy(deep=True)
    assert got == ref and got.model_fields_set == ref.model_fields_set
    assert got.target.model_fields_set == ref.target.model_fields_set and got is not shared
    got.payload["nested"]["a"][1]["b"] = 99            # 改拷贝不串回缓存
    got.target.anchor["bbox"].append(5)
    assert shared.payload["nested"]["a"][1]["b"] == 2 and shared.target.anchor["bbox"] == [1, 2, 3, 4]


def test_iter_all_scans_decisions_once(tmp_path, monkeypatch):
    log = EventLog(tmp_path)
    for i in range(5):
        _write_decisions(tmp_path, f"B{i}.jsonl", [_conf(f"B{i}", 1, "今")])
    n = {"calls": 0}
    real = DR.decision_files

    def counting(root):
        n["calls"] += 1
        return real(root)
    monkeypatch.setattr(DR, "decision_files", counting)
    EV._DECISION_CACHE.clear()
    assert len(list(log.iter_all())) == 5
    assert n["calls"] == 1                     # 只在缓存不中时扫一次（签名走 decision_files_sig）
    assert len(list(log.iter_all())) == 5
    assert n["calls"] == 1


def test_subclass_logs_ignore_decisions(tmp_path):
    """子类日志（vis_glyph/、wenyi/、rulings/）不得并入 feedback/decisions/ 批名或触发 open_store FileNotFoundError（#32248）。"""
    from open_guji_cv.feedback import vis_glyph as VG, wenyi as WY
    from open_guji_cv.feedback.rulings import RulingLog

    _write_decisions(tmp_path, "dec-only.jsonl", [_conf("dec-only", 1, "今")])
    EV._DECISION_CACHE.clear()
    VG._STORES.clear()
    WY._STORES.clear()

    assert "dec-only" in EventLog(tmp_path).batches()
    for log in (VG.VisGlyphLog(tmp_path), WY.WenyiLog(tmp_path), RulingLog(tmp_path)):
        assert log.batches() == []
        assert list(log.iter_all(raw=True)) == []
        assert log.read("dec-only", raw=True) == []
        assert log.read_cached("dec-only") == []
    # open_store 在只有 decisions/、没有 vis_glyph/ 或 wenyi/ 目录时不得抛 FileNotFoundError
    vg = VG.open_store(tmp_path)
    wy = WY.open_store(tmp_path)
    assert vg.cache_pin() == "" and wy.cache_pin() == ""

