"""cut-bench 命令行几条子命令：score（含对照翻转）、gate、review-items（裁列图出抽查 items）、apply-review（收抽查结果改金标）
（清理 B4b，2026-12-04）。金标与产物沿用 `test_eval_cut_bench._bench`（一页四列，第 1 列预测少一格）。"""
from __future__ import annotations

import json

import numpy as np

from open_guji_cv.eval import cut_bench
from open_guji_cv.utils.image_io import imread, imwrite
from test_eval_cut_bench import _bench


def _with_raw(tmp_path):
    b, prod = _bench(tmp_path)
    (b / "books").mkdir()
    (b / "books" / "01.yaml").write_text("raw_dir: raw/01\n")              # 册 yaml 指原图目录
    (b / "raw" / "01").mkdir(parents=True)
    imwrite(str(b / "raw" / "01" / "5.png"), np.full((600, 700), 255, np.uint8))
    return b, prod


def _gold(b):
    return [json.loads(x) for x in (b / "gold" / "01-0005.jsonl").read_text().splitlines()]


def test_score_and_gate_cli(tmp_path, capsys):
    b, prod = _bench(tmp_path)
    run = tmp_path / "run"                                              # _bench 的产物在 <pred>/ws/products/<册>
    out = tmp_path / "s.json"
    cut_bench.main(["score", "--bench", str(b.parent), "--book", "bk", "--pred", str(run), "--against", str(run),
                    "--json", str(out)])
    txt = capsys.readouterr().out
    assert "bk：4 列" in txt and "L2 列全对 3/4" in txt and "翻转 0 列" in txt
    assert json.loads(out.read_text())["L2_col_exact"] == 3
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [{"col": c, "admitted": c != 1, "reject": ["L1c 列宽"] if c == 1 else [],
                                                    "flags": []} for c in range(1, 5)]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm}))
    gj = tmp_path / "g.json"
    cut_bench.main(["gate", "--bench", str(b.parent), "--book", "bk", "--pred", str(run), "--truth", "count", "--json", str(gj)])
    txt = capsys.readouterr().out
    assert "出口闸 cut_gate（真值＝字数全对" in txt and "检出率 1/1" in txt and "漏检 0 列" in txt
    assert json.loads(gj.read_text())["bad"] == 1


def test_review_items_crops_columns(tmp_path, capsys):
    b, _ = _with_raw(tmp_path)
    rows = _gold(b)
    rows[1]["label_origin"] = "silver"
    rows[2]["label_origin"] = "silver"
    rows[2]["cells"][0]["tight"] = [310, 110, 370, 190]
    (b / "gold" / "01-0005.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (b / "gold" / "01-0009.jsonl").write_text("\n")                    # 空文件跳过
    out = tmp_path / "rv"
    cut_bench.main(["review-items", "--bench", str(b.parent), "--book", "bk", "--out", str(out), "--max-h", "200",
                    "--box", "tight"])
    assert "2 列" in capsys.readouterr().out
    items = [json.loads(x) for x in (out / "items.jsonl").read_text().splitlines()]
    assert [x["id"] for x in items] == ["bk:01:5:2", "bk:01:5:3"] and items[0]["note"] is None          # silver 列不加注
    assert items[0]["cells"][0]["key"] == "bk:01:5:2:1" and len(items[0]["cells"]) == 3
    im = imread(items[0]["img"])
    assert im.shape[0] <= 200                                           # 缩到高 ≤ max_h
    k = im.shape[0] / (int(400 + 0.04 * 600) - int(100 - 0.04 * 600))
    tb = items[1]["cells"][0]["box"]                                     # 第 3 列首格画紧框
    assert tb[1] == round((110 - int(100 - 24)) * k, 1)
    cut_bench.main(["review-items", "--bench", str(b.parent), "--book", "bk", "--out", str(tmp_path / "rv2"),
                    "--origins", "human", "--pages", "7"])
    assert "0 列" in capsys.readouterr().out


def test_apply_review_marks_checked_and_needs_fix(tmp_path, capsys):
    b, _ = _bench(tmp_path)
    rows = _gold(b)
    for r in rows[:3]:
        r["label_origin"] = "silver"
    (b / "gold" / "01-0005.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = tmp_path / "res.jsonl"
    res.write_text("".join(json.dumps(x) + "\n" for x in [
        {"id": "bk:01:5:1", "label": "ok"}, {"id": "bk:01:5:2", "label": "bad", "bad": ["2", "3"]},
        {"id": "bk:01:5:4", "label": "ok"}]))
    cut_bench.main(["apply-review", "--bench", str(b.parent), "--results", str(res), "--round", "r1", "--level", "count"])
    assert "{'checked': 2, 'needs_fix': 1}" in capsys.readouterr().out
    g = {r["col"]: r for r in _gold(b)}
    assert g[1]["label_origin"] == "checked" and g[1]["checked_level"] == "count" and g[1]["status"] == "active"
    assert g[2]["status"] == "needs_fix" and g[2]["tags"] == ["bad:2", "bad:3"]
    assert g[3]["label_origin"] == "silver" and "review" not in g[3]
    assert g[4]["label_origin"] == "human" and g[4]["review"][0]["round"] == "r1"
    cut_bench.main(["apply-review", "--bench", str(b.parent), "--results", str(res), "--round", "r1"])    # 同一轮不重复记
    assert "{'checked': 0, 'needs_fix': 0}" in capsys.readouterr().out
