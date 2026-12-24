"""faint_binarize：册配置点名页，淡印灰度页读图时转黑白（utils/faint_ink）。
走真正路径：册配置解析（写错报错）、ctx.raw_page（点名页变、没点名页不变）、指纹（名单空时无此键）。"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import make_book, make_ctx  # noqa: E402
from open_guji_cv.core.book import _parse_faint_binarize, _parse_faint_thr  # noqa: E402
from open_guji_cv.utils.faint_ink import binarize_faint, faint_fraction, faint_ink_pages, is_faint_gray  # noqa: E402


def _faint(ink_gray: int = 150) -> np.ndarray:
    g = np.full((200, 200), 235, np.uint8)
    g[40:160, 90:110] = ink_gray
    return g


def _book(tmp_path, **kw):
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    for p in (1, 2):
        cv2.imwrite(str(raw / f"{p}.png"), _faint())
    b = make_book(**kw)
    b.raw_dir = raw
    return b


# ── 配置：写错报错，不静默变空 ──
@pytest.mark.parametrize("bad", [15, "4-5", {15: 185}, True, [15.7], [15, 15.7], ["15"], [0], [-3], [True]])
def test_bad_faint_binarize_raises(bad):
    with pytest.raises(ValueError):
        _parse_faint_binarize({"faint_binarize": bad})


def test_faint_binarize_with_ink_raises():
    with pytest.raises(ValueError):
        _parse_faint_binarize({"faint_binarize": [15], "ink": {}})


def test_faint_binarize_good_and_default():
    assert _parse_faint_binarize({}) == () and _parse_faint_binarize({"faint_binarize": []}) == ()
    assert _parse_faint_binarize({"faint_binarize": [17, 15, 15]}) == (15, 17)
    assert _parse_faint_binarize({"ink": {}}) == ()          # 没写 faint_binarize、写了 ink：不报错


@pytest.mark.parametrize("bad", [0, 255, 185.5, "185", True])
def test_bad_thr_raises(bad):
    with pytest.raises(ValueError):
        _parse_faint_thr({"faint_binarize_thr": bad})
    assert _parse_faint_thr({}) == 185


# ── 读图：点名页变，没点名页不变 ──
def test_raw_page_only_named_pages_change(tmp_path):
    ctx = make_ctx(tmp_path, _book(tmp_path, faint_binarize=(1,)))
    p1, p2 = ctx.raw_page(1), ctx.raw_page(2)
    assert set(np.unique(p1).tolist()) <= {0, 255} and (p1 == 0).sum() == 120 * 20
    assert np.array_equal(p2, _faint())                       # 没点名的页逐字节不变


def test_raw_page_empty_list_unchanged(tmp_path):
    ctx = make_ctx(tmp_path, _book(tmp_path))
    assert np.array_equal(ctx.raw_page(1), _faint()) and np.array_equal(ctx.raw_page(2), _faint())


def test_threshold_is_configurable(tmp_path):
    ctx = make_ctx(tmp_path, _book(tmp_path, faint_binarize=(1,), faint_binarize_thr=140))
    assert (ctx.raw_page(1) == 0).sum() == 0                  # 墨灰度 150 ≥ 140，不算墨


# ── 指纹：名单空时无此键，写了才有且随名单变 ──
def test_fingerprint_key_only_when_set():
    from open_guji_cv.core import engine as E
    from open_guji_cv.steps.border_detect import BorderDetectStep
    step = BorderDetectStep()
    ph = E.params_hash(step.spec.params(), step.spec.soft_params, step.spec.path_params)
    base = E._self_payload(step, make_book(), ph)
    assert "faint_bin" not in base
    a = E._self_payload(step, make_book(faint_binarize=(1, 2)), ph)
    assert a["faint_bin"] == [[1, 2], 185] and {k: v for k, v in a.items() if k != "faint_bin"} == base
    assert E._self_payload(step, make_book(faint_binarize=(1,)), ph)["faint_bin"] != a["faint_bin"]


# ── 工具函数 ──
def test_scan_tools():
    bw = np.where(_faint(0) < 128, 0, 255).astype(np.uint8)
    assert is_faint_gray(_faint(150)) and not is_faint_gray(bw) and faint_fraction(_faint(60)) == 0.0
    assert faint_ink_pages({1: _faint(150), 2: bw}) == [1]
    assert binarize_faint(np.array([[100, 184, 185, 230]], np.uint8)).tolist() == [[0, 0, 255, 255]]
