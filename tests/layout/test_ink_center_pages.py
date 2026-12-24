"""col_ink_recenter（seg/ink_center）端到端：冻结真页，开/关各跑一次 Step border_detect（CV1 2026-12-22，v0.12.17）。

- 全上古文（CADAL 刻本，界行淡成发丝、验线抓到字笔画）001 p137：触发，界行重定，穿字密度降到 MIN_GAIN 倍以下（＝变好）；
- 全上古文 023 p113：同版式、疏墨正文页，旧线本来对，不触发，逐位不变；
- 冻结样页 keben/1（四庫全書簡明目錄，另一版式）按网格模式跑：不触发，逐位不变。
图是 tests/fixtures/ink_center/ 下冻结的灰度 PNG（见 tests/fixtures/README.md）。
"""
from __future__ import annotations

from pathlib import Path

import cv2
import pytest
from helpers import make_book, make_ctx

import open_guji_cv.seg.ink_center as ink_center
import open_guji_cv.steps  # noqa: F401  —— 注册产物种类
from open_guji_cv.core.step import STEPS

FIX = Path(__file__).parent.parent / "fixtures" / "ink_center"
_SGW = dict(expected_cols=13, chars_per_line=25, period_prior=188, column_grid=True, col_pitch=236)


def _run(tmp_path, monkeypatch, gray, recenter, book_kw, bd_params, tag):
    """跑 border_detect 一页，返回 (竖线 x_at_top/slope 列表, recenter_lines 的返回)。"""
    got = {}
    real = ink_center.recenter_lines

    def spy(*a, **k):
        got["r"] = real(*a, **k)
        return got["r"]

    monkeypatch.setattr(ink_center, "recenter_lines", spy)
    params = {"border_detect": dict(bd_params, **({} if recenter is None else {"col_ink_recenter": recenter}))}
    ctx = make_ctx(tmp_path / tag, make_book(params=params, **book_kw), raw={1: gray})
    out = STEPS["border_detect"].run_page(ctx, 1)
    verts = [(round(v.x_at_top, 2), round(v.slope, 5)) for v in out["borders"].verticals]
    return verts, got.get("r")


def _gray(name):
    img = cv2.imread(str(FIX / name), cv2.IMREAD_GRAYSCALE)
    assert img is not None, name
    return img


def test_sgw_faint_rules_page_recentered_and_better(tmp_path, monkeypatch):
    g = _gray("sgw001_p137.png")
    bd = {"fat_edge": True, "bottom_weak_ratio": 0.3,
          "hline_hints": {1: {"top": 645}}}
    off, r0 = _run(tmp_path, monkeypatch, g, 0, _SGW, bd, "off")
    on, r1 = _run(tmp_path, monkeypatch, g, 0.07, _SGW, bd, "on")
    assert not r0                                   # 关＝钩子不跑
    assert r1 and r1["n_moved"] >= 10               # 触发并重定了绝大多数界行
    assert r1["cross_after"] <= ink_center.MIN_GAIN * r1["cross_before"]   # 界行穿字密度明显下降＝变好
    moved = [abs(a[0] - b[0]) for a, b in zip(off, on)]
    assert max(moved) > 30                           # 旧线穿字心，重定位移可观（实测 p137 最大约 170px）


@pytest.mark.parametrize("name,book_kw,bd", [
    ("sgw023_p113.png", _SGW, {"fat_edge": True, "bottom_weak_ratio": 0.3}),
])
def test_same_layout_good_page_untouched(tmp_path, monkeypatch, name, book_kw, bd):
    g = _gray(name)
    off, _ = _run(tmp_path, monkeypatch, g, 0, book_kw, bd, "off")
    on, r = _run(tmp_path, monkeypatch, g, 0.07, book_kw, bd, "on")
    assert not r and on == off


def test_other_layout_grid_page_untouched(tmp_path, monkeypatch, fixture_page):
    """另一版式（四庫全書簡明目錄，清晰界行）按网格模式跑：不触发、逐位不变。"""
    kw = dict(expected_cols=8, chars_per_line=21, column_grid=True)
    off, _ = _run(tmp_path, monkeypatch, fixture_page, 0, kw, {}, "off")
    on, r = _run(tmp_path, monkeypatch, fixture_page, 0.07, kw, {}, "on")
    assert not r and on == off


def test_default_is_off_and_grid_books_skip_bend_guard(tmp_path, monkeypatch):
    """2026-12-24（CV0 定）：col_ink_recenter 缺省关；离群折线护栏只对非 column_grid 的书生效。
    全上古文 023 的 20 个重定页里，缺省开的重定把边列收窄成版心（p10 首列、p55 末列整列丢）、护栏把夹注列线退回直线位，
    两处都关与 v0.12.16 逐项相同（CV2 四臂表）。冻结真页 001 p137（重定会触发的页）按网格书缺省跑：重定不跑、护栏不跑、线与显式关逐位相同。"""
    import open_guji_cv.seg.polyline as polyline
    called = []
    real = polyline.fix_bend_outliers
    monkeypatch.setattr(polyline, "fix_bend_outliers", lambda *a, **k: (called.append(1), real(*a, **k))[1])
    g = _gray("sgw001_p137.png")
    bd = {"fat_edge": True, "bottom_weak_ratio": 0.3, "hline_hints": {1: {"top": 645}}}
    dflt, r_d = _run(tmp_path, monkeypatch, g, None, _SGW, bd, "dflt")
    off, _ = _run(tmp_path, monkeypatch, g, 0, _SGW, bd, "off")
    assert not r_d and dflt == off                 # 缺省＝关
    assert not called                              # 网格书：护栏不走
