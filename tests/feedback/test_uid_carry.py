# -*- coding: utf-8 -*-
"""重切过、还没进身份账的页：按位置把旧 u 认到现格（`feedback/uid_carry`，用户 2027-01-01「微小的切换 uid 不变、字不重审」）。"""
from __future__ import annotations

import json
from types import SimpleNamespace as N

import pytest

from open_guji_cv.feedback import bindings as B
from open_guji_cv.feedback import uid_carry as C

W = 1000


def _box(i, dy=0.0, h=95):
    return [100.0, 100.0 * i + dy, 290.0, 100.0 * i + dy + h]


OLD = [(10 + i, tuple(_box(i))) for i in range(1, 9)]


def _cur(**over):
    cur = {(1, i, ""): [_box(i)] for i in range(1, 9)}
    cur.update(over.get("set", {}))
    for k in over.get("drop", ()):
        del cur[k]
    return cur


def test_small_move_keeps_u():
    got = C.match_cells(OLD, _cur(set={(1, 3, ""): [_box(3, 12)], (1, 4, ""): [_box(4, 12)]}))
    assert got == {(1, i, ""): 10 + i for i in range(1, 9)}


def test_split_is_left_for_review():
    got = C.match_cells(OLD, _cur(set={(1, 3, "a"): [_box(3, 0, 60)], (1, 3, "b"): [_box(3, 62, 33)]}, drop=[(1, 3, "")]))
    assert (1, 3, "a") not in got and (1, 3, "b") not in got and len(got) == 7


def test_merge_is_left_for_review():
    got = C.match_cells(OLD, _cur(set={(1, 3, ""): [_box(3, 0, 170)]}, drop=[(1, 4, "")]))
    assert (1, 3, "") not in got and len(got) == 6


def test_unmoved_cell_with_overlapping_neighbour_is_kept():
    """长笔画的字框盖住下一格大半（漢書 01:33:2:12）：两版都这样，框没动，不算拆。"""
    old = [(u, b) if u != 13 else (13, (100.0, 300.0, 290.0, 480.0)) for u, b in OLD]
    got = C.match_cells(old, _cur(set={(1, 3, ""): [[100.0, 300.0, 290.0, 480.0]]}))
    assert got[(1, 3, "")] == 13 and got[(1, 4, "")] == 14


def test_half_cell_shift_is_not_guessed():
    got = C.match_cells(OLD, _cur(set={(1, 3, ""): [_box(3, 48)]}))
    assert (1, 3, "") not in got


def test_other_image_gives_nothing():
    assert C.match_cells(OLD, {k: [[b[0][0] + 400, b[0][1], b[0][2] + 400, b[0][3]]] for k, b in _cur().items()}) == {}


def test_ledger_frame_is_mirrored_to_page_frame():
    """账里的框是左上原点，产物是右上原点：不翻过来，第一列会和最后一列对上。"""
    (_u, b), = C.to_page_frame([(5, (709.0, 100.0, 899.0, 195.0))], W)
    assert b == (100.0, 100.0, 290.0, 195.0)


@pytest.fixture
def recut(tmp_path, monkeypatch):
    """账里有旧切分；现行切分第 3、4 格切线挪了 20 像素，还没入账。"""
    (tmp_path / "uid").mkdir()
    boxes = {f"1:2:1:{i}": [W - 1 - 290, 100 * i, 190, 95] for i in range(1, 9)}
    row = {"page": 2, "cells_sha": "old+p", "map": {k: 10 + i for i, k in enumerate(boxes, 1)}, "boxes": boxes}
    (tmp_path / "uid" / "1.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    cells = [N(slot=i, sub=None, kind="char", quad_page=None) for i in range(1, 9)]
    for c in cells:
        x0, y0, x1, y1 = _box(c.slot, 20 if c.slot in (3, 4) else 0)
        c.quad_page = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    page = N(columns=[N(col=1, cells=cells)])
    monkeypatch.setattr("open_guji_cv.core.workspace.feedback_root", lambda: tmp_path)
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", 0.0, float("inf"), page)])
    monkeypatch.setattr("open_guji_cv.products.alt_view.alt_cols_of", lambda *a, **k: frozenset())
    store = N(read=lambda *a, **k: None, read_raw=lambda *a, **k: {"borders": {"width": W}})
    return store, N(get=lambda *a, **k: None)


def _ev(u, actor="user", level="human", bbox=None, eid="e1", key="1:2:1:3"):
    anchor = {"u": u, **({"bbox": bbox} if bbox else {})}
    return N(id=eid, ts="2026-12-01T00:00:00Z", actor=actor, kind="confirm", payload={"level": level, "shape": "天"}, batch="b", seq=1,
             target=N(key=key, anchor=anchor, step="seed_admit", unit="cell"))


def _rows(recut, ev, sha="new+p"):
    store, cache = recut
    um = B.page_umap("1", 2, [ev], sha, store)
    return um, B.compute_page("1", 2, [ev], store=store, cache=cache, backfill={}, umap=um, u_prefer=True)


def test_human_ruling_survives_recut_before_ledger(recut):
    um, rows = _rows(recut, _ev(13))
    assert isinstance(um, B.CarriedUmap) and um["1:2:1:3"] == 13
    assert rows[0]["status"] == "valid" and rows[0]["bound"] == "1:2:1:3" and rows[0]["anchor"] == "u"


def test_exact_ledger_row_still_wins(recut):
    store, _ = recut
    um = B.page_umap("1", 2, [_ev(13)], "old+p", store)
    assert type(um) is dict and len(um) == 8


def test_ai_pin_with_same_u_survives_drift(recut):
    _um, rows = _rows(recut, _ev(13, actor="model", level="ai", bbox=_box(3)))
    assert rows[0]["status"] == "valid" and rows[0]["warn"] == "pos_drift"


def test_ai_pin_of_another_u_still_reviewed(recut):
    _um, rows = _rows(recut, _ev(14, actor="model", level="ai", bbox=_box(3)))
    assert rows[0]["status"] == "review"


def test_cell_not_carried_goes_to_review(recut):
    """认不准的格（票上的 u 不在认到的里面）：整页没入账，照旧转待审，不按框硬认。"""
    _um, rows = _rows(recut, _ev(99, bbox=_box(5), key="1:2:1:5"))
    assert rows[0]["status"] == "review"
