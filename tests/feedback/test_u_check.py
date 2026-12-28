# -*- coding: utf-8 -*-
"""按框绑上的人裁，票上的 u 与那一格的 u 不同 → 转待审（`bindings._u_check`，CV0 2026-12-28，脉经 1:11 u969）。"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.feedback.bindings import _old_u_by_cell, _u_check
from open_guji_cv.feedback.rulings import UidLedger, ledger_box

#: 现行格网：一列 6 格 `{(列, 格, 子格): (框, 类)}`
CUR = {(1, i, ""): ([100, 100 * i, 290, 100 * i + 95], "char") for i in range(1, 7)}
#: 账里旧切分的框（同一张图，字框比现格小一点）
OLD = [(10 + i, (105.0, 100.0 * i + 3, 285.0, 100.0 * i + 90)) for i in range(1, 7)]


def _ev(u, eid="e1", actor="user"):
    return SimpleNamespace(id=eid, actor=actor, payload={"level": "human"},
                           target=SimpleNamespace(key="1:2:1:2", anchor={"u": u, "bbox": [100, 200, 290, 295]}))


def _row(eid="e1"):
    return {"event": eid, "bound": "1:2:1:2", "status": "valid"}


def test_ticket_of_another_u_goes_to_review():
    rows = [_row()]
    _u_check(rows, [_ev(14)], {}, CUR, OLD, page_in_ledger=True)
    assert rows[0]["status"] == "review" and rows[0]["why"] == "u_conflict" and rows[0]["cell_u"] == [12]


def test_same_u_stays():
    rows = [_row()]
    _u_check(rows, [_ev(12)], {}, CUR, OLD, page_in_ledger=True)
    assert rows[0]["status"] == "valid" and "u_check" not in rows[0]


def test_current_ledger_wins_over_old_boxes():
    rows = [_row()]
    _u_check(rows, [_ev(14)], {"1:2:1:2": 14}, CUR, OLD, page_in_ledger=True)
    assert rows[0]["status"] == "valid"


def test_other_image_boxes_are_not_used():
    """旧账框和现行格网对不上（换过页图）→ 不反查；整页缺账、这页进过账 → 待审。"""
    shifted = [(u, (b[0] + 130, b[1] + 260, b[2] + 130, b[3] + 260)) for u, b in OLD]
    assert _old_u_by_cell(shifted, CUR) == {}
    rows = [_row()]
    _u_check(rows, [_ev(12)], {}, CUR, shifted, page_in_ledger=True)
    assert rows[0]["status"] == "review" and rows[0]["why"] == "u_unverifiable"


def test_page_never_ledgered_only_marks():
    rows = [_row()]
    _u_check(rows, [_ev(12)], {}, CUR, [], page_in_ledger=False)
    assert rows[0]["status"] == "valid" and rows[0]["u_check"] == "unverified"


def test_cell_missing_from_current_ledger_only_marks():
    rows = [_row()]
    _u_check(rows, [_ev(12)], {"1:2:1:1": 11}, CUR, [], page_in_ledger=True)
    assert rows[0]["status"] == "valid" and rows[0]["u_check"] == "unverified"


def test_model_ruling_is_left_alone():
    rows = [_row()]
    _u_check(rows, [_ev(14, actor="model")], {}, CUR, OLD, page_in_ledger=True)
    assert rows[0]["status"] == "valid"


def test_ledger_boxes_are_xywh(tmp_path):
    assert ledger_box([2189, 687, 191, 186]) == (2189.0, 687.0, 2380.0, 873.0)
    assert ledger_box([1, 2, 0, 3]) is None and ledger_box(None) is None
    (tmp_path / "uid").mkdir()
    (tmp_path / "uid" / "1.jsonl").write_text(
        '{"page": 2, "cells_sha": "a+b", "map": {"1:2:1:1": 5}, "boxes": {"1:2:1:1": [900, 10, 100, 90]}}\n',
        encoding="utf-8")
    led = UidLedger(tmp_path)
    assert led.has_page("1", 2) and not led.has_page("1", 3)
    assert led.last_boxes("1", 2) == [(5, (900.0, 10.0, 1000.0, 100.0))]


def test_real_ledger_row_format(tmp_path):
    """manager 写出的一行原样（`guji uid` 的账行，框是 `[x, y, w, h]`，页中部 x 大于 w、y 大于 h）：读出来的框得是正的。"""
    (tmp_path / "uid").mkdir()
    (tmp_path / "uid" / "1.jsonl").write_text(
        '{"id":"uid-01-p0011-aaaaaaaaaaaa","kind":"uid_ledger","v":1,"ts":"2026-11-27T04:16:00Z","src":"promote",'
        '"book":"1","page":11,"target":{"book":"1"},"cells_sha":"aa+bb",'
        '"map":{"1:11:1:1":842,"1:11:1:2":843},'
        '"boxes":{"1:11:1:1":[2189,687,191,186],"1:11:1:2":[2191,861,187,171]},"lineage":[]}\n', encoding="utf-8")
    assert UidLedger(tmp_path).last_boxes("1", 11) == [(842, (2189.0, 687.0, 2380.0, 873.0)),
                                                      (843, (2191.0, 861.0, 2378.0, 1032.0))]
