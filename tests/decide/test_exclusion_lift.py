# -*- coding: utf-8 -*-
"""排除失效名单（CV0 2049，GM3 12-28）：人裁排除行的格，manager 现算的失效名单里有、按册＋u 对得上的，Step7 不按名单排除；
名单缺、坏、过旧就停；只有含失效格的页指纹变。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import test_exclusion_page_gate as g
from open_guji_cv.clustering import exclusion_lift as el
from open_guji_cv.clustering.exclusions import load_exclusions
from open_guji_cv.feedback import bindings, rulings
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.steps import seed_admit_lift

pytestmark = pytest.mark.usefixtures("seed_admit_switches_off")
U = 424242


@pytest.fixture(autouse=True)
def _no_provider(monkeypatch):
    """环境里装了 manager（cv-tests 就装）时，它的插件会注册现算入口、把缺的坏的名单当场补好；这里测的是没有现算入口时要停。"""
    monkeypatch.setattr(el, "PROVIDER", None)


def _write_lift(tmp_path, cells=None, age_h=0.0, sha=None, raw=None):
    ex = tmp_path / "crop_exclusions.jsonl"
    p = el.lift_path(ex)
    if raw is not None:
        p.write_text(raw, encoding="utf-8")
        return
    made = (datetime.now(timezone.utc) - timedelta(hours=age_h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    p.write_text(json.dumps({"schema": 1, "made_at": made, "exclusions_sha256": sha if sha is not None else el.file_sha(ex),
                             "cells": cells if cells is not None else [{"id": g.CID, "u": U, "why": "text_char"}]}), encoding="utf-8")


def _state(monkeypatch):
    monkeypatch.setattr(seed_admit_lift, "page_state", lambda *a, **k: ("c", "p"))


def _human_row():
    return {"instance_id": g.CID, "origin": "human", "reason": "figure", "evidence": ["figure"]}


def test_lifted_cell_not_excluded(tmp_path, monkeypatch):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text(json.dumps(_human_row(), ensure_ascii=False) + "\n", encoding="utf-8")
    _write_lift(tmp_path)
    _state(monkeypatch)
    monkeypatch.setattr(rulings.UidLedger, "lookup", lambda self, b, pg, s: {g.CID: U})
    rec, _ = g._run(tmp_path, monkeypatch, _human_row())
    assert not g._excluded(rec)


def test_not_lifted_when_u_differs(tmp_path, monkeypatch):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text(json.dumps(_human_row(), ensure_ascii=False) + "\n", encoding="utf-8")
    _write_lift(tmp_path, cells=[{"id": g.CID, "u": U + 1}])
    _state(monkeypatch)
    monkeypatch.setattr(rulings.UidLedger, "lookup", lambda self, b, pg, s: {g.CID: U})
    with pytest.raises(el.ExclusionLiftError, match="对不上 u"):
        g._run(tmp_path, monkeypatch, _human_row())          # 对不上 u 不猜格号、也不照旧排除（会抹成 □）：停下这一册


@pytest.mark.parametrize("kw", [dict(age_h=13), dict(sha="0" * 64), dict(raw="{坏")])
def test_stale_or_bad_stops(tmp_path, monkeypatch, kw):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text(json.dumps(_human_row(), ensure_ascii=False) + "\n", encoding="utf-8")
    _write_lift(tmp_path, **kw)
    _state(monkeypatch)
    monkeypatch.setattr(rulings.UidLedger, "lookup", lambda self, b, pg, s: {g.CID: U})
    with pytest.raises(el.ExclusionLiftError):
        g._run(tmp_path, monkeypatch, _human_row())


def test_missing_stops_only_when_page_has_excluding_row(tmp_path):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    human = {g.CID: _human_row()}
    with pytest.raises(el.ExclusionLiftError):
        el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})          # 有人裁排除行、没有失效名单
    assert el.lifted_on_page(g.BOOK, g.PAGE, ex, {g.CID: {**g._row(), "origin": "pipeline-suspect"}}, {}) == (frozenset(), [])   # 重放不排除的来源：不要求
    assert el.lifted_on_page(g.BOOK, g.PAGE + 1, ex, human, {}) == (frozenset(), [])           # 别的页：不要求


def test_token_only_for_pages_with_cells(tmp_path):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    _write_lift(tmp_path, cells=[{"id": f"{g.BOOK}:{g.PAGE}:1:2", "u": 1}])
    assert el.page_token("char_decide", g.BOOK, g.PAGE, ex)
    assert el.page_token("char_decide", g.BOOK, g.PAGE + 1, ex) is None
    assert el.page_token("cell_state", g.BOOK, g.PAGE, ex) is None
    assert el.page_token("char_decide", "other", g.PAGE, ex) is None


def test_provider_regenerates_missing_and_stale(tmp_path):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    human = {g.CID: _human_row()}
    calls = []

    def provider(path):
        calls.append(path)
        _write_lift(tmp_path)
    el.register_provider(provider)
    try:
        ok, bad = el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})          # 缺：现算
        assert ok == {g.CID} and len(calls) == 1
        _write_lift(tmp_path, age_h=13)
        el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})                    # 过旧：重算
        assert len(calls) == 2
        el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})                    # 新鲜：不再算
        assert len(calls) == 2
    finally:
        el.register_provider(None)


def test_provider_failure_or_not_registered_stops(tmp_path):
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    human = {g.CID: _human_row()}
    el.register_provider(None)
    with pytest.raises(el.ExclusionLiftError):                       # 没注册现算入口：缺就停
        el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})

    def broken(path):
        raise RuntimeError("现算失败")
    el.register_provider(broken)
    try:
        with pytest.raises(RuntimeError):                            # 现算失败：原样抛出，停
            el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})
        el.register_provider(lambda path: None)                      # 现算了但没写出可读的名单：仍停
        with pytest.raises(el.ExclusionLiftError):
            el.lifted_on_page(g.BOOK, g.PAGE, ex, human, {g.CID: U})
    finally:
        el.register_provider(None)


def test_rule_row_page_needs_lift_too():
    """规则行（版心列 not_text 等）所在页同样要有新鲜的失效名单（总管 12-28：任何原因的排除行，书文有真字都不许静默变 □）。"""
    from open_guji_cv.clustering.exclusion_lift import page_needs_lift
    recs = {"01:119:1:1": {"origin": "rule", "reason": "not_text"}, "01:5:1:1": {"origin": "pipeline", "reason": "not_text"},
            "01:6:1:1": {"origin": "gate", "reason": "crop_defect"}, "01:7:1:1": {"origin": "pipeline-suspect", "reason": "crop_defect"}}
    assert page_needs_lift(recs, 119) and page_needs_lift(recs, 5) and page_needs_lift(recs, 6)   # human/rule/gate/pipeline 都算
    assert not page_needs_lift(recs, 7)                                                           # pipeline-suspect 重放不排除


def test_id_gone_from_cut_is_skipped_not_stopped(tmp_path):
    """名单格号现行切分里已经没有（三国志07:20:1:2，该列无格）：跳过记下，不停本页；格号还在就停。"""
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    _write_lift(tmp_path)
    recs = {g.CID: _human_row()}
    assert el.lifted_on_page(g.BOOK, g.PAGE, ex, recs, {}, cur_ids={f"{g.BOOK}:{g.PAGE}:2:1"}) == (frozenset(), [g.CID])
    with pytest.raises(el.ExclusionLiftError, match="对不上 u"):
        el.lifted_on_page(g.BOOK, g.PAGE, ex, recs, {}, cur_ids={g.CID})


def _column(slots_y):
    cells = [CellRec(slot=s, pos=s, order=i + 1, y0=y, y1=y + 90, x0=0, x1=90, kind="char", ink_ratio=0.1)
             for i, (s, y) in enumerate(slots_y)]
    return ColumnCells(col=1, ok=True, n_body_slots=len(cells), cells=cells)


class _Ctx:
    store = None

    def __init__(self, cells):
        self.book = type("B", (), {"id": g.BOOK})()
        self._cells = cells

    def product(self, kind, page):
        return self._cells


def test_umap_borrowed_by_position_for_alt_trial(tmp_path, monkeypatch):
    """备选切法试算时账里没有 `@alt` 状态：按格的位置从主切法状态借 u，不按格号借（格号在两套里错一格）。"""
    main = _column([(1, 0), (2, 100), (3, 200)])
    alt = _column([(1, 0), (3, 100), (4, 200)])          # 同一位置的格，号不同
    cells = PageCells(page=g.PAGE, period=100.0, ref_w=90.0, columns=[main], alt_columns=[alt])
    (tmp_path / "uid").mkdir()
    pre = f"{g.BOOK}:{g.PAGE}:1:"
    (tmp_path / "uid" / f"{g.BOOK}.jsonl").write_text(json.dumps(
        {"v": 1, "book": g.BOOK, "page": g.PAGE, "cells_sha": "c+p", "map": {pre + "2": 7, pre + "3": 8}}) + "\n"
        + json.dumps({"v": 1, "book": g.BOOK, "page": g.PAGE, "cells_sha": "old+p", "map": {pre + "1": 99}}) + "\n",
        encoding="utf-8")
    monkeypatch.setattr(seed_admit_lift, "feedback_root", lambda: tmp_path)
    monkeypatch.setattr(seed_admit_lift, "page_state", lambda *a, **k: ("c@alt1", "p"))
    monkeypatch.setattr(seed_admit_lift, "alt_cols_of", lambda *a, **k: frozenset({1}))
    umap, ids = seed_admit_lift.lift_umap(_Ctx(cells), g.PAGE)
    assert umap == {pre + "3": 7, pre + "4": 8}          # 重切过的状态（old+p）不借
    assert ids == {pre + "1", pre + "3", pre + "4"}


def test_u_moved_to_other_id_while_old_id_has_cell_stops(tmp_path):
    """拆格后名单项的 u 挪到了别的格号、原格号还有格（三国志07:163:1:3）：停本页，不静默把原格抹成 □。"""
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    pre = f"{g.BOOK}:{g.PAGE}:1:"
    _write_lift(tmp_path, cells=[{"id": pre + "3", "u": 7}])
    recs = {g.CID: _human_row()}
    with pytest.raises(el.ExclusionLiftError, match="现在在"):
        el.lifted_on_page(g.BOOK, g.PAGE, ex, recs, {pre + "4": 7, pre + "3": 9}, cur_ids={pre + "3", pre + "4"})
    # 原格号已经没有格了：照 u 放开新格号
    assert el.lifted_on_page(g.BOOK, g.PAGE, ex, recs, {pre + "4": 7}, cur_ids={pre + "4"}) == (frozenset({pre + "4"}), [])
    # 原格号被名单里另一项按 u 放开了：没有格会被抹掉，不停
    _write_lift(tmp_path, cells=[{"id": pre + "3", "u": 7}, {"id": pre + "2", "u": 9}])
    ok, _ = el.lifted_on_page(g.BOOK, g.PAGE, ex, recs, {pre + "4": 7, pre + "3": 9}, cur_ids={pre + "3", pre + "4"})
    assert ok == {pre + "3", pre + "4"}


def test_volume_matched_by_number(tmp_path):
    """名单里册号写成 030:／vol30:，本册叫 30：照样认（CV0 12-29，殿本 14 格被静默排除成空）。"""
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    recs = {"030:5:1:2": {"origin": "human", "reason": "figure"}}
    for listed in ("030:5:1:2", "vol30:5:1:2", "v2:030:5:1:2"):
        _write_lift(tmp_path, cells=[{"id": listed, "u": 7}])
        assert el.lifted_on_page("30", 5, ex, recs, {"30:5:1:2": 7}, {"30:5:1:2"}) == (frozenset({"30:5:1:2"}), [])
        assert el.page_token("char_decide", "30", 5, ex)
        with pytest.raises(el.ExclusionLiftError):                      # 认上册了就照原规矩：u 对不上而格还在 → 停页
            el.lifted_on_page("30", 5, ex, recs, {"30:5:1:2": 8}, {"30:5:1:2"})
    unknown: list[str] = []
    _write_lift(tmp_path, cells=[{"id": "卷首:5:1:2", "u": 7}, {"id": "31:5:1:2", "u": 7}])
    assert el.lifted_on_page("30", 5, ex, recs, {"30:5:1:2": 7}, {"30:5:1:2"}, unknown) == (frozenset(), [])
    assert unknown == ["卷首:5:1:2"]                                     # 别册正常略过；认不出的册号交调用方记日志


def test_alt_cut_shift_releases_both_numbers(tmp_path):
    """备选切法同列格号平移：u 落到别的号上时原号一并放开，不停页（后汉书18 p119，CV0 12-29）；主切法列照旧停。"""
    ex = tmp_path / "crop_exclusions.jsonl"
    ex.write_text("", encoding="utf-8")
    recs = {f"30:5:1:{s}": {"origin": "rule", "reason": "not_text"} for s in (5, 6)}
    _write_lift(tmp_path, cells=[{"id": "30:5:1:5", "u": 7}, {"id": "30:5:1:6", "u": 8}])
    umap, ids = {"30:5:1:3": 7, "30:5:1:4": 8}, {f"30:5:1:{s}" for s in range(-2, 7)}
    ok, gone = el.lifted_on_page("30", 5, ex, recs, umap, ids, alt_cols=frozenset({1}))
    assert ok == {"30:5:1:3", "30:5:1:4", "30:5:1:5", "30:5:1:6"} and gone == []
    for cols in (frozenset(), frozenset({2})):
        with pytest.raises(el.ExclusionLiftError, match="现在在"):
            el.lifted_on_page("30", 5, ex, recs, umap, ids, alt_cols=cols)


def test_alt_trial_vetoes_column_instead_of_stopping(tmp_path):
    """备选试算里 u 对不上（备选切法这一列没有那个字的格）：不停页，记下这列不换；主切法照旧停。"""
    ex = tmp_path / "crop_exclusions.jsonl"
    recs = {"30:5:1:2": _human_row()}
    ex.write_text("".join(json.dumps({"instance_id": k, **v}, ensure_ascii=False) + "\n" for k, v in recs.items()), encoding="utf-8")
    _write_lift(tmp_path, cells=[{"id": "30:5:1:2", "u": 7}])
    ids = {"30:5:1:1", "30:5:1:2"}
    umap = {"30:5:1:2": 8}                       # 备选切法里 u=7 没有对应格
    veto: set[int] = set()
    ok, _ = el.lifted_on_page("30", 5, ex, recs, umap, ids, alt_cols=frozenset({1}), unadoptable=veto)
    assert veto == {1} and not ok
    with pytest.raises(el.ExclusionLiftError):
        el.lifted_on_page("30", 5, ex, recs, umap, ids, unadoptable=set())   # 不是备选列：照停
    with pytest.raises(el.ExclusionLiftError):
        el.lifted_on_page("30", 5, ex, recs, umap, ids, alt_cols=frozenset({1}))  # 不是试算：照停
