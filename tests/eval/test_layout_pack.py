"""版面标注包 `eval/layout_pack.py`：草稿折线化简、打包、缺产物／缺原图记 missing（清理 B4b，2026-12-04）。数据全自造。"""
from __future__ import annotations

import json

import numpy as np

from open_guji_cv.eval import layout_pack as LP
from open_guji_cv.utils.image_io import imwrite


def test_rdp_keeps_corners_and_drops_collinear():
    assert LP.rdp([[0, 0], [5, 5]], 1.0) == [[0.0, 0.0], [5.0, 5.0]]
    line = [[0, y] for y in range(0, 101, 10)]
    assert LP.rdp(line, 1.0) == [[0.0, 0.0], [0.0, 100.0]]
    bent = [[0, 0], [0, 50], [20, 60], [0, 70], [0, 100]]
    out = LP.rdp(bent, 1.0)
    assert [20.0, 60.0] in out and out[0] == [0.0, 0.0] and out[-1] == [0.0, 100.0]
    wobble = [[0.3 * (i % 2), i * 10] for i in range(11)]          # 抖动 < eps：只剩两端
    assert len(LP.rdp(wobble, 1.0)) == 2


def test_simplify_doc_touches_vlines_and_frame():
    doc = {"vlines": [{"pts": [[10, y] for y in range(0, 100, 10)]}],
           "top": {"pts": [[x, 5] for x in range(0, 100, 10)]}, "bottom": None}
    LP.simplify_doc(doc)
    assert len(doc["vlines"][0]["pts"]) == 2 and len(doc["top"]["pts"]) == 2 and doc["bottom"] is None


def _pred(root, book, page, xs):
    d = root / book / "border_detect"
    d.mkdir(parents=True, exist_ok=True)
    b = {"width": 1000, "height": 1500, "expected_cols": len(xs) - 1,
         "top": {"y_at_right": 50.0, "slope": 0.0, "kind": "top"},
         "bottom": {"y_at_right": 1450.0, "slope": 0.0, "kind": "bottom"},
         "verticals": [{"x_at_top": float(x), "slope": 0.0} for x in xs]}
    (d / f"p{page:04d}.json").write_text(json.dumps({"borders": b}), encoding="utf-8")


def test_build_pack_and_main(tmp_path, capsys):
    prod, raw, out = tmp_path / "prod", tmp_path / "raw", tmp_path / "pack"
    _pred(prod, "vol01", 3, [900, 700, 500, 300, 100])
    _pred(prod, "vol01", 4, [900, 100])                              # 有产物、没原图
    (raw / "vol01").mkdir(parents=True)
    imwrite(str(raw / "vol01" / "3.png"), np.full((20, 20), 255, np.uint8))
    picks = [{"book": "vol01", "page": 3, "stratum": "keben-body", "hint": "看左边", "split": "dev"},
             {"book": "vol01", "page": 4}, {"book": "vol01", "page": 5}]
    (tmp_path / "picks.json").write_text(json.dumps(picks), encoding="utf-8")
    LP.main(["--products", str(prod), "--raw-root", str(raw), "--pick", str(tmp_path / "picks.json"),
             "--out", str(out), "--pack-id", "t-r1", "--source-rev", "5"])
    rep = json.loads(capsys.readouterr().out)
    assert rep == {"pages": 1, "missing": ["vol01/4", "vol01/5"]}
    pack = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    assert pack["id"] == "t-r1" and pack["book"] == "vol01" and pack["source_rev"] == 5
    assert pack["pages"] == [{"key": "vol01/3", "book": "vol01", "page": 3, "file": "vol01_0003.png",
                              "stratum": "keben-body", "hint": "看左边", "split": "dev"}]
    drafts = json.loads((out / "drafts.json").read_text(encoding="utf-8"))
    d = drafts["vol01/3"]
    assert "expected_cols" not in d and len(d["vlines"]) == 5
    assert all(len(v["pts"]) == 2 for v in d["vlines"]) and len(d["top"]["pts"]) == 2   # 直线化简到两端
    assert (out / "vol01_0003.png").exists()
    assert LP.build(prod, raw, [], tmp_path / "empty", "x") == {"pages": 0, "missing": []}
