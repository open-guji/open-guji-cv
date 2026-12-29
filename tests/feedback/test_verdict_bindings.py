# -*- coding: utf-8 -*-
"""人裁重绑定（`feedback/bindings.py`，总览/15）：按锚框在现行切分里找回裁决对应的格。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import open_guji_cv.feedback.bindings as B
from open_guji_cv.feedback.events import EventTarget, make_event


def _cells(boxes):
    """boxes: {(col, slot, sub): (x0, y0, x1, y1)} → 伪 PageCells。"""
    cols = {}
    for (col, slot, sub), (x0, y0, x1, y1) in boxes.items():
        q = [(x1, y0), (x0, y0), (x0, y1), (x1, y1)]
        cols.setdefault(col, []).append(NS(slot=slot, sub=sub or None, kind="char", quad_page=q))
    return NS(columns=[NS(col=c, cells=cs) for c, cs in cols.items()])


def _ev(key, seq, anchor=None, ts="2026-09-10T00:00:00Z"):
    _, pg, col, slot = key.split(":")
    e = make_event("b", seq, "confirm", EventTarget(step="seed_admit", unit="cell", key=key, book="v",
                                                     page=int(pg), col=int(col), slot=int(slot), anchor=anchor),
                   {"v": "confirm", "shape": "X"})
    e.ts = ts
    return e


def _run(monkeypatch, current, events, sim=None, older=None):
    vers = []
    if older is not None:
        vers.append(("bak:20260919", float("-inf"), B._ts("2026-09-20T00:00:00Z"), older))
    vers.append(("current", B._ts("2026-09-25T00:00:00Z"), float("inf"), current))
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: vers)
    monkeypatch.setattr(B, "_similar", lambda *a, **k: sim)
    cache = NS(get=lambda *a, **k: None)
    return B.compute_page("v", 1, events, store=object(), cache=cache, glyph_db=None)


def test_same_cell_boundary_nudge_is_valid(monkeypatch):
    cur = _cells({(1, 5, ""): (0, 400, 100, 500)})
    a = {"bbox": [0, 405, 100, 498], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.99)[0]
    assert r["status"] == "valid" and r["bound"] == "v:1:1:5"


def test_column_shift_rebinds_to_neighbour_slot(monkeypatch):
    """列内上方多切了一格：原来第 5 格那个字现在是第 6 格。"""
    cur = _cells({(1, 5, ""): (0, 300, 100, 400), (1, 6, ""): (0, 400, 100, 500)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.99)[0]
    assert r["status"] == "rebound" and r["bound"] == "v:1:1:6"


def test_split_cell_goes_to_review(monkeypatch):
    cur = _cells({(1, 5, ""): (0, 400, 100, 450), (1, 6, ""): (0, 450, 100, 500)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.99)[0]
    assert r["status"] == "review"


def test_same_box_ignores_patch_difference(monkeypatch):
    """框没动 = 原图同一块像素 = 同一个字；图块因 Step4 改动而变不算（bxgb 6 例 IoU=1.0、相似度 0.61~0.87）。"""
    cur = _cells({(1, 5, ""): (0, 400, 100, 500)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.6)[0]
    assert r["status"] == "valid"


def test_partial_overlap_with_different_shape_goes_to_review(monkeypatch):
    cur = _cells({(1, 5, ""): (0, 430, 100, 530)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.6)[0]
    assert r["status"] == "review"


def test_cell_shrunk_to_half_is_still_same(monkeypatch):
    """夹注判法改了、格只剩右半（bxgb 3:4:5「覿」IoU 0.50）：新格整个在锚框里且只它一格，图块像 → 有效。"""
    cur = _cells({(1, 5, ""): (50, 400, 100, 500)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=0.95)[0]
    assert r["status"] == "valid"


def test_cell_gone_is_void(monkeypatch):
    cur = _cells({(1, 5, ""): (0, 800, 100, 900)})
    a = {"bbox": [0, 400, 100, 500], "source": "live"}
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, a)], sim=None)[0]
    assert r["status"] == "void" and B.usable(r) is None


def test_legacy_event_backfills_from_older_version(monkeypatch):
    """老裁决没有锚：按裁决时间取当时那一版切分的框（这里是备份版），再在现行版里找回。"""
    older = _cells({(1, 5, ""): (0, 400, 100, 500)})
    cur = _cells({(1, 5, ""): (0, 300, 100, 400), (1, 6, ""): (0, 400, 100, 500)})
    r = _run(monkeypatch, cur, [_ev("v:1:1:5", 1, None, ts="2026-09-10T00:00:00Z")], sim=None, older=older)[0]
    assert r["status"] == "rebound" and r["bound"] == "v:1:1:6" and r["anchor"] == "backfill:bak:20260919"


def test_legacy_without_anchor_before_current_split_is_not_used(monkeypatch):
    cur = _cells({(1, 5, ""): (0, 400, 100, 500)})
    r = _run(monkeypatch, cur, [_ev("v:1:1:9", 1, None, ts="2026-09-10T00:00:00Z")], sim=None)[0]
    assert r["status"] == "unanchored" and B.usable(r) is None


def test_page_cache_follows_patch_step_and_stamps_patches(monkeypatch, tmp_path):
    """缓存键要含字块那一步（cell_shrink）的 sha，字块图要验戳（D 10-19 vol01 云端重跑踩到：
    Step3 没变、字块重算了，旧缓存照样采信，行里的 fp 是对着旧字块算的，人裁 100 多格丢成 □）。"""
    from open_guji_cv.core.spec import page_key
    from open_guji_cv.products.store import ProductStore
    st = ProductStore(tmp_path / "products")

    def put(step, text):
        p = st.path("v", step, page_key(1))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    put("row_segment", "cells-1")
    put("cell_shrink", "shrink-1")
    monkeypatch.setattr(B, "_bindings_dir", lambda book: tmp_path / "bindings" / book)
    seen = []
    monkeypatch.setattr(B, "compute_page", lambda *a, **k: seen.append(k["patch_stamp"]) or [])
    B.page_bindings("v", 1, [], store=st, backfill={})
    B.page_bindings("v", 1, [], store=st, backfill={})
    assert seen == [st.sha("v", "cell_shrink", page_key(1))]          # 第二次命中缓存
    put("cell_shrink", "shrink-2")                                       # Step3 不变、字块重算
    B.page_bindings("v", 1, [], store=st, backfill={})
    assert seen[-1] == st.sha("v", "cell_shrink", page_key(1)) and len(seen) == 2


def test_compute_page_passes_patch_stamp_to_cache(monkeypatch):
    got = []
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", 0.0, float("inf"), _cells({(1, 1, ""): (0, 0, 10, 10)}))])
    cache = NS(get=lambda *a, **k: got.append(k.get("stamp")))
    ev = _ev("v:1:1:1", 1, anchor={"bbox": [0, 0, 10, 10], "evidence": {"fp": "x"}})
    B.compute_page("v", 1, [ev], store=object(), cache=cache, glyph_db=None, patch_stamp="S")
    assert got and set(got) == {"S"}



def test_compute_page_skips_patch_when_nothing_to_compare(monkeypatch):
    """锚里既无字块指纹、也无当时的图：比不了，不取也不现切现格字块图（冷机一张要整页列图重画）；有指纹才取。"""
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: [("current", 0.0, float("inf"), _cells({(1, 1, ""): (0, 0, 10, 10)}))])
    got, cut = [], []
    cache = NS(get=lambda *a, **k: got.append(a) or None)
    bare = _ev("v:1:1:1", 1, anchor={"bbox": [0, 0, 10, 10]})
    nobox = _ev("v:1:1:1", 2, anchor=None, ts="2026-09-10T00:00:00Z")
    rows = B.compute_page("v", 1, [bare, nobox], store=object(), cache=cache, glyph_db=None,
                          render=lambda k: cut.append(k))
    assert not got and not cut
    assert rows[0]["status"] == "valid" and rows[0]["bound"] == "v:1:1:1"
    fp = _ev("v:1:1:1", 3, anchor={"bbox": [0, 0, 10, 10], "evidence": {"fp": "x"}})
    B.compute_page("v", 1, [fp], store=object(), cache=cache, glyph_db=None, render=lambda k: cut.append(k))
    assert got and cut

def test_rebind_library_shapes_respects_stale_marks(monkeypatch):
    """字形库里被撤下（human_stale）的人裁，重绑时不再顶上；撤下之后再裁的照常生效（vol01 182:9:15a，11-13）。"""
    import open_guji_cv.feedback.lookup as L
    rows = {
        "e1": {"event": "e1", "key": "v:1:1:1", "ts": "2026-10-01T00:00:00Z", "shape": "宅", "status": "valid", "bound": "v:1:1:1"},
        "e2": {"event": "e2", "key": "v:1:1:2", "ts": "2026-11-12T00:00:00Z", "shape": "宇", "status": "valid", "bound": "v:1:1:2"},
        "e3": {"event": "e3", "key": "v:1:1:3", "ts": "2026-10-01T00:00:00Z", "shape": "字", "status": "valid", "bound": "v:1:1:3"},
    }
    monkeypatch.setattr(B, "book_bindings", lambda book, log=None: rows)
    monkeypatch.setattr(L, "stale_human_marks", lambda book: {"v:1:1:1": "20261105", "v:1:1:2": "20261105"})
    out = B.rebind_library_shapes("v", {"v:1:1:1": "宅", "v:1:1:2": "宇", "v:1:1:3": "字"})
    assert "v:1:1:1" not in out          # 撤下在最新裁决之后：作废
    assert out["v:1:1:2"] == "宇"        # 撤下之后又裁了：有效
    assert out["v:1:1:3"] == "字"        # 没撤下：原样


def test_rebind_library_shapes_keeps_relabel_after_void(monkeypatch):
    """库内审阅改标：旧人裁事件作废的同时库里以人裁身份改了字，这份新字要进文本（全唐文 侯／𠋫，11-18）。"""
    import open_guji_cv.feedback.lookup as L
    rows = {
        "e1": {"event": "e1", "key": "v:1:1:1", "ts": "2026-11-03T17:27:05Z", "shape": "𠋫", "status": "valid", "bound": "v:1:1:1"},
        "e2": {"event": "e2", "key": "v:1:1:2", "ts": "2026-11-03T17:27:05Z", "shape": "𠋫", "status": "valid", "bound": "v:1:1:2"},
        "e3": {"event": "e3", "key": "v:1:1:3", "ts": "2026-11-03T17:27:05Z", "shape": "𠋫", "status": "merged", "bound": None},
    }
    monkeypatch.setattr(B, "book_bindings", lambda book, log=None: rows)
    monkeypatch.setattr(L, "stale_human_marks", lambda book: {k: "20261110T0233" for k in ("v:1:1:1", "v:1:1:2", "v:1:1:3")})
    lib = {"v:1:1:1": "侯", "v:1:1:2": "𠋫", "v:1:1:3": "侯"}
    at = {"v:1:1:1": "2026-11-10T02:33:00+00:00", "v:1:1:3": "2026-11-10T02:33:00+00:00"}
    lost: dict = {}
    out = B.rebind_library_shapes("v", lib, lost=lost, relabeled_at=at)
    assert out.get("v:1:1:1") == "侯"      # 作废当时改标重进：采信新字
    assert "v:1:1:2" not in out            # 只作废、没改标：照旧不采信
    assert "v:1:1:3" not in out and lost["v:1:1:3"]["char"] == "侯"   # 改了标但格绑不上：进绑丢闸
    assert "v:1:1:1" not in B.rebind_library_shapes("v", lib)         # 不传改标时刻：旧行为
    early = {"v:1:1:1": "2026-11-09T00:00:00+00:00"}
    assert "v:1:1:1" not in B.rebind_library_shapes("v", lib, relabeled_at=early)   # 改标早于作废：作废


def test_missing_manifest_entry_does_not_validate_old_unanchored(monkeypatch):
    """manifest 查不到这一页（底包缺行）：现行切分起始时间未知，不能当 0——否则无框旧人裁
    被当成裁于现行切分之后、原格号照用（史記 03 册 #17918，CV0 2026-11-27）。"""
    import open_guji_cv.report.slots as slots
    cur = _cells({(1, 5, ""): (0, 400, 100, 500)})
    store = NS(read=lambda *a, **k: cur, read_prev=lambda *a, **k: None,
               manifest=lambda *a, **k: {}, step_dir=lambda *a, **k: __import__("pathlib").Path("/nonexistent/x"))
    monkeypatch.setattr(slots, "cells_step", lambda b: "row_segment")
    monkeypatch.setattr("open_guji_cv.products.alt_view.alt_cols_of", lambda *a, **k: None)
    vers = B._cells_versions("v", 1, store)
    assert vers[-1][0] == "current" and vers[-1][1] == float("inf")
    monkeypatch.setattr(B, "_cells_versions", lambda *a, **k: vers)
    monkeypatch.setattr(B, "_similar", lambda *a, **k: None)
    rows = B.compute_page("v", 1, [_ev("v:1:1:5", 1, None, ts="2026-09-10T00:00:00Z")],
                          store=object(), cache=NS(get=lambda *a, **k: None), glyph_db=None)
    assert rows[0]["status"] == "unanchored" and B.usable(rows[0]) is None


def test_cut_ends_after_follows_manifest_history():
    h = [(10.0, "a"), (20.0, "a"), (30.0, "b"), (40.0, "b")]
    assert B._cut_ends_after(h, 15.0) == 30.0          # 当时是 a，30 换成 b
    assert B._cut_ends_after(h, 35.0) == float("inf")  # 当时是 b，没再换
    assert B._cut_ends_after(h, 5.0) == 10.0           # 早于全部记录：不知道当时哪版，取头一条
    assert B._cut_ends_after([], 5.0) == float("-inf")


class _GDB:
    def __init__(self, updated):
        self.updated = updated

    def execute(self, *a):
        return NS(fetchone=lambda: (b"png", self.updated))


def test_library_image_written_after_cut_change_is_not_a_witness():
    """库里人裁实例的图是换切分之后才写进去的（回库／补放）：按原格号从新切分切的，比现格等于自己比自己，
    不能拿来给无框旧人裁作证（史記 03 #17918／#17967，CV0 2026-11-27）。"""
    ev = _ev("v:1:1:5", 1, None, ts="2026-10-29T00:00:00Z")
    hist = [(B._ts("2026-10-01T00:00:00Z"), "old"), (B._ts("2026-11-17T00:00:00Z"), "new")]
    late = B._legacy_anchor(ev, "v", 1, 1, 5, "", [], _GDB("2026-11-26T20:00:00+00:00"), hist=hist)
    assert late is None
    early = B._legacy_anchor(ev, "v", 1, 1, 5, "", [], _GDB("2026-10-30T00:00:00+00:00"), hist=hist)
    assert early is not None and early["content_png"] == b"png"
    assert B._legacy_anchor(ev, "v", 1, 1, 5, "", [], _GDB("2026-10-30T00:00:00+00:00"), hist=[]) is None
