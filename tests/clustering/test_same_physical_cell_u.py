# -*- coding: utf-8 -*-
"""同一物理格判定（2026-12-23，CV0 口径）：两边都有 u 只按 u；任一边没有 u 取「刻例 id 格号」∪「evidence.cell_now」。"""
import numpy as np
import pytest

from open_guji_cv.clustering import match as M
from open_guji_cv.clustering.match import GlyphMatcher, parse_u, row_cell_meta, same_physical_cell


def _img(k):
    a = np.zeros((64, 64), np.uint8)
    a[10:54, 20 + k:26 + k] = 1
    a[30:34, 10:54] = 1
    return a


@pytest.fixture(autouse=True)
def _clean():
    M.set_page_cell_u(None)
    yield
    M.set_page_cell_u(None)


def test_parse_u():
    assert parse_u(1548) == 1548 and parse_u("u1548") == 1548 and parse_u("1548") == 1548
    assert parse_u(True) is None and parse_u(0) is None and parse_u("无") is None and parse_u(None) is None


def test_row_cell_meta():
    assert row_cell_meta({"u": 7}) == (7, None)
    assert row_cell_meta({"cell_now": "2:28:8:4a", "event": "E1"}, {"E1": 9}) == (9, "2:28:8:4a")
    assert row_cell_meta({"cell_now": "u1548"}) == (1548, None)          # 脉经 25 条旧写法：当 u 认
    assert row_cell_meta({"cell_now": "无", "event": "E1"}, {"E1": 9}) == (9, None)
    assert row_cell_meta({"u": 3, "event": "E1"}, {"E1": 9}) == (3, None)  # evidence.u 优先于事件 u
    assert row_cell_meta({}) == (None, None) and row_cell_meta(None) == (None, None)


def test_both_u_decide_alone():
    # 两边都有 u：同 u 即同格（哪怕格号不同），不同 u 即不同格（哪怕格号相同）
    assert same_physical_cell("bk:3:4:5", 100, "v2:bk:9:9:9", 100)
    assert not same_physical_cell("bk:3:4:5", 100, "v2:bk:3:4:5", 101)


def test_one_side_missing_u_falls_back_to_union():
    assert same_physical_cell("bk:3:4:5", None, "v2:bk:3:4:5", 7)          # 本格没 u：格号命中
    assert same_physical_cell("bk:3:4:5", 100, "v2:bk:3:4:5", None)        # 刻例没 u：格号命中
    assert not same_physical_cell("bk:3:4:5", 100, "v2:bk:3:4:6", None)
    # 旧号刻例（格号早已不是本格）靠 cell_now 摘
    assert same_physical_cell("bk:3:4:5", None, "v2:bk:1:1:1", None, "bk:3:4:5")
    assert same_physical_cell("bk:3:4:5", 100, "v2:bk:1:1:1", None, "bk:3:4:5a")
    assert not same_physical_cell("bk:3:4:5", None, "v2:bk:1:1:1", None, "bk:3:4:6")
    # cell_now 只加不减：格号已命中的行，cell_now 指别处也照样摘
    assert same_physical_cell("bk:3:4:5", None, "v2:bk:3:4:5", None, "bk:9:9:9")


def test_v1_tolerance_kept():
    assert same_physical_cell("bk:3:4:5", None, "v1:bk:3:4:6", None)       # idx 6→格 7，差 2
    assert not same_physical_cell("bk:3:4:5", None, "v1:bk:3:4:7", None)


def test_matcher_excludes_old_id_duplicate_by_cell_now_and_u():
    m = GlyphMatcher(k=10)
    me = _img(0)
    m.add("v2:bk:3:4:5", "十", me)               # 本格自己（格号命中）
    m.add("v2:bk:1:1:1", "十", me)               # 本格自己的旧号副本：格号对不上，靠 cell_now
    m.add("v2:bk:2:2:2", "十", me)               # 同图，只记了 u
    m.add("v2:bk:7:7:7", "十", _img(1))          # 别的格
    assert {m._ids[j] for j in m._same_cell_rows("bk:3:4:5")} == {"v2:bk:3:4:5"}   # 没有 meta ＝ 旧行为
    m.row_meta = {"v2:bk:1:1:1": (None, "bk:3:4:5"), "v2:bk:2:2:2": (4321, None)}
    assert {m._ids[j] for j in m._same_cell_rows("bk:3:4:5")} == {"v2:bk:3:4:5", "v2:bk:1:1:1"}
    M.set_page_cell_u({"bk:3:4:5": 4321})
    assert {m._ids[j] for j in m._same_cell_rows("bk:3:4:5")} == {"v2:bk:3:4:5", "v2:bk:1:1:1", "v2:bk:2:2:2"}
    r = m.match(me, exclude_id="bk:3:4:5")
    assert r.matched_id not in ("v2:bk:3:4:5", "v2:bk:1:1:1", "v2:bk:2:2:2")


def test_matcher_both_u_differ_keeps_row_even_if_id_matches():
    m = GlyphMatcher(k=10)
    m.add("v2:bk:3:4:5", "十", _img(0))
    m.row_meta = {"v2:bk:3:4:5": (11, None)}
    M.set_page_cell_u({"bk:3:4:5": 12})          # 重切后这个格号换了人：u 不同＝不是同一格
    assert m._same_cell_rows("bk:3:4:5") == set()


def test_is_self_shares_the_function():
    from open_guji_cv.steps.char_decide_reasons import _is_self
    assert _is_self("bk:3:4:5", "v2:bk:3:4:5")
    assert not _is_self("bk:3:4:5", "v2:bk:1:1:1")
    assert _is_self("bk:3:4:5", "v2:bk:1:1:1", None, {"v2:bk:1:1:1": (None, "bk:3:4:5")})
    assert _is_self("bk:3:4:5", "v2:bk:1:1:1", 5, {"v2:bk:1:1:1": (5, None)})
    assert not _is_self("bk:3:4:5", "v2:bk:3:4:5", 5, {"v2:bk:3:4:5": (6, None)})


def test_u_is_per_volume():
    """u 每册各自发号：别册同号的刻例不是本格；格号 -1 的特殊格也要取得到册。"""
    assert not same_physical_cell("vol01:3:2:1", 1548, "vol50:9:1:2", 1548)
    assert not same_physical_cell("01:3:2:-1", 7, "v2:02:3:2:-1", 7)
    assert same_physical_cell("01:3:2:-1", 7, "v2:vol01:9:9:9", 7, None, {"vol01": "01"})
    assert same_physical_cell("2:3:2:1", 7, "v2:02:9:9:9", 7)             # 02≡2
    m = GlyphMatcher(k=10)
    m.add("v2:50:9:1:2", "十", _img(0))
    m.row_meta = {"v2:50:9:1:2": (1548, None)}
    M.set_page_cell_u({"01:3:2:1": 1548})
    assert m._same_cell_rows("01:3:2:1") == set()


def test_promoted_rows_are_foreign():
    """共用库借来的别书刻例：同册名、同 u、同格号都不算本格（02≡2 也只在本书内认）。"""
    u, now = row_cell_meta({"u": 5, "cell_now": "1:2:3:4", "promoted_from": {"ws": "x", "instance_id": "i"}})
    assert (u, now) == ("foreign", None)
    assert not same_physical_cell("01:3:2:1", 5, "v2:01:3:2:1", u, now)       # 别书同册同格号
    assert not same_physical_cell("01:3:2:1", None, "v2:01:3:2:1", u, now)
    m = GlyphMatcher(k=10)
    m.add("v2:01:3:2:1", "十", _img(0))
    m.row_meta = {"v2:01:3:2:1": (u, now)}
    assert m._same_cell_rows("01:3:2:1") == set()


# ── 本书自己提升进共用库的行（promoted_from.ws＝本书工作区 id）──────────────────────────
from open_guji_cv.clustering.match import own_promoted_id, row_meta_from_db  # noqa: E402

_OWN = "988g89tszv"


def _promoted_ev(src_ws, src_id, **kw):
    return {"promoted_from": {"ws": src_ws, "instance_id": src_id}, **kw}


def test_own_promoted_id_only_by_workspace_id():
    ev = _promoted_ev(_OWN, "v2:01:100:2:6")
    assert own_promoted_id(ev, _OWN) == "v2:01:100:2:6"
    assert own_promoted_id(ev, "988g3f0wsu") is None          # 别书的工作区
    assert own_promoted_id(ev, None) is None                 # 取不到本书 id：按别书处理
    assert own_promoted_id(_promoted_ev("01", "v2:01:100:2:6"), "01") == "v2:01:100:2:6"   # 只比 id 字符串，不碰册名
    assert row_cell_meta(ev, None, _OWN) == (None, None)     # 本书自己的：不再是 foreign
    assert row_cell_meta(ev, None, None) == ("foreign", None)
    assert row_cell_meta(_promoted_ev("988g3f0wsu", "v2:01:100:2:6"), None, _OWN) == ("foreign", None)


def test_matcher_excludes_own_book_copy_in_shared_lib():
    m = GlyphMatcher(k=10)
    me = _img(0)
    m.add("v2:bk:3:4:5", "十", me)                                   # 本书自己的原刻例（按格号摘）
    m.add(f"{_OWN}:v2:bk:3:4:5", "十", me)                           # 组库里本书自己的回库副本（id 带 ws 前缀）
    m.add("988g3f0wsu:v2:bk:3:4:5", "十", me)                        # 别书的组库行，同册同格号
    m.add(f"{_OWN}:v2:bk:9:9:9", "十", _img(1))                      # 本书自己别的格的副本：不摘
    ids = lambda: {m._ids[j] for j in m._same_cell_rows("bk:3:4:5")}  # noqa: E731
    m.row_meta = {}
    assert ids() == {"v2:bk:3:4:5"}                                  # 没装 meta：旧行为（前缀行认不出）
    m.row_meta = {f"{_OWN}:v2:bk:3:4:5": (None, None, "v2:bk:3:4:5"),
                  f"{_OWN}:v2:bk:9:9:9": (None, None, "v2:bk:9:9:9"),
                  "988g3f0wsu:v2:bk:3:4:5": ("foreign", None)}
    assert ids() == {"v2:bk:3:4:5", f"{_OWN}:v2:bk:3:4:5"}           # 本书副本摘掉、别书副本留着
    r = m.match(me, exclude_id="bk:3:4:5")
    assert r.matched_id == "988g3f0wsu:v2:bk:3:4:5"


def test_no_own_ws_id_keeps_status_quo(tmp_path):
    import json
    import sqlite3
    db = tmp_path / "g.db"
    with sqlite3.connect(db) as c:
        c.execute("create table admissions(instance_id text, evidence text)")
        c.execute("insert into admissions values(?,?)", (f"{_OWN}:v2:bk:3:4:5", json.dumps(_promoted_ev(_OWN, "v2:bk:3:4:5"))))
    assert row_meta_from_db(db, own_ws=_OWN) == {f"{_OWN}:v2:bk:3:4:5": (None, None, "v2:bk:3:4:5")}
    assert row_meta_from_db(db, own_ws=None) == {f"{_OWN}:v2:bk:3:4:5": ("foreign", None, None)}


def test_is_self_unwraps_own_copy():
    from open_guji_cv.steps.char_decide_reasons import _is_self
    meta = {f"{_OWN}:v2:bk:3:4:5": (None, None, "v2:bk:3:4:5"), "x:v2:bk:3:4:5": ("foreign", None, None)}
    assert _is_self("bk:3:4:5", f"{_OWN}:v2:bk:3:4:5", None, meta)
    assert not _is_self("bk:3:4:5", "x:v2:bk:3:4:5", None, meta)
