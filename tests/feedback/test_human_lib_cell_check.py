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
