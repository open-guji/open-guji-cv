# -*- coding: utf-8 -*-
"""按图摘自证（2026-12-24，CV3，CV0 定；12-25 CV4 改不分来路）：错绑刻例（键绑在别的格、图却是本格自己）也要摘，机器／AI／用户点过的都摘；GUJI_IMG_SELF=machine 才是旧行为（只摘机器）。"""
import numpy as np

from open_guji_cv.clustering.match import GlyphMatcher


def _imgs():
    rng = np.random.default_rng(7)
    return [(rng.random((64, 64)) > 0.7).astype(np.uint8) for _ in range(3)]


def _lib(machine):
    a, b, c = _imgs()
    m = GlyphMatcher()
    m.add("bk:1:9:9", "龍", a)       # 键绑在 9:9，图其实是本格（1:1:1）的
    m.add("bk:1:2:2", "鑿", b)
    m.add("bk:1:3:3", "鑿", c)
    m.machine_rows = frozenset(machine) if machine is not None else None
    m.img_self_kept = []
    return m, a


def test_machine_row_with_same_image_is_removed_even_if_bound_elsewhere(monkeypatch):
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    m, a = _lib({"bk:1:9:9"})
    r = m.match(a, exclude_id="bk:1:1:1")
    assert r.matched_id != "bk:1:9:9" and "龍" not in [c for c, _ in (r.candidates or [])]
    assert m.img_self_kept == [("bk:1:1:1", "bk:1:9:9", "excluded")]


def test_human_row_with_same_image_is_removed_and_tagged(monkeypatch):
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    m, a = _lib(set())                # 9:9 不是机器／AI 来的（用户点过或来路不明）：同图也不能给本格作证
    r = m.match(a, exclude_id="bk:1:1:1")
    assert r.matched_id != "bk:1:9:9"
    assert m.img_self_kept == [("bk:1:1:1", "bk:1:9:9", "excluded_human")]


def test_machine_only_mode_keeps_old_behaviour(monkeypatch):
    monkeypatch.setenv("GUJI_IMG_SELF", "machine")
    m, a = _lib(set())
    assert m.match(a, exclude_id="bk:1:1:1").matched_id == "bk:1:9:9"
    assert m.img_self_kept == [("bk:1:1:1", "bk:1:9:9", "kept")]
    m2, a = _lib({"bk:1:9:9"})
    assert m2.match(a, exclude_id="bk:1:1:1").matched_id != "bk:1:9:9"


def test_near_identical_image_removed_but_different_cell_kept(monkeypatch):
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    m, a = _lib({"bk:1:9:9", "bk:1:2:2"})
    q = a.copy(); q[0, :5] ^= 1        # 5 个像素不同（<1%）仍算同一块
    r = m.match(q, exclude_id="bk:1:1:1")
    assert r.matched_id != "bk:1:9:9"
    q2 = a.copy(); q2[:8, :] ^= 1      # 12% 像素不同＝别格，不摘
    m.img_self_kept.clear()
    m.match(q2, exclude_id="bk:1:1:1")
    assert not m.img_self_kept


def test_off_when_not_attached_or_env_off(monkeypatch):
    m, a = _lib(None)                  # 没装 machine_rows＝与改前逐位相同
    assert m.match(a, exclude_id="bk:1:1:1").matched_id == "bk:1:9:9"
    m2, a = _lib({"bk:1:9:9"})
    monkeypatch.setenv("GUJI_IMG_SELF", "0")
    assert m2.match(a, exclude_id="bk:1:1:1").matched_id == "bk:1:9:9"


def test_no_exclude_id_is_untouched():
    m, a = _lib({"bk:1:9:9"})          # 建库／评测不带 exclude_id：不摘
    assert m.match(a).matched_id == "bk:1:9:9"


def test_thin_stroke_glyph_is_not_merged_with_another_instance(monkeypatch):
    """墨少的字（「一」）：面积差 <1% 但不同像素占墨并集 >10% ＝ 别格的另一个「一」，不当本格自己摘。"""
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    yi = np.zeros((64, 64), np.uint8); yi[30:35, 10:54] = 1                  # 220 像素
    other = yi.copy(); other[30, 10:30] = 0; other[34, 34:54] = 0            # 40 像素不同＝0.98%，占墨并集 18%
    m = GlyphMatcher()
    m.add("bk:1:9:9", "一", other)
    m.machine_rows = frozenset({"bk:1:9:9"})
    m.img_self_kept = []
    assert m.match(yi, exclude_id="bk:1:1:1").matched_id == "bk:1:9:9"
    assert not m.img_self_kept
    same = yi.copy(); same[30, 10:14] = 0                                    # 4 像素不同＝占墨 1.8%：同图
    m2 = GlyphMatcher()
    m2.add("bk:1:9:9", "一", same)
    m2.machine_rows = frozenset()
    m2.img_self_kept = []
    assert m2.match(yi, exclude_id="bk:1:1:1").matched_id != "bk:1:9:9"
    assert m2.img_self_kept == [("bk:1:1:1", "bk:1:9:9", "excluded_human")]
