"""Step0 分页 `utils/page_split.py`：一张扫描页拼上下两页原书 → 两张逻辑页（清理 B4b，2026-12-04）。

图全自造：白底上画「正文行」（宽墨块）、栏间横线／淡线／白带、书口竖线、页码小块，检查分界线三级找法、
宽墨行段与弱段接力、空栏白图占位、编号 2k−1／2k、manifest 与跳过已有。不碰北行日录真图。
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.utils import page_split as PS
from open_guji_cv.utils.image_io import imread, imwrite

H, W = 1000, 800


def _page(*, sep="solid", upper=True, lower=True, vrule=True):
    g = np.full((H, W), 255, np.uint8)
    if upper:
        for y in range(120, 420, 40):                 # 上栏 8 行字：每行一条宽墨带
            g[y:y + 20, 100:700:3] = 0
    if lower:
        for y in range(560, 860, 40):
            g[y:y + 20, 100:700:3] = 0
    if sep == "solid":
        g[490:496, 40:760] = 0
    elif sep == "faint":
        g[490:492, 200:320] = 0                      # 整行墨占比低，但连续段 ≥ 0.1 页宽
    if vrule:
        g[:, 20:23] = 0                              # 书口栏线贯穿全页
    g[960:970, 380:392] = 0                          # 影印本页码：跨度小，不算正文
    return g


def test_runs_and_longest_run():
    m = np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool)
    assert PS._runs(m) == [(1, 3), (4, 5), (7, 10)]
    assert PS._runs(m, minlen=2) == [(1, 3), (7, 10)]
    assert PS._longest_run(m) == 3 and PS._longest_run(np.zeros(4, bool)) == 0


def test_mask_long_vrules_removes_full_height_lines():
    ink = _page() < 128
    out = PS.mask_long_vrules(ink)
    assert ink[:, 21].all() and not out[:, 15:30].any()
    assert out[130, 100:700].any()                   # 正文不动


@pytest.mark.parametrize("sep,expect", [("solid", (490, 496)), ("faint", (490, 492))])
def test_find_separator_line_kinds(sep, expect):
    ink = PS.mask_long_vrules(_page(sep=sep) < 128)
    assert PS.find_separator(ink) == expect


def test_find_separator_white_band_and_none():
    ink = PS.mask_long_vrules(_page(sep=None) < 128)
    a, b = PS.find_separator(ink)
    assert 420 <= a and b <= 560 and b - a >= 60      # 两栏之间的白带
    full = np.zeros((H, W), bool)
    full[::7, ::3] = True                            # 处处有墨：找不到分界
    assert PS.find_separator(full, sep_min_frac=0.99) is None


def test_wide_row_runs_strong_weak_and_noise():
    ink = np.zeros((H, W), bool)
    ink[200:220, 100:700:3] = True                   # 强段
    ink[160:180, 100:130] = True                     # 弱段，紧挨强段（20px）→ 接上
    ink[600:620, 300:330] = True                     # 弱段，离得远 → 不收
    ink[900:910, 10:14] = True                       # 太窄
    assert PS.wide_row_runs(ink, 0, H) == [(160, 220)]
    assert PS.wide_row_runs(ink, 500, H) == []       # 区间里没有强段


def test_split_two_rows_numbering_and_crops():
    recs, imgs = PS.split_two_rows(_page(), scan=3, pad=30, sep_pad=10)
    up, dn = recs
    assert (up.logical, dn.logical, up.slot, dn.slot) == (5, 6, "upper", "lower")
    assert up.sep_y == pytest.approx(492.5) and not up.empty and not dn.empty
    assert up.y0 == 90 and up.y1 == 420 + 30 and dn.y0 == 560 - 30 and dn.y1 == 860 + 30
    assert up.y1 <= 490 - 10 and dn.y0 >= 496 + 10
    assert imgs[0].shape == (up.y1 - up.y0, W) and 0 < up.ink < 0.5


def test_split_two_rows_empty_lower_gets_white_placeholder():
    recs, imgs = PS.split_two_rows(_page(lower=False), scan=1, pad=30)
    up, dn = recs
    assert dn.empty and not up.empty and (up.logical, dn.logical) == (1, 2)
    assert imgs[1].shape == imgs[0].shape and (imgs[1] == 255).all()
    assert dn.y1 - dn.y0 == imgs[0].shape[0]


def test_split_two_rows_no_separator_whole_page_is_upper():
    g = _page(sep=None, lower=False)
    g[:, :] = 255
    for y in range(100, 900, 40):
        g[y:y + 20, 100:700:3] = 0                   # 满页正文、没有白带
    recs, _ = PS.split_two_rows(g, scan=2, pad=30)
    assert recs[0].sep_y is None and recs[0].y0 == 70 and recs[1].empty


def test_split_book_writes_logical_pages_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("GUJI_RAW_ROOT", str(tmp_path / "raw"))
    src = tmp_path / "raw" / "scan"
    src.mkdir(parents=True)
    imwrite(str(src / "1.png"), _page())
    imwrite(str(src / "2.png"), _page(lower=False))
    (src / "notes.txt").write_text("不是扫描页")
    out = tmp_path / "logical"
    book = SimpleNamespace(page_split={"mode": "two_rows_hline", "source_dir": str(src), "pad": 30},
                           raw_dir=str(out))
    logs: list[str] = []
    done = PS.split_book(book, log=logs.append)
    assert [r.logical for r in done] == [1, 2, 3, 4]
    assert sorted(p.name for p in out.glob("*.png")) == ["1.png", "2.png", "3.png", "4.png"]
    m = PS.load_manifest(out)
    assert set(m) == {1, 2, 3, 4} and m[4].empty and m[3].scan == 2
    assert imread(str(out / "1.png")).shape[1] == W
    assert any("分界线" in x for x in logs)
    # 已有就跳过；force 重做；读不到的扫描页记一行跳过
    assert PS.split_book(book, log=logs.append) == []
    assert len(PS.split_book(book, pages=[1], force=True, log=logs.append)) == 2
    (src / "9.png").write_bytes(b"not a png")                    # 坏图：读不出来记一行跳过
    assert PS.split_book(book, pages=[9], log=logs.append) == [] and "读不到" in logs[-1]
    assert PS.load_manifest(tmp_path / "nowhere") == {}


def test_split_book_config_errors(tmp_path):
    with pytest.raises(ValueError, match="未实现"):
        PS.split_book(SimpleNamespace(page_split={"mode": "grid"}, raw_dir=str(tmp_path)))
    with pytest.raises(ValueError, match="source_dir"):
        PS.split_book(SimpleNamespace(page_split={}, raw_dir=str(tmp_path)))


def test_split_book_tolerates_corrupt_manifest(tmp_path):
    src = tmp_path / "scan"
    src.mkdir()
    imwrite(str(src / "1.png"), _page())
    out = tmp_path / "logical"
    out.mkdir()
    (out / PS.MANIFEST_NAME).write_text("{坏的", encoding="utf-8")
    done = PS.split_book(SimpleNamespace(page_split={"source_dir": str(src)}, raw_dir=str(out)), log=lambda s: None)
    assert len(done) == 2
    assert json.loads((out / PS.MANIFEST_NAME).read_text(encoding="utf-8"))["mode"] == "two_rows_hline"
