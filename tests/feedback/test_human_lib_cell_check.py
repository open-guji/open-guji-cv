"""字形库人裁刻例按「格号」记；重切后格号可能指到别的字（殿本01:87:5:2、史記03 9 格，CV4 2026-12-22）。
`_lib_cell_sims`：库里存的图 vs 现格字块，对得上才当本格人裁。"""
from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import cv2
import numpy as np

from open_guji_cv.steps import seed_admit_common as C
from open_guji_cv.steps.seed_admit_groups import _lib_cell_sims


def _glyph(kind: str) -> np.ndarray:
    img = np.full((60, 60), 255, np.uint8)
    if kind == "A":                     # 十
        cv2.line(img, (30, 8), (30, 52), 0, 5)
        cv2.line(img, (8, 30), (52, 30), 0, 5)
    else:                               # 口
        cv2.rectangle(img, (12, 12), (48, 48), 0, 5)
    return img


def _db(tmp_path, rows: dict[str, np.ndarray]) -> str:
    p = str(tmp_path / "glyph.db")
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE instances (instance_id TEXT PRIMARY KEY, patch_png BLOB)")
    for iid, img in rows.items():
        c.execute("INSERT INTO instances VALUES (?,?)", (iid, cv2.imencode(".png", img)[1].tobytes()))
    c.commit()
    c.close()
    return p


def test_same_cell_vs_foreign(tmp_path, monkeypatch):
    # 库里：87:5:2 存的是「十」图；现格 87:5:2 是「口」（重切后格号指向别的字）；87:5:3 现格也是「十」（同一图）
    db = _db(tmp_path, {"v2:01:87:5:2": _glyph("A"), "v2:01:87:5:3": _glyph("A")})
    cur = {(87, 5, 2): _glyph("B"), (87, 5, 3): _glyph("A")}
    monkeypatch.setattr(C, "_page_patch", lambda src, page, col, slot, sub: cur[(page, col, slot)])
    ctx = SimpleNamespace(book=SimpleNamespace(id="01"))
    shapes = {"01:87:5:2": "八", "01:87:5:3": "十", "01:88:1:1": "別页", "02:87:5:2": "别册"}
    sims = _lib_cell_sims(ctx, 87, db, shapes, {})
    assert set(sims) == {"01:87:5:2", "01:87:5:3"}        # 别页、别册的不核
    assert sims["01:87:5:2"] < 0.9
    assert sims["01:87:5:3"] > 0.99


def test_rebound_uses_origin_instance(tmp_path, monkeypatch):
    # 绑定表把 7:7 的刻例顺移到现格 7:9：取库图要用入库时的编号（origin），不是现格号
    db = _db(tmp_path, {"v2:01:5:7:7": _glyph("A")})
    monkeypatch.setattr(C, "_page_patch", lambda src, page, col, slot, sub: _glyph("B"))
    ctx = SimpleNamespace(book=SimpleNamespace(id="01"))
    sims = _lib_cell_sims(ctx, 5, db, {"01:5:7:9": "刺"}, {"01:5:7:9": "01:5:7:7"})
    assert sims["01:5:7:9"] < 0.9


def test_unreadable_is_not_reported(tmp_path, monkeypatch):
    # 缺字块／库里没图：查不了，不报（调用方照旧）
    db = _db(tmp_path, {"v2:01:5:1:1": _glyph("A")})
    def _boom(*a, **k):
        raise C.PatchUnavailable("无")
    monkeypatch.setattr(C, "_page_patch", _boom)
    ctx = SimpleNamespace(book=SimpleNamespace(id="01"))
    assert _lib_cell_sims(ctx, 5, db, {"01:5:1:1": "甲", "01:5:1:2": "乙"}, {}) == {}


# ── 格人裁与库刻例人裁冲突怎么办（CV0 13:50Z 定）：有效格人裁照放；已作废退待审；同字不算冲突 ──
from open_guji_cv.steps.seed_admit_prep import lib_event_conflicts


def _sem(c):
    return {"體": "体"}.get(c, c)


def test_valid_cell_ruling_wins_over_different_library_ruling():
    # 格上有效的人裁「閶」，库里同键刻例「八」：库摘掉、不退待审（87:5:2）
    drop, lost = lib_event_conflicts({"01:87:5:2": "八"}, {"01:87:5:2": "閶"}, {}, _sem)
    assert drop == {"01:87:5:2"} and lost == {}


def test_voided_cell_ruling_with_user_relabel_goes_to_review():
    """格人裁被用户的库内改标作废、库里是用户改的另一个字：两边都是人点的，不自动选一边，退待审（CV0 12-22 16:55Z，史記01:26:6:17a 東／束）。"""
    voided = {"01:26:6:17a": {"char": "東", "event": "evt_x", "ts": "t"}}
    drop, lost = lib_event_conflicts({"01:26:6:17a": "束"}, {}, voided, _sem)
    assert drop == set() and lost["01:26:6:17a"]["status"] == "lib_conflict:user_relabel"
    assert lost["01:26:6:17a"]["char"] == "東" and lost["01:26:6:17a"]["other"] == "束"


def test_voided_cell_ruling_with_machine_rule_library_goes_to_review():
    # 库刻例是机器规则改标（selfcheck auto_rule 回填成 human）：压不过格人裁，格人裁又被它作废 → 退待审
    voided = {"104:50:1:21": {"char": "訏", "event": "evt_x", "ts": "t"}}
    drop, lost = lib_event_conflicts({"104:50:1:21": "訝"}, {}, voided, _sem, machine_keys={"104:50:1:21"})
    assert drop == set()
    assert lost["104:50:1:21"]["conflict"] and lost["104:50:1:21"]["other"] == "訝" and lost["104:50:1:21"]["char"] == "訏"
    assert lost["104:50:1:21"]["status"] == "lib_conflict:stale_voided"


def test_same_semantic_is_not_conflict():
    # 码位归一后同字：不算冲突
    assert lib_event_conflicts({"a:1:1:1": "体"}, {"a:1:1:1": "體"}, {}, _sem) == (set(), {})
    voided = {"a:1:1:2": {"char": "體", "event": "e"}}
    assert lib_event_conflicts({"a:1:1:2": "体"}, {}, voided, _sem, machine_keys={"a:1:1:2"}) == (set(), {})


def test_no_event_no_conflict():
    # 格上没有事件人裁（只有库里的）：照旧
    assert lib_event_conflicts({"a:1:1:3": "甲"}, {}, {}, _sem) == (set(), {})


def test_machine_rule_batches(tmp_path):
    import json
    from open_guji_cv.steps.seed_admit_groups import _human_machine_rule_ids
    p = str(tmp_path / "g.db")
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE admissions (instance_id TEXT PRIMARY KEY, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
    for iid, batch in [("v2:004:1:1:1", "selfcheck-1128-lib-audit"), ("v2:004:1:1:2", "H-Sheldon-qtw-resplit3-relabel-20261117"),
                       ("v2:004:1:1:3", "H-auto-qtw-libtext-20261118")]:
        c.execute("INSERT INTO admissions VALUES (?,?,?,?,?)", (iid, "字", "human", json.dumps({"batch": batch}), "2026-11-28"))
    c.commit(); c.close()
    assert _human_machine_rule_ids(p) == frozenset({"004:1:1:1", "004:1:1:3"})


def test_same_image_real_human_library_later_wins():
    # 史記01:32:2:9：格人裁「告」(10-28)，库里同图的真人裁「竣」(11-30 Sheldon 看图改)更晚 → 库字照放，不摘、不退
    k = "01:32:2:9"
    drop, lost = lib_event_conflicts({k: "竣"}, {k: "告"}, {}, _sem, same_image={k},
                                     human_at={k: {"ts": "2026-10-28T22:57:12Z", "event": "e1"}}, lib_ts={k: "2026-11-30T23:52:39"})
    assert drop == set() and lost == {}


def test_same_image_real_human_library_earlier_event_wins():
    k = "a:1:1:1"
    drop, lost = lib_event_conflicts({k: "甲"}, {k: "乙"}, {}, _sem, same_image={k},
                                     human_at={k: {"ts": "2026-11-30T00:00:00Z", "event": "e1"}}, lib_ts={k: "2026-10-28T00:00:00"})
    assert drop == {k} and lost == {}


def test_same_image_unordered_goes_to_review():
    k = "a:1:1:2"
    drop, lost = lib_event_conflicts({k: "甲"}, {k: "乙"}, {}, _sem, same_image={k}, human_at={k: {"ts": "", "event": "e1"}}, lib_ts={})
    assert drop == set() and lost[k]["conflict"] and lost[k]["other"] == "甲" and lost[k]["char"] == "乙"


def test_same_image_machine_library_event_wins():
    k = "a:1:1:3"
    drop, lost = lib_event_conflicts({k: "甲"}, {k: "乙"}, {}, _sem, machine_keys={k}, same_image={k},
                                     human_at={k: {"ts": "2026-11-30T00:00:00Z"}}, lib_ts={k: "2026-12-01T00:00:00"})
    assert drop == {k} and lost == {}


def test_human_lib_ts_prefers_evidence_ts(tmp_path):
    import json
    from open_guji_cv.steps.seed_admit_groups import _human_lib_ts
    p = str(tmp_path / "g.db")
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE admissions (instance_id TEXT PRIMARY KEY, char TEXT, provenance TEXT, evidence TEXT, admitted_at TEXT)")
    c.execute("INSERT INTO admissions VALUES ('v2:01:1:1:1','甲','human',?,?)", (json.dumps({"ts": "2026-10-31T07:56:39Z"}), "2026-11-26T20:08:55+00:00"))
    c.execute("INSERT INTO admissions VALUES ('v2:01:1:1:2','乙','human',?,?)", (json.dumps({"batch": "x"}), "2026-11-26T20:08:55+00:00"))
    c.commit(); c.close()
    assert _human_lib_ts(p) == {"01:1:1:1": "2026-10-31T07:56:39", "01:1:1:2": "2026-11-26T20:08:55"}


def test_restore_unsupported():
    """放回的格人裁（机器改标本来作废它）：人裁字要与现格整理本对位字或库首位一致；对不上、或邻格才有这个字，就退待审（史記01:70:6:3 郎／部）。"""
    from open_guji_cv.steps.seed_admit_prep import restore_unsupported
    sem = lambda c: {"隐": "隱"}.get(c, c)
    r = lambda c: {"char": c, "event": "e1", "ts": "2026-10-31T00:00:00Z"}
    # 整理本对位字一致：放回
    assert restore_unsupported({"01:5:2:3": r("便")}, {"01:5:2:3": ("便", "equal")}, {}, sem) == {}
    # 与整理本、库首位都不一致：退待审
    bad = restore_unsupported({"01:70:6:3": r("郎")}, {"01:70:6:3": ("部", "equal"), "01:70:6:4": ("侍", "equal"), "01:70:6:5": ("郎", "equal")},
                              {"01:70:6:3": "部"}, sem)
    assert list(bad) == ["01:70:6:3"] and bad["01:70:6:3"]["status"] == "restore_unsupported:neighbor_has_it" and bad["01:70:6:3"]["other"] == "部"
    # 没有整理本对位、库首位一致：放回
    assert restore_unsupported({"01:5:2:3": r("所")}, {}, {"01:5:2:3": "所"}, sem) == {}
    # 库首位一致但邻格整理本才是这个字：不放回
    bad = restore_unsupported({"01:5:2:3": r("所")}, {"01:5:2:4": ("所", "equal")}, {"01:5:2:3": "所"}, sem)
    assert bad["01:5:2:3"]["status"] == "restore_unsupported:neighbor_has_it"
    # 码位归一后一致：放回
    assert restore_unsupported({"01:5:2:3": r("隱")}, {"01:5:2:3": ("隐", "equal")}, {}, sem) == {}
    # 夹注格 a/b 的邻格按同子列算
    bad = restore_unsupported({"01:5:2:3a": r("郎")}, {"01:5:2:3a": ("部", "equal"), "01:5:2:4a": ("郎", "equal")}, {}, sem)
    assert bad["01:5:2:3a"]["status"] == "restore_unsupported:neighbor_has_it"


def test_user_relabel_conflicts_respects_codepoint_table():
    """人裁字与改标字按码位表／异体表归一后相同的不算冲突（QTW 13 格：鎭／鎮、絶／絕、凜／凛、彚／彙、旣／既）；真不同的退待审（東／束）。"""
    from open_guji_cv.steps.seed_admit_prep import user_relabel_conflicts
    norm = {"鎮": "鎭", "絕": "絶", "凛": "凜", "彙": "彚", "既": "旣", "𨼆": "隱", "隠": "隱", "嵗": "歲"}
    sem = lambda c: norm.get(c, c)
    pairs = [("鎭", "鎮"), ("絶", "絕"), ("凜", "凛"), ("彚", "彙"), ("旣", "既")]
    voided = {f"007:5:1:{i}": {"char": a, "new": b, "via": "relabel", "event": f"e{i}", "ts": "t"} for i, (a, b) in enumerate(pairs)}
    voided["007:5:2:1"] = {"char": "東", "new": "束", "via": "relabel", "event": "e9", "ts": "t"}
    voided["007:5:2:2"] = {"char": "蕝", "new": "絶", "via": "evict", "event": "e8", "ts": "t"}     # 撤库不算
    voided["007:6:2:3"] = {"char": "東", "new": "束", "via": "relabel", "event": "e7", "ts": "t"}     # 别页
    got = user_relabel_conflicts(voided, {}, {}, 5, sem)
    assert list(got) == ["007:5:2:1"] and got["007:5:2:1"]["status"] == "lib_conflict:user_relabel" and got["007:5:2:1"]["other"] == "束"
    # 更晚的有效人裁在 human_texts 里：不动
    assert user_relabel_conflicts(voided, {"007:5:2:1": "束"}, {}, 5, sem) == {}
    # 只按码位表归一：史記 𨼆／隠、嵗／歲（用户定两码位都保留，码位表里没有这两对）不能被当同字，照样退待审
    sem2 = {"鎮": "鎭"}.get
    v2 = {"01:5:1:1": {"char": "𨼆", "new": "隠", "via": "relabel", "event": "e", "ts": "t"},
          "01:5:1:2": {"char": "嵗", "new": "歲", "via": "relabel", "event": "e", "ts": "t"}}
    assert set(user_relabel_conflicts(v2, {}, {}, 5, lambda c: sem2(c, c))) == {"01:5:1:1", "01:5:1:2"}


def test_old_volume_spelling_is_same_book(tmp_path, monkeypatch):
    # 脉经：库键 `01:…`（旧册名），现册名 `1`：按同册核；`10:…` 是别册不核（2026-12-23）
    db = _db(tmp_path, {"v2:01:5:1:1": _glyph("A"), "v2:10:5:1:1": _glyph("A")})
    monkeypatch.setattr(C, "_page_patch", lambda src, page, col, slot, sub: _glyph("B"))
    ctx = SimpleNamespace(book=SimpleNamespace(id="1"))
    sims = _lib_cell_sims(ctx, 5, db, {"01:5:1:1": "甲", "10:5:1:1": "乙"}, {})
    assert set(sims) == {"01:5:1:1"}
    assert sims["01:5:1:1"] < 0.9
