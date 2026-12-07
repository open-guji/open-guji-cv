"""字身墨分片 `eval/cut_ink.py` 的建分片（build）与 2b 字带打分（band）（清理 B4b，2026-12-04）。

build 用自造 cut-bench（一页两列、原图上画字身墨）；band 打分拿冻结样页从原图跑到 column_band 的真产物，
按映回原图的字带造三格：在带内、伸出带外、纵向落在列外（缺）。
"""
from __future__ import annotations

import json
from argparse import Namespace

import numpy as np
import pytest

from open_guji_cv.eval import cut_ink
from open_guji_cv.utils.image_io import imwrite
from helpers import run_keben_from_raw

W, H = 400, 700


def _quad(x0, y0, x1, y1):
    return [[x1, y0], [x0, y0], [x0, y1], [x1, y1]]


def _bench(tmp_path):
    b = tmp_path / "bench" / "bk"
    (b / "gold").mkdir(parents=True)
    (b / "bench.json").write_text(json.dumps({"book": "bk", "vols": {"01": {"pages": [5, 6]}}}))
    img = np.full((H, W), 255, np.uint8)
    rows = []
    for c in (1, 2):
        x0 = 100 * c                                                      # 页坐标（x 从右量）
        cells = []
        for s in range(1, 6):
            cells.append({"slot": s, "sub": None, "kind": "char", "quad": _quad(x0, 100 * s, x0 + 80, 100 * s + 100)})
            X1 = W - x0                                                    # 图像坐标
            img[100 * s + 30:100 * s + 70, X1 - 60:X1 - 20] = 0             # 格中一块字身墨
        if c == 2:
            img[100 * 3 + 80:100 * 4 + 20, W - 200 - 50:W - 200 - 40] = 0  # 第 2 列 3、4 格之间一笔跨格界
        rows.append({"id": f"5:{c}", "vol": "01", "page": 5, "col": c, "label_origin": "human" if c == 1 else "checked",
                     "status": "active", "cells": cells})
    rows.append({"id": "5:3", "vol": "01", "page": 5, "col": 3, "label_origin": "algo", "status": "active", "cells": []})
    (b / "gold" / "01-0005.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (b / "books").mkdir()
    (b / "books" / "01.yaml").write_text("raw_dir: raw/01\n")              # 册 yaml 指原图目录
    (b / "raw" / "01").mkdir(parents=True)
    imwrite(str(b / "raw" / "01" / "5.png"), img)
    return b


def test_build_shards(tmp_path, capsys):
    b = _bench(tmp_path)
    out = tmp_path / "out"
    cut_ink.main(["build", "--bench", str(b.parent), "--books", "bk", "--out", str(out), "--per-book", "4",
                  "--band-cols", "5"])
    cnt = json.loads(capsys.readouterr().out)
    st = cnt["stats"]["bk"]
    assert st["why"]["列端"] == 4 and st["why"]["ok"] == 4 and st["why"]["跨格界"] == 2
    assert st["cand_cols"] == 2 and st["band_cols"] == 2 and st["shrink_cells"] == 4
    shrink = [json.loads(x) for x in (out / "shrink-ink" / "items.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(shrink) == 4 and {r["slot"] for r in shrink} <= {2, 3, 4}
    r = next(r for r in shrink if r["col"] == 1 and r["slot"] == 2)
    assert r["tight"] == [119.0, 230.0, 159.0, 270.0]                          # 右上坐标：W−1−x
    assert r["label_origin"] == "derived:human" and r["split"] in ("tune", "blind")
    band = [json.loads(x) for x in (out / "band-ink" / "items.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(x["key"] for x in band) == ["bk:01:5:1", "bk:01:5:2"]
    assert [len(x["cells"]) for x in sorted(band, key=lambda x: x["key"])] == [3, 1]
    assert set(json.loads((out / "shrink-ink" / "counts.json").read_text())["shrink_ink"]) == {"bk:tune", "bk:blind"}


@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_band_score_on_real_products(ws, keben_book, fixture_page, monkeypatch, tmp_path, capsys):
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="column_band")
    root = ws / "products"
    edges = cut_ink._band_edges(root, "keben", 1)
    assert edges and cut_ink._band_edges(root, "keben", 9) is None
    col = sorted(edges)[1]
    pts = edges[col]
    ymid = pts[len(pts) // 2][0]
    lo = max(p[1] for p in pts if ymid - 20 <= p[0] <= ymid + 20)
    hi = min(p[2] for p in pts if ymid - 20 <= p[0] <= ymid + 20)
    cells = [{"slot": 1, "sub": None, "ink": [lo + 2, ymid - 20, hi - 2, ymid + 20]},             # 带内
             {"slot": 2, "sub": "a", "ink": [lo - 30, ymid - 20, hi - 2, ymid + 20]},             # 左边伸出 30px
             {"slot": 3, "sub": None, "ink": [lo, -500.0, hi, -400.0]}]                          # 纵向不在列里
    items = [{"key": f"t:keben:1:{col}", "book": "t", "vol": "keben", "page": 1, "col": col, "split": "tune",
              "status": "ok", "cells": cells},
             {"key": "t:keben:1:99", "book": "t", "vol": "keben", "page": 1, "col": 99, "split": "blind",
              "status": "ok", "cells": [{"slot": 1, "ink": [0, 0, 1, 1]}]}]
    r = cut_ink.band_score(items, root, tol=2.0)
    c = r["cells"]
    assert c[f"t:keben:1:{col}:1"]["erase"] is False and c[f"t:keben:1:{col}:1"]["margin"] >= 1.9
    assert c[f"t:keben:1:{col}:2:a"]["erase"] is True and c[f"t:keben:1:{col}:3"]["missing"] is True
    g = r["groups"]
    assert (g["all"]["cols"], g["all"]["cells"], g["all"]["erase"], g["all"]["erase_cols"], g["all"]["missing"]) == (2, 4, 1, 1, 2)
    assert g["split:blind"]["missing"] == 1 and g["t"]["margin_px"]["median"] is not None

    f = tmp_path / "items.jsonl"
    f.write_text("".join(json.dumps(x) + "\n" for x in items + [{**items[0], "vol": "nobook"}]), encoding="utf-8")
    out = tmp_path / "band.json"
    cut_ink.main(["band", "--items", str(f), "--pred", str(root), "--against", str(root), "--json", str(out)])
    txt = capsys.readouterr().out
    assert "2b 字带抹墨" in txt and "翻转 0 格" in txt
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["flips"] == [] and d["pred"]["groups"]["all"]["cells"] == 4
    cut_ink.band(Namespace(items=str(f), pred=str(root), against=None, split="blind", tol=2.0, json=None))
    assert "列   1" in capsys.readouterr().out
