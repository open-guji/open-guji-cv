"""图源文本层取字（`groups/textlayer_ref.py`，整理本缺字时的第二见证）：配页、仿射拟合、取字、指纹（清理 B4，2026-12-04）。

数据全自造：一页 6 列×6 格，文本层坐标是格框中心经一个「转 90°＋缩半＋平移」的仿射（换图源后坐标不是简单翻转），
文本层比 seed 字串多出整理本缺的那一格。护栏与放行在 `seed_admit._textlayer_ref_gap_pass`，不在这里测。
"""
from __future__ import annotations

import gzip
import json

from open_guji_cv.groups import textlayer_ref as TL

CHARS = "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽雲騰致雨"   # 36 个不重复的字


def _grid():
    """36 格：6 列从右到左、每列 6 格从上到下；→ (格 id 列表, {格 id: [x0,y0,x1,y1]})。"""
    ids, box = [], {}
    for col in range(6):
        for row in range(6):
            cid = f"v:1:{col + 1}:{row + 1}"
            x0, y0 = 600 - (col + 1) * 60, 100 + row * 60
            ids.append(cid)
            box[cid] = [x0, y0, x0 + 50, y0 + 50]
    return ids, box


def _to_layer(x, y):
    """格框坐标 → 文本层坐标：转 90°、缩半、平移。"""
    return 0.5 * y + 30, 0.5 * (700 - x) + 15


def _layer_page(ids, box, chars, *, p=7, jitter=None):
    rec = {"p": p, "c": "", "x": [], "y": [], "w": [], "hgt": []}
    for k, cid in enumerate(ids):
        x0, y0, x1, y1 = box[cid]
        cx, cy = _to_layer((x0 + x1) / 2, (y0 + y1) / 2)
        if jitter and k in jitter:
            cx, cy = cx + jitter[k], cy - jitter[k]
        rec["c"] += chars[k]
        rec["x"].append(cx - 12.5)
        rec["y"].append(cy - 12.5)
        rec["w"].append(25)
        rec["hgt"].append(25)
    return rec


def _data(tmp_path, pages, pagemap=None):
    d = tmp_path / "tl"
    (d / "5").mkdir(parents=True)
    with gzip.open(d / "5" / "text.jsonl.gz", "wt", encoding="utf-8") as fh:
        for r in pages:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    pm = pagemap or {"b1": [{"our": 1, "their": [5, 7]}, {"our": 2}]}
    (d / "pagemap.json").write_text(json.dumps(pm), encoding="utf-8")
    return str(d)


def test_lookup_reads_char_for_gap_cell(tmp_path):
    ids, box = _grid()
    gap = 15                                          # 整理本这一位没字：seed 字串里缺它
    ours = CHARS[:gap] + CHARS[gap + 1:]
    seed_ids = ids[:gap] + ids[gap + 1:]
    d = _data(tmp_path, [_layer_page(ids, box, CHARS)])
    got = TL.lookup(d, "b1", 1, ours, seed_ids, box, [ids[gap]])
    assert set(got) == {ids[gap]}
    g = got[ids[gap]]
    assert g["char"] == CHARS[gap] and g["area"] > 0.9 and g["pairs"] >= 30 and g["resid"] < 1.0
    assert 0.95 < g["ratio"] < 1.0


def test_no_page_or_too_few_pairs_gives_nothing(tmp_path):
    ids, box = _grid()
    d = _data(tmp_path, [_layer_page(ids, box, CHARS)])
    assert TL.lookup(d, "b1", 2, CHARS, ids, box, ids[:1]) == {}            # 这页没有文本层
    assert TL.lookup(d, "b1", 9, CHARS, ids, box, ids[:1]) == {}            # 页映射里没有这页
    assert TL.lookup(d, "nobook", 1, CHARS, ids, box, ids[:1]) == {}
    r = _layer_page(ids, box, CHARS)
    assert TL.fit_affine(CHARS[:10], ids[:10], box, r) is None               # 配对不到 20 对不拟合


def test_fit_drops_outliers(tmp_path):
    """几个字框在文本层里错了位（OCR 框歪）：去离群后仿射照样准，残差小。"""
    ids, box = _grid()
    r = _layer_page(ids, box, CHARS, jitter={3: 40, 20: -35})
    A, n, resid = TL.fit_affine(CHARS, ids, box, r)
    assert n == 34 and resid < 1.0
    got = TL.char_at(r, A, box[ids[10]])
    assert got == (CHARS[10], 1.0)


def test_char_at_needs_overlap():
    ids, box = _grid()
    r = _layer_page(ids, box, CHARS)
    import numpy as np
    A = np.array([[0.0, -0.5], [0.5, 0.0], [30.0, 365.0]])   # [x, y, 1] @ A ＝ _to_layer(x, y)
    assert TL.char_at(r, A, box[ids[0]])[0] == CHARS[0]
    assert TL.char_at(r, A, [5000, 5000, 5050, 5050]) is None              # 落在文本层外：重叠不到 0.3


def test_page_text_picks_best_nearby_page(tmp_path):
    ids, box = _grid()
    other = _layer_page(ids, box, CHARS[::-1], p=6)
    right = _layer_page(ids, box, CHARS, p=9)        # 页映射说 7，真对应的在 +2
    d = _data(tmp_path, [other, right])
    ratio, rec = TL.page_text(d, "b1", 1, CHARS)
    assert rec["p"] == 9 and ratio == 1.0
    assert TL.page_text(d, "b1", 1, CHARS, near=1)[1]["p"] == 6              # 窗口外的页不看


def test_fingerprint_tracks_pagemap_and_chapters(tmp_path, monkeypatch):
    ids, box = _grid()
    assert TL.fingerprint(str(tmp_path / "none")) == TL.VER + "missing"
    d = _data(tmp_path, [_layer_page(ids, box, CHARS)])
    f1 = TL.fingerprint(d)
    assert f1.startswith(TL.VER) and TL.fingerprint(d) == f1
    with gzip.open(tmp_path / "tl" / "5" / "text.jsonl.gz", "at", encoding="utf-8") as fh:
        fh.write(json.dumps(_layer_page(ids, box, CHARS, p=8), ensure_ascii=False) + "\n")
    f2 = TL.fingerprint(d)
    assert f2 != f1
    (tmp_path / "tl" / "pagemap.json").write_text(json.dumps({"b1": []}), encoding="utf-8")
    assert TL.fingerprint(d) not in (f1, f2)
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "home"))           # 相对路径按 $GUJI_DATA_HOME/config/textlayer/ 找
    assert TL.resolve("x") == tmp_path / "home" / "config" / "textlayer" / "x"
    assert TL.resolve(d) == tmp_path / "tl"
