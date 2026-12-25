# -*- coding: utf-8 -*-
import json
from pathlib import Path

from open_guji_cv.core.event_files import RevGate
from open_guji_cv.core.ruling_pos import IOU_SAME, POS_CONTAIN, POS_IOU_MIN, pos_check
from open_guji_cv.eval import decide_stats as ds


def test_ruling_pos_constants_match_guji_manager():
    from guji_manager.uid import match
    assert POS_IOU_MIN == match.IOU_MIN
    assert IOU_SAME == match.IOU_SAME
    assert POS_CONTAIN == match.CONTAIN


def test_pos_check_states():
    cur = {
        "01:1:1:1": [0, 0, 10, 10],
        "01:1:1:2": [0, 20, 10, 30],
    }
    assert pos_check(None, cur)[0] == "none"
    assert pos_check([0, 0, 10, 10], cur) == ("same", "01:1:1:1", 1.0)
    # IoU = 70 / (100 + 100 - 70) ≈ 0.5385 ∈ [0.5, 0.85) → drift
    st, key, iou = pos_check([0, 0, 10, 10], {"01:1:1:1": [0, 3, 10, 13]})
    assert st == "drift" and key == "01:1:1:1" and 0.5 <= iou < 0.85
    # 一拆二 → split_merge
    assert pos_check([0, 0, 10, 30], cur)[0] == "split_merge"
    # 无重合 → mismatch
    assert pos_check([100, 100, 110, 110], cur) == ("mismatch", None, 0.0)


def test_revgate_allow_u_strict_rules(tmp_path: Path):
    books = tmp_path / "books"
    fb = tmp_path / "feedback"
    (books).mkdir()
    (fb / "uid").mkdir(parents=True)
    (books / "01.yaml").write_text("source_rev: 5\n", encoding="utf-8")
    ledger = fb / "uid" / "01.jsonl"
    ledger.write_text(json.dumps({"page": 1, "map": {"01:1:1:1": 101, "01:1:1:2": 102, "01:1:1:3": 102}}) + "\n", encoding="utf-8")

    # 缺省 allow_u=False → 保持旧行为（拒绝无 source_rev）
    g_off = RevGate(books, feedback_dir=fb)
    tgt_ok = {"key": "01:1:1:1", "anchor": {"u": 101}}
    assert not g_off.admits("confirm", tgt_ok)

    # 开启 allow_u=True → 唯一 u 且同格号才放行
    g_on = RevGate(books, feedback_dir=fb, allow_u=True)
    assert g_on.admits("confirm", tgt_ok)
    assert g_on.admitted_by_u == {"01": 1}
    # u 指向不同格号 → 拒
    assert not g_on.admits("confirm", {"key": "01:1:1:9", "anchor": {"u": 101}})
    # u 歧义（两格） → 拒
    assert not g_on.admits("confirm", {"key": "01:1:1:2", "anchor": {"u": 102}})
    # 明确错误 source_rev 绝不走 u 兜底 → 拒
    assert not g_on.admits("confirm", {"key": "01:1:1:1", "anchor": {"u": 101, "source_rev": 4}})
    # 无 u → 拒
    assert not g_on.admits("confirm", {"key": "01:1:1:1", "anchor": {}})


def test_decide_stats_reads_ruling_pos_json(tmp_path: Path):
    b = tmp_path / "bk"
    cd = b / "char_decide"
    cd.mkdir(parents=True)
    (cd / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "columns": []}}), encoding="utf-8")
    (cd / "_ruling_pos.json").write_text(json.dumps({"mismatch_cells": 2, "none_cells": 5, "total": 40}), encoding="utf-8")
    st = ds.decide_stats(b)
    assert st[("decide_evidence", "ruling_pos_mismatch_cells")].value == 2
    assert st[("decide_evidence", "ruling_pos_none_cells")].value == 5
    tvq = {x["tag"]: x for x in ds.to_tvq("bk", "01", st, "2026-12-25T22:00:00Z")}
    assert tvq["BOOK.bk.01.DEC.RULING_POS_MISMATCH_CELLS"]["value"] == 2
    assert tvq["BOOK.bk.01.DEC.RULING_POS_NONE_CELLS"]["value"] == 5
